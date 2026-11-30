import logging
import threading
import time
from datetime import datetime, timedelta

from flask import Blueprint, jsonify
from sqlalchemy import func, or_, select, text

from . import Session
from .models import NotifiedHint, NotifiedItem, TrackedRoom, User, UserTrackedSlot
from .services.retention_service import get_retention_days

bp = Blueprint('public', __name__, url_prefix='/api/public')

stats_cache = {
    'data': None,
    'expires': 0,
}
_stats_lock = threading.Lock()
_refresh_lock = threading.Lock()
_refresh_thread = None

CACHE_DURATION = 900
_ERROR_BACKOFF_SECONDS = 60

# Postgres keeps n_live_tup in memory; retention_service trims both tables to
# the rolling 90-day window, avoiding multi-million-row MVCC COUNT(*) scans.
# On an un-analyzed or stats-reset DB, reltuples holds the baseline count.
_PG_LIVE_NOTIFICATIONS_SQL = text("""
    SELECT COALESCE(SUM(
        CASE
            WHEN c.reltuples < 0
                THEN GREATEST(pg_stat_get_live_tuples(c.oid), 0)
            WHEN pg_stat_get_last_analyze_time(c.oid) IS NULL
                 AND pg_stat_get_last_autoanalyze_time(c.oid) IS NULL
                THEN GREATEST(c.reltuples::bigint, 0) + GREATEST(pg_stat_get_live_tuples(c.oid), 0)
            ELSE GREATEST(pg_stat_get_live_tuples(c.oid), 0)
        END
    ), 0)::bigint
    FROM pg_class c
    WHERE c.oid IN ('notified_items'::regclass, 'notified_hints'::regclass)
""")


def _compute_public_stats() -> dict:
    window_days = get_retention_days()
    now = datetime.utcnow()
    cutoff = now - timedelta(days=window_days)
    yesterday = now - timedelta(hours=24)

    active_room_pred = or_(
        TrackedRoom.last_successful_poll >= cutoff,
        TrackedRoom.last_remote_activity >= cutoff,
    )

    session = Session()
    try:
        total_users_sq = (
            select(func.count(User.id))
            .where(func.coalesce(User.last_activity, User.created_at) >= cutoff)
            .scalar_subquery()
        )
        total_rooms_sq = (
            select(func.count(TrackedRoom.id))
            .where(active_room_pred)
            .scalar_subquery()
        )
        active_games_sq = (
            select(func.count(TrackedRoom.id))
            .where(TrackedRoom.last_successful_poll >= yesterday)
            .scalar_subquery()
        )
        total_slots_sq = (
            select(func.count(UserTrackedSlot.id))
            .join(TrackedRoom, TrackedRoom.id == UserTrackedSlot.room_id)
            .where(or_(UserTrackedSlot.added_at >= cutoff, active_room_pred))
            .scalar_subquery()
        )

        row = session.execute(
            select(
                total_users_sq.label('total_users'),
                total_rooms_sq.label('total_rooms'),
                active_games_sq.label('active_games_24h'),
                total_slots_sq.label('total_slots'),
            )
        ).one()

        if session.get_bind().dialect.name == 'postgresql':
            total_notifications = int(session.execute(_PG_LIVE_NOTIFICATIONS_SQL).scalar() or 0)
        else:
            notif_row = session.execute(
                select(
                    select(func.count(NotifiedItem.id))
                    .where(NotifiedItem.timestamp >= cutoff)
                    .scalar_subquery()
                    .label('items'),
                    select(func.count(NotifiedHint.id))
                    .where(NotifiedHint.timestamp >= cutoff)
                    .scalar_subquery()
                    .label('hints'),
                )
            ).one()
            total_notifications = int((notif_row.items or 0) + (notif_row.hints or 0))

        return {
            'window_days': window_days,
            'total_users': int(row.total_users or 0),
            'total_rooms': int(row.total_rooms or 0),
            'total_slots': int(row.total_slots or 0),
            'active_games_24h': int(row.active_games_24h or 0),
            'total_notifications': total_notifications,
        }
    finally:
        Session.remove()


def _refresh_worker():
    try:
        data = _compute_public_stats()
        with _stats_lock:
            stats_cache['data'] = data
            stats_cache['expires'] = time.time() + CACHE_DURATION
        logging.info("[STATS] Refreshed public stats: %s", data)
    except Exception as e:
        logging.error("[STATS] Background refresh failed: %s", e, exc_info=True)
        with _stats_lock:
            if stats_cache['data'] is not None:
                stats_cache['expires'] = time.time() + _ERROR_BACKOFF_SECONDS
    finally:
        _refresh_lock.release()


def _trigger_background_refresh() -> bool:
    global _refresh_thread
    if not _refresh_lock.acquire(blocking=False):
        return False
    try:
        thread = threading.Thread(
            target=_refresh_worker,
            name='public-stats-refresh',
            daemon=True,
        )
        _refresh_thread = thread
        thread.start()
        return True
    except Exception:
        _refresh_lock.release()
        raise


def get_public_stats_data() -> dict | None:
    """Return cached 90-day stats, refreshing expired snapshots in the background."""
    now = time.time()
    with _stats_lock:
        cached = stats_cache['data']
        expires = stats_cache['expires']

    if cached is not None:
        if now >= expires:
            _trigger_background_refresh()
        return cached

    with _stats_lock:
        if stats_cache['data'] is not None:
            return stats_cache['data']
        try:
            data = _compute_public_stats()
        except Exception as e:
            logging.error("[STATS] Error calculating stats: %s", e, exc_info=True)
            return None
        stats_cache['data'] = data
        stats_cache['expires'] = time.time() + CACHE_DURATION
        logging.info("[STATS] Refreshed public stats: %s", data)
        return data


def warm_public_stats():
    """Pre-warm the public stats cache in a background thread on server startup."""
    with _stats_lock:
        has_data = stats_cache['data'] is not None
    if not has_data:
        _trigger_background_refresh()


def reset_stats_cache():
    """Wait for any in-flight refresh thread and clear the stats cache (for tests)."""
    thread = _refresh_thread
    if thread is not None and thread.is_alive():
        thread.join(timeout=5)
    with _stats_lock:
        stats_cache['data'] = None
        stats_cache['expires'] = 0


@bp.route('/stats', methods=['GET'])
def get_public_stats():
    data = get_public_stats_data()
    if data is None:
        return jsonify({'error': 'Stats temporarily unavailable'}), 500
    response = jsonify(data)
    response.headers['Cache-Control'] = 'public, max-age=300, stale-while-revalidate=900'
    return response
