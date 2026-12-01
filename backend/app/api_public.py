import logging
import threading
import time
from datetime import datetime, timedelta

from flask import Blueprint, jsonify
from sqlalchemy import func, or_, select

from . import Session
from .models import NotifiedHint, NotifiedItem, TrackedRoom, User, UserTrackedSlot
from .services.retention_service import get_retention_days

bp = Blueprint('public', __name__, url_prefix='/api/public')

stats_cache = {
    'data': None,
    'expires': 0.0,
    'retry_after': 0.0,
}
_stats_lock = threading.Lock()
_refresh_lock = threading.Lock()
_refresh_thread = None

CACHE_DURATION = 900
_ERROR_BACKOFF_SECONDS = 60
_COLD_WAIT_SECONDS = 30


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
        row = session.execute(
            select(
                select(func.count(User.id))
                .where(func.coalesce(User.last_activity, User.created_at) >= cutoff)
                .scalar_subquery()
                .label('total_users'),
                select(func.count(TrackedRoom.id))
                .where(active_room_pred)
                .scalar_subquery()
                .label('total_rooms'),
                select(func.count(TrackedRoom.id))
                .where(TrackedRoom.last_successful_poll >= yesterday)
                .scalar_subquery()
                .label('active_games_24h'),
                select(func.count(UserTrackedSlot.id))
                .join(TrackedRoom, TrackedRoom.id == UserTrackedSlot.room_id)
                .where(or_(UserTrackedSlot.added_at >= cutoff, active_room_pred))
                .scalar_subquery()
                .label('total_slots'),
                # count(*) lets Postgres answer from the timestamp index alone. Retention
                # keeps un-indexed legacy NotifiedItem rows past the window, so a table-size
                # estimate would overcount; this runs only on the background refresh thread.
                select(func.count())
                .select_from(NotifiedItem)
                .where(NotifiedItem.timestamp >= cutoff)
                .scalar_subquery()
                .label('items'),
                select(func.count())
                .select_from(NotifiedHint)
                .where(NotifiedHint.timestamp >= cutoff)
                .scalar_subquery()
                .label('hints'),
            )
        ).one()

        return {
            'window_days': window_days,
            'total_users': int(row.total_users or 0),
            'total_rooms': int(row.total_rooms or 0),
            'total_slots': int(row.total_slots or 0),
            'active_games_24h': int(row.active_games_24h or 0),
            'total_notifications': int((row.items or 0) + (row.hints or 0)),
        }
    finally:
        Session.remove()


def _refresh_worker():
    try:
        data = _compute_public_stats()
        with _stats_lock:
            stats_cache['data'] = data
            stats_cache['expires'] = time.monotonic() + CACHE_DURATION
            stats_cache['retry_after'] = 0.0
        logging.info("[STATS] Refreshed public stats: %s", data)
    except Exception as e:
        logging.error("[STATS] Background refresh failed: %s", e, exc_info=True)
        retry_at = time.monotonic() + _ERROR_BACKOFF_SECONDS
        with _stats_lock:
            stats_cache['retry_after'] = retry_at
            if stats_cache['data'] is not None:
                stats_cache['expires'] = retry_at
    finally:
        _refresh_lock.release()


def _trigger_background_refresh():
    global _refresh_thread
    if not _refresh_lock.acquire(blocking=False):
        return
    try:
        thread = threading.Thread(
            target=_refresh_worker,
            name='public-stats-refresh',
            daemon=True,
        )
        _refresh_thread = thread
        thread.start()
    except Exception:
        _refresh_lock.release()
        raise


def get_public_stats_data(wait: bool = True) -> dict | None:
    """Return cached 90-day stats; stale or missing snapshots refresh on one background thread.

    The stats query never runs on the calling thread. On a cold cache, wait=True blocks on
    the in-flight refresh; wait=False returns None at once (the landing page then falls back
    to fetching /api/public/stats client-side).
    """
    now = time.monotonic()
    with _stats_lock:
        cached = stats_cache['data']
        expires = stats_cache['expires']
        retry_after = stats_cache['retry_after']

    if cached is not None:
        if now >= expires:
            _trigger_background_refresh()
        return cached

    if now < retry_after:
        return None
    _trigger_background_refresh()
    if not wait:
        return None

    thread = _refresh_thread
    if thread is not None:
        thread.join(timeout=_COLD_WAIT_SECONDS)
    with _stats_lock:
        return stats_cache['data']


def warm_public_stats():
    """Start the first stats refresh in the background on server startup."""
    get_public_stats_data(wait=False)


def reset_stats_cache():
    """Wait for any in-flight refresh thread and clear the stats cache (for tests)."""
    thread = _refresh_thread
    if thread is not None and thread.is_alive():
        thread.join(timeout=5)
    with _stats_lock:
        stats_cache['data'] = None
        stats_cache['expires'] = 0.0
        stats_cache['retry_after'] = 0.0


@bp.route('/stats', methods=['GET'])
def get_public_stats():
    data = get_public_stats_data()
    if data is None:
        return jsonify({'error': 'Stats temporarily unavailable'}), 500
    response = jsonify(data)
    response.headers['Cache-Control'] = 'public, max-age=300, stale-while-revalidate=900'
    return response
