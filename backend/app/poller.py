import asyncio
import logging
import aiohttp
import json
import zlib
import os
import random
import fnmatch
import itertools
import time
import ssl
import certifi
from dotenv import load_dotenv
from urllib.parse import urlparse
from datetime import datetime, timezone, timedelta
from threading import local
from sqlalchemy import or_, exc, tuple_, func
from sqlalchemy.orm import selectinload
from sqlalchemy.exc import OperationalError, IntegrityError
from email.utils import parsedate_to_datetime
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from . import Session, get_firebase_app, process, is_sqlite
from .models import (
    User, Device, TrackedRoom, UserRoomSubscription, UserTrackedSlot,
    DatapackageCache, NotifiedItem, NotifiedHint, ThresholdGroup, ThresholdGroupItem, SlotItemCount
)
from .utils import get_user_agent_string, extract_ap_room_id, fetch_json_with_status, format_http_error, db_suspend_room, is_snoozed, SSRFProtectedTCPConnector, generate_negative_id, evaluate_finished, resolve_finished_definition, serialize_cached_checks, parse_cached_checks, serialize_index_watermarks, parse_index_watermarks, room_checksums
# Single source of truth for Cheese sync. This module used to carry its own
# copy, which silently went stale; re-exported here because run_cheese_poll
# and api_cheese.refresh_tracker_cache both reach for app.poller.
from app.services.cheese_service import process_cheese_update, unlink_deleted_tracker
from app.services.redis_service import get_redis_client, publish_event
from app.services.filtering_service import fetch_group_members_lookup, evaluate_item_filter_status
from app.services import milestone_template_service
from app.services.retention_service import run_all_retention_tasks
from app.services.push_history import (
    history_push_users, build_history_payload, newest_relevant_hint, item_start, hint_start
)
from app.services.push_message import build_message, log_failed_sends, history_fits, data_only_push_enabled

from . import POLLING_INTERVAL_SECONDS, SUPERVISOR_INTERVAL_SECONDS

thread_local_data = local()
load_dotenv()

def chunked_iterable(iterable, size):
    """Yields successive chunks from an iterable."""
    it = iter(iterable)
    while True:
        chunk = tuple(itertools.islice(it, size))
        if not chunk:
            break
        yield chunk

# Limit concurrent requests to Cheese Tracker API to avoid rate limits
CHEESE_POLL_SEMAPHORE_LIMIT = 3
cheese_semaphore = asyncio.Semaphore(CHEESE_POLL_SEMAPHORE_LIMIT)

# #352: consecutive Cheese not-founds, one poll apart, before a tracker counts as
# deleted. The x-ct-settings check rules out proxies, not Cheese itself: a
# restored database or a bad deploy answers 404 with Cheese's own header too, and
# nothing re-links a room automatically once it is unlinked.
CHEESE_DELETED_CONFIRMATIONS = 2
# A breaker on top of that, for a Cheese incident that outlasts the confirmation.
# Real deletions are rare; this many in an hour means Cheese is wrong, not that
# everyone deleted their trackers at once. Held rooms keep polling and unlink
# once the window clears.
CHEESE_UNLINK_LIMIT_PER_HOUR = 10
_recent_cheese_unlinks = []

# Limit concurrent requests to each Archipelago host
AP_POLL_SEMAPHORE_LIMIT = 5
GATEKEEPER_TIMEOUT_SECONDS = 15
TRACKER_FETCH_TIMEOUT_SECONDS = 30
HOST_BREAKER_FAILURE_THRESHOLD = 5
HOST_BREAKER_INITIAL_COOLDOWN_SECONDS = 60
HOST_BREAKER_MAX_COOLDOWN_SECONDS = 300
HOST_BREAKER_PROBE_TIMEOUT_SECONDS = 120
# Setup retry delay after a host outage, which does not raise failed_poll_count
# and so gets no backoff from it.
SETUP_OUTAGE_RETRY_SECONDS = 120
# Capped per host with no shared total: under aiohttp's default total of 100, one
# hanging host can take every connection and stall the healthy ones.
MAX_CONNECTIONS_PER_HOST = 100

import threading


def _normalize_host(hostname):
    return (hostname or '').strip().lower()


def _is_host_outage(status_code, payload):
    """True for connection/timeout errors, 429s, 5xx responses, or non-dict 200 maintenance pages."""
    return (
        status_code in (0, 429)
        or status_code >= 500
        or (status_code == 200 and not isinstance(payload, dict))
    )


def get_ap_poll_semaphore(hostname):
    """Per-host poll semaphore scoped to the current thread's running event loop."""
    running_loop = asyncio.get_running_loop()
    cache = getattr(thread_local_data, "ap_poll_semaphores", None)
    if cache is None or cache[0] is not running_loop:
        cache = (running_loop, {})
        thread_local_data.ap_poll_semaphores = cache
    host = _normalize_host(hostname)
    semaphores = cache[1]
    if host not in semaphores:
        semaphores[host] = asyncio.Semaphore(AP_POLL_SEMAPHORE_LIMIT)
    return semaphores[host]


class HostCircuitBreaker:
    """In-memory per-host circuit breaker that pauses polling for unreachable hosts."""

    def __init__(
        self,
        failure_threshold=HOST_BREAKER_FAILURE_THRESHOLD,
        initial_cooldown=HOST_BREAKER_INITIAL_COOLDOWN_SECONDS,
        max_cooldown=HOST_BREAKER_MAX_COOLDOWN_SECONDS,
        probe_timeout=HOST_BREAKER_PROBE_TIMEOUT_SECONDS,
        clock=time.monotonic,
    ):
        self.failure_threshold = failure_threshold
        self.initial_cooldown = initial_cooldown
        self.max_cooldown = max_cooldown
        self.probe_timeout = probe_timeout
        self._clock = clock
        self._lock = threading.Lock()
        self._hosts = {}

    def _entry(self, host):
        return self._hosts.setdefault(host, {
            'consecutive_failures': 0,
            'open_count': 0,
            'retry_at': None,
            'probe_in_flight': False,
            'probe_started_at': None,
        })

    def acquire(self, hostname):
        """Return 'closed', 'probe' (single half-open probe), or None while paused."""
        host = _normalize_host(hostname)
        if not host:
            return 'closed'
        with self._lock:
            entry = self._hosts.get(host)
            if not entry or entry['retry_at'] is None:
                return 'closed'
            now = self._clock()
            if now < entry['retry_at']:
                return None
            if entry['probe_in_flight']:
                started = entry['probe_started_at']
                if started is None or (now - started) < self.probe_timeout:
                    return None
            entry['probe_in_flight'] = True
            entry['probe_started_at'] = now
            return 'probe'

    def is_open(self, hostname):
        host = _normalize_host(hostname)
        if not host:
            return False
        with self._lock:
            entry = self._hosts.get(host)
            if not entry or entry['retry_at'] is None:
                return False
            now = self._clock()
            if now < entry['retry_at']:
                return True
            if entry['probe_in_flight']:
                started = entry['probe_started_at']
                return started is not None and (now - started) < self.probe_timeout
            return False

    def record_success(self, hostname):
        host = _normalize_host(hostname)
        if not host:
            return
        with self._lock:
            entry = self._hosts.pop(host, None)
            if entry and (entry['open_count'] > 0 or entry['retry_at'] is not None):
                logging.info(f"[CIRCUIT_BREAKER] Host '{host}' recovered; resuming polls.")

    def record_failure(self, hostname, *, from_probe=False):
        host = _normalize_host(hostname)
        if not host:
            return
        with self._lock:
            now = self._clock()
            entry = self._entry(host)
            if entry['retry_at'] is not None:
                # Ignore late failures from requests sent before the breaker tripped.
                if not (from_probe and entry['probe_in_flight']):
                    return
                entry['open_count'] += 1
                cooldown = min(self.initial_cooldown * (2 ** (entry['open_count'] - 1)), self.max_cooldown)
                entry['retry_at'] = now + cooldown
                entry['probe_in_flight'] = False
                entry['probe_started_at'] = None
                logging.warning(
                    f"[CIRCUIT_BREAKER] Host '{host}' probe failed; pausing polls for {cooldown}s."
                )
                return

            entry['consecutive_failures'] += 1
            if entry['consecutive_failures'] >= self.failure_threshold:
                entry['open_count'] = 1
                cooldown = self.initial_cooldown
                entry['retry_at'] = now + cooldown
                entry['probe_in_flight'] = False
                entry['probe_started_at'] = None
                logging.warning(
                    f"[CIRCUIT_BREAKER] Host '{host}' marked down after "
                    f"{entry['consecutive_failures']} consecutive failures; pausing polls for {cooldown}s."
                )

    def release_probe(self, hostname):
        host = _normalize_host(hostname)
        if not host:
            return
        with self._lock:
            entry = self._hosts.get(host)
            if entry and entry['probe_in_flight']:
                entry['probe_in_flight'] = False
                entry['probe_started_at'] = None

    def reset(self):
        with self._lock:
            self._hosts.clear()


host_breaker = HostCircuitBreaker()

# Limit concurrent DB processing to prevent CPU saturation waves (thread-safe for multi-event-loop execution)
DB_PROCESS_SEMAPHORE_LIMIT = 3
db_process_semaphore = threading.Semaphore(DB_PROCESS_SEMAPHORE_LIMIT)

_active_immediate_polls = set()
_active_immediate_polls_lock = threading.Lock()

from concurrent.futures import ThreadPoolExecutor
_immediate_poll_executor = ThreadPoolExecutor(max_workers=5)

SEMAPHORE_WAIT_WARNING_THRESHOLD = 60


# Global locks for datapackage fetching to avoid TOCTOU race condition
datapackage_locks = {}


# =============================================================================
# CORE HELPERS & SETUP
# =============================================================================

async def close_aiohttp_session():
    session = getattr(thread_local_data, "aiohttp_session", None)
    if session:
        await session.close()
        logging.info("[POLLER] Aiohttp session closed.")
    if hasattr(thread_local_data, "aiohttp_session"):
        del thread_local_data.aiohttp_session

def get_aiohttp_session():
    if not hasattr(thread_local_data, "aiohttp_session") or thread_local_data.aiohttp_session.closed:
        
        headers = {
            "User-Agent": get_user_agent_string()
        }

        ssl_context = ssl.create_default_context(cafile=certifi.where())

        thread_local_data.aiohttp_session = aiohttp.ClientSession(
            connector=SSRFProtectedTCPConnector(
                ssl=ssl_context, limit=0, limit_per_host=MAX_CONNECTIONS_PER_HOST
            ),
            connector_owner=True,
            headers=headers, 
            cookie_jar=aiohttp.DummyCookieJar()
        )
    return thread_local_data.aiohttp_session

def log_resource_usage(app):
    """Logs the current CPU and Memory usage of this script."""
    if not app.config.get('DEBUG'): return
    cpu_usage = process.cpu_percent(interval=None)
    memory_info = process.memory_info()
    memory_mb = memory_info.rss / (1024 * 1024)
    logging.debug(f"[RESOURCES] CPU: {cpu_usage:.2f}% | Memory: {memory_mb:.2f} MB")

def _extract_ap_room_id(url_string):
    if not url_string: return None
    try:
        parsed = urlparse(url_string)
        parts = parsed.path.strip('/').split('/')
        if len(parts) >= 2 and parts[0] == 'room':
            return parts[1]
    except Exception:
        pass
    return None


async def send_push_notifications(notifications, device_tokens, loop, platform='android', history=None,
                                  data_only_tokens=None):
    """
    `history` is the item payload for this user's batch (see push_history), sent to Android
    only and on each message it fits in: the app ignores a copy it has already stored.
    `data_only_tokens` are the tokens whose app takes data-only pushes (#501); see push_message.
    """
    platform = (platform or 'android').lower().strip()
    if platform not in ['android', 'ios']:
        platform = 'android'
    firebase_app = get_firebase_app(platform=platform)
    if not firebase_app or not notifications or not device_tokens: return

    from firebase_admin import exceptions, messaging

    data_only_tokens = data_only_tokens or set()
    messages = []
    for content in notifications:
        try:
            logging.info(f"[NOTIFIER] Preparing {platform} notification for {len(device_tokens)} devices. Title: {content['title']} | Body: {content['body']}")
        except Exception as e:
            logging.error(f"[NOTIFIER] Error creating log message: {e}")

        prepared = {}
        for token in device_tokens:
            messages.append(build_message(
                content, token, platform, data_only=token in data_only_tokens, history=history,
                prepared=prepared
            ))

    if not messages: return

    for i in range(0, len(messages), 10):
        chunk = messages[i:i + 10]
        try:
            logging.info(f"[FCM] Sending a chunk of {len(chunk)} messages for {platform}...")
            response = await loop.run_in_executor(None, lambda: messaging.send_each(chunk, app=firebase_app))
            log_failed_sends(response.responses, f"poller, {platform}")

            unregistered_tokens = []
            other_not_found = 0
            for idx, res in enumerate(response.responses):
                if not res.success:
                    # Prune only on FCM's explicit UNREGISTERED answer. A bare
                    # 404 (wrong Firebase project, bad endpoint) would otherwise
                    # delete every device we try to notify. See #389.
                    if isinstance(res.exception, messaging.UnregisteredError):
                        unregistered_tokens.append(chunk[idx].token)
                    elif isinstance(res.exception, exceptions.NotFoundError):
                        other_not_found += 1

            if other_not_found:
                logging.error(
                    f"[FCM] {other_not_found} of {len(chunk)} {platform} sends got a 404 that is not an "
                    f"unregistered token. Check the Firebase project and key file; devices were kept."
                )

            if unregistered_tokens:
                logging.info(f"[FCM] Found {len(unregistered_tokens)} invalid devices. Removing from DB.")
                await loop.run_in_executor(None, db_remove_invalid_tokens, unregistered_tokens)
                
        except Exception as e:
            logging.error(f"[FCM] A critical error occurred while sending a chunk: {e}", exc_info=True)
        
        if i + 10 < len(messages):
            await asyncio.sleep(1)

def _log_payload_coverage(db_id, user_id, history, notifications, user_tokens, data_only_tokens, reason):
    """
    One line per user batch with item or hint pushes: whether its items and hint changes rode
    along (#416), and if not, why. `grep "[PUSH_PAYLOAD]"` on prod shows what share of these
    pushes would still need a sync, which is the cost of #501's data-only pushes. Returns the
    payload to send: None once it fits none of the batch's messages.

    Reasons: mixed_batch (a finish or a milestone in the batch), too_large (more rows than
    fit), cursor_error, build_error.

    `data_only_devices` counts devices that registered for data-only pushes; `switch=off` says
    the kill switch is sending them the notification message anyway.
    """
    android_devices = len(user_tokens.get('android') or [])
    if not android_devices:
        return history
    devices = f"data_only_devices={len(data_only_tokens)}/{android_devices}"
    if not data_only_push_enabled():
        devices += " switch=off"
    if history:
        fitting = sum(1 for n in notifications if history_fits(n, history))
        if fitting:
            parsed = json.loads(history)
            logging.info(
                f"[PUSH_PAYLOAD] room={db_id} user={user_id} carried items={len(parsed.get('items', []))} "
                f"hints={len(parsed.get('hints', []))} "
                f"bytes={len(history.encode('utf-8'))} messages={fitting}/{len(notifications)} {devices}"
            )
            return history
        reason = 'too_large'
    logging.info(f"[PUSH_PAYLOAD] room={db_id} user={user_id} withheld reason={reason} {devices}")
    return None


def _store_push_cursors(session, room_db_id, user_id, slots_by_id, sub, item_cursors, hint_cursor):
    """
    Where a user's next payload starts (see push_history): `item_cursors` per slot and
    `hint_cursor`, each null when this push went without a payload.

    Plain UPDATEs rather than attribute changes on the loaded rows: a slot untracked or a room
    deleted while the poll ran then updates nothing, where a flush of the loaded row would raise
    StaleDataError and roll back the whole poll. Values that have not changed are not written.
    """
    for slot_id, slot in slots_by_id.items():
        value = item_cursors.get(slot_id)
        if slot.push_item_cursor != value:
            session.query(UserTrackedSlot).filter_by(
                user_id=user_id, room_id=room_db_id, slot_id=slot_id
            ).update({'push_item_cursor': value}, synchronize_session=False)
    if sub is not None and sub.push_hint_cursor != hint_cursor:
        session.query(UserRoomSubscription).filter_by(
            user_id=user_id, room_id=room_db_id
        ).update({'push_hint_cursor': hint_cursor}, synchronize_session=False)


def db_remove_invalid_tokens(tokens_to_remove):
    """Synchronously removes invalid FCM tokens from the database."""
    session = Session()
    try:
        # Named per device so a user's "no notifications" report can be traced
        # to the prune that caused it (#364).
        for user_id, android_id in session.query(Device.user_id, Device.android_id).filter(
                Device.fcm_token.in_(tokens_to_remove)):
            logging.info(f"[FCM] Removing invalid token for user {user_id} device {android_id or 'legacy'}.")
        session.query(Device).filter(Device.fcm_token.in_(tokens_to_remove)).delete(synchronize_session=False)
        session.commit()
    except Exception as e:
        logging.error(f"[FCM_DB_ERROR] Error removing invalid tokens: {e}")
        session.rollback()
    finally:
        Session.remove()

async def fetch_json(url, headers=None):
    session = get_aiohttp_session()
    try:
        async with session.get(url, timeout=30) as response:
            if response.status == 429:
                retry_after = response.headers.get("Retry-After", "unknown")
                logging.warning(f"[HTTP_429] Rate limited on {url}. Retry-After: {retry_after}")
                return None
            
            response.raise_for_status()
            return await response.json()
    except Exception as e:
        logging.warning(f"[HTTP_ERROR] Failed to fetch {url}: {format_http_error(e)}")
        return None

async def fetch_cheese_tracker(url):
    """GET a Cheese tracker: (payload, status, answered_by_cheese).

    fetch_json collapses every failure to None, which cannot tell a deleted
    tracker from an outage (#352). The status is not enough on its own either:
    a proxy or a wrong CHEESE_BASE_URL can 404 too, and treating that as
    deletion would unlink every library at once. Cheese stamps x-ct-settings on
    its own responses, 404s included, so a 404 carrying it is Cheese saying the
    tracker does not exist.

    payload is only set for a 200 with a JSON object. status is 0 when the
    request never got a response.
    """
    session = get_aiohttp_session()
    try:
        async with session.get(url, timeout=30) as response:
            answered_by_cheese = 'x-ct-settings' in response.headers
            if response.status == 429:
                retry_after = response.headers.get("Retry-After", "unknown")
                logging.warning(f"[HTTP_429] Rate limited on {url}. Retry-After: {retry_after}")
                return None, response.status, answered_by_cheese
            if response.status != 200:
                if not (response.status == 404 and answered_by_cheese):
                    logging.warning(f"[HTTP_ERROR] Failed to fetch {url}: status {response.status}")
                return None, response.status, answered_by_cheese
            try:
                payload = await response.json(content_type=None)
            except ValueError:
                # A misrouted base URL answers 200 with the site's HTML shell.
                payload = None
            if not isinstance(payload, dict):
                logging.warning(f"[HTTP_ERROR] {url} did not return a JSON object.")
                return None, response.status, answered_by_cheese
            return payload, response.status, answered_by_cheese
    except Exception as e:
        logging.warning(f"[HTTP_ERROR] Failed to fetch {url}: {format_http_error(e)}")
        return None, 0, False

# =============================================================================
# POLL LOGIC & SUBROUTINES
# =============================================================================

def _parse_player_checks_done(tracker_data):
    """
    Builds {slot_id: checks_done_count} from /api/tracker's 'player_checks_done'.

    Entries carry a 'team', but nothing else in this poller is team-aware
    (the player_status parsing below ignores it too) and multi-team rooms are
    effectively unused in the wild. Team 0 only, consistent with the rest.

    Returns: (counts_by_slot, payload_was_present)
    """
    raw = tracker_data.get('player_checks_done')
    if not isinstance(raw, list) or not raw:
        return {}, False

    counts = {}
    for entry in raw:
        if not isinstance(entry, dict):
            continue
        if entry.get('team', 0) != 0:
            continue

        slot_id = entry.get('player')
        locations = entry.get('locations')
        if slot_id is None or not isinstance(locations, (list, tuple, set)):
            continue

        try:
            counts[int(slot_id)] = len(locations)
        except (TypeError, ValueError):
            continue

    return counts, True


def _check_player_completion(tracker_data, players_list, room_db_id, users_by_id, prefs_by_user_slot, tracked_slots_by_user, backfill_check_set, full_name_map, short_name_map, aliases_by_user, prior_checks_known=False):
    """
    Determines per-slot completion facts and fires 'Player(s) Finished!' notifications.

    Two independent facts are tracked per slot and cached in cached_players_json:
      is_finished     -- ClientStatus 30 (goal). Keeps its original name because it
                         is also the wire field that older app builds read.
      has_all_checks  -- checks_done >= total_locations, i.e. nothing left to send.

    Users choose which combination counts as "finished" (see evaluate_finished), so
    "just became finished" is per-user and cannot be derived from one shared flag
    flipping. Both facts are cached instead, and each user's transition is computed
    from their own previous-vs-current evaluation.

    Returns:
        (notifications_dict, goaled_ids, all_checks_ids, checks_counts, players_list_updated)
    """
    notifications_by_user = {}
    goaled_ids = set()
    all_checks_ids = set()

    # 1. Parse Status from 'player_status' (Network Truth)
    network_finished_ids = set()
    player_statuses_raw = tracker_data.get('player_status', {})
    if isinstance(player_statuses_raw, dict):
        network_finished_ids.update({int(p) for p, s in player_statuses_raw.items() if s == 30})
    elif isinstance(player_statuses_raw, list):
            for status_info in player_statuses_raw:
                if isinstance(status_info, dict) and status_info.get('status') == 30 and 'player' in status_info:
                    network_finished_ids.add(status_info.get('player'))

    checks_counts, has_checks_data = _parse_player_checks_done(tracker_data)

    # Whether check counts are trustworthy for this room at all. A room we have
    # never successfully read counts for -- including hosts that do not serve
    # player_checks_done -- stays unknown, and every definition degrades to
    # goal-only rather than reporting goaled slots as unfinished.
    checks_known = has_checks_data or prior_checks_known

    # 2. Update Cache & Build Final Truth
    players_list_updated = False
    just_goaled_count = 0
    # slot_id -> (prev_goaled, prev_all_checks, now_goaled, now_all_checks)
    changed_slots = {}

    has_status_data = len(tracker_data.get('player_status', {})) > 0

    for player in players_list:
        slot_id = player.get('slot_id')

        prev_goaled = bool(player.get('is_finished', False))
        prev_all_checks = bool(player.get('has_all_checks', False))

        # --- Goal ---
        is_actually_finished = slot_id in network_finished_ids
        if is_actually_finished:
            now_goaled = True
        elif has_status_data:
            # Only trust an absent status as "not goaled" when we actually got
            # status data; otherwise hold the previous value.
            now_goaled = False
        else:
            now_goaled = prev_goaled

        if now_goaled and not prev_goaled:
            just_goaled_count += 1
        elif prev_goaled and not now_goaled:
            logging.info(f"[POLLER_FIX][RoomDBID:{room_db_id}] Reverting 'Finished' status for Slot {slot_id}.")

        # --- All checks ---
        # total_locations of 0 is the sentinel for "static tracker fetch failed"
        # (see the has_total_locations re-setup guard), never a completed slot.
        total_locations = player.get('total_locations', 0) or 0
        if has_checks_data and total_locations > 0:
            now_all_checks = checks_counts.get(slot_id, 0) >= total_locations
        else:
            now_all_checks = prev_all_checks

        if now_goaled != prev_goaled or now_all_checks != prev_all_checks:
            player['is_finished'] = now_goaled
            player['has_all_checks'] = now_all_checks
            players_list_updated = True
            changed_slots[slot_id] = (prev_goaled, prev_all_checks, now_goaled, now_all_checks)
        elif 'has_all_checks' not in player:
            # Backfill the new key onto rooms cached before this field existed,
            # without counting it as a state change.
            player['has_all_checks'] = now_all_checks
            players_list_updated = True

        if now_goaled:
            goaled_ids.add(slot_id)
        if now_all_checks:
            all_checks_ids.add(slot_id)

    if just_goaled_count:
        logging.info(f"[POLLER_ACTION][RoomDBID:{room_db_id}] {just_goaled_count} player(s) just goaled.")

    # 3. Generate Notifications
    #
    # Evaluated per user against their own definition, so two users tracking the
    # same slot can legitimately be notified on different polls.
    if changed_slots:
        now_utc = datetime.now(timezone.utc)
        for user_id, tracked_slots in tracked_slots_by_user.items():
            user_prefs = users_by_id.get(user_id)
            if not user_prefs: continue

            relevant_slot_ids = [s for s in changed_slots if s in tracked_slots]
            if not relevant_slot_ids: continue

            names_to_notify = []

            use_condensed = user_prefs.use_condensed_messages_default
            remove_emojis = user_prefs.remove_emojis_default
            first_slot_id = relevant_slot_ids[0]
            first_slot_prefs = prefs_by_user_slot.get(user_id, {}).get(first_slot_id)
            if first_slot_prefs:
                if first_slot_prefs.use_condensed_messages is not None:
                    use_condensed = first_slot_prefs.use_condensed_messages
                if first_slot_prefs.remove_emojis is not None:
                    remove_emojis = first_slot_prefs.remove_emojis

            current_name_map = short_name_map if use_condensed else full_name_map

            for slot_id in relevant_slot_ids:
                slot_prefs = prefs_by_user_slot.get(user_id, {}).get(slot_id)
                if not slot_prefs: continue

                prev_goaled, prev_all_checks, now_goaled, now_all_checks = changed_slots[slot_id]
                definition = resolve_finished_definition(user_prefs, slot_prefs)

                prev_checks_fact = prev_all_checks if checks_known else None
                now_checks_fact = now_all_checks if checks_known else None

                was_finished = evaluate_finished(prev_goaled, prev_checks_fact, definition)
                is_finished = evaluate_finished(now_goaled, now_checks_fact, definition)

                # Only the false -> true edge notifies. Anything else (still
                # finished, un-finished by a status revert) stays quiet.
                if was_finished or not is_finished:
                    continue

                if (user_id, slot_id) in backfill_check_set:
                    logging.debug(f"[NOTIFY_SKIP][RoomDBID:{room_db_id}] User {user_id} tracking Slot {slot_id} is backfilling. Suppressing 'Finished' notification.")
                    continue

                # Snooze still applies. notify_finished is no longer the escape hatch
                # (see below), so without this a globally snoozed user -- or one who
                # snoozed this exact slot -- would have no way at all to stay quiet.
                # The item, hint, and milestone paths all check this already.
                if is_snoozed(user_prefs, slot_prefs, now_utc, user_id, slot_id, "finish"):
                    continue

                # Deliberately NOT gated on notify_finished. That preference governs
                # whether items and hints keep arriving for a slot that has already
                # finished (see the suppression checks in _resolve_names_and_notify),
                # not whether you are told it finished in the first place.
                #
                # The finish is a one-off event and the thing most users turning the
                # preference off are actually trying to stop is the ongoing stream
                # afterwards -- silencing the announcement too meant they simply never
                # learned a slot was done.
                player_name = current_name_map.get(slot_id, f"Player {slot_id}")
                names_to_notify.append(player_name)

            if not names_to_notify:
                continue

            player_names_str = ", ".join(names_to_notify)
            alias = aliases_by_user.get(user_id, "Unknown Room")
            icon = "" if remove_emojis else "🏁 "

            notifications_by_user.setdefault(user_id, []).append({
                'title': f"{icon}Player(s) Finished!",
                'body': f"{player_names_str} has finished in '{alias}'!",
                'type': 'player_finish',
                'details': (room_db_id, user_id, player_names_str)
            })

    return notifications_by_user, goaled_ids, all_checks_ids, checks_counts, checks_known, players_list_updated

def _process_received_items(tracker_data, room_uuid, room_db_id, existing_items_in_db, tracked_slots_by_user, game_map, game_checksums, has_item_history, index_floor_by_slot=None):
    """
    Iterates player_items_received, dedupes against DB, creates objects, and preps notifications.

    `index_floor_by_slot` is {slot_id: highest item_index already processed},
    read from TrackedRoom.item_index_watermark_json. It is the half of the dedup
    that survives a retention purge; `existing_items_in_db` is derived from the
    very rows retention deletes, so on its own it lets a purged index look new.
    Absent or empty, the behaviour is exactly what it was before retention.
    """
    items_to_add = []
    new_items_for_notify = []
    cache_keys_to_fetch = set()
    items_in_this_batch = set()
    
    items_processed_count = 0
    items_skipped_classification = 0
    items_skipped_duplicate = 0
    items_added_count = 0
    items_skipped_backfill = 0
    added_items_details = []

    existing_items_by_index = set()
    if isinstance(existing_items_in_db, set):
        for entry in existing_items_in_db:
            if len(entry) == 2:
                existing_items_by_index.add(entry)
            elif len(entry) == 4:
                r_id, idx, i_id, l_id = entry
                if idx is not None:
                    existing_items_by_index.add((r_id, idx))

    for p_items in tracker_data.get('player_items_received', []):
        rid = p_items.get('player')
        if not isinstance(rid, int): continue

        is_tracked_by_anyone = False
        for tracked_slots in tracked_slots_by_user.values():
            if rid in tracked_slots:
                is_tracked_by_anyone = True
                break
        if not is_tracked_by_anyone:
            continue

        # Everything at or below the watermark has been processed before, whether
        # or not its row still exists. Checked ahead of the history set because
        # the history set is the part retention erodes.
        index_floor = (index_floor_by_slot or {}).get(rid)

        for item_index, item_tuple_data in enumerate(p_items.get('items', [])):
            items_processed_count += 1
            if index_floor is not None and item_index <= index_floor:
                items_skipped_duplicate += 1
                continue
            try:
                if len(item_tuple_data) < 4: continue
                item_id, loc_id, send_id, flags = item_tuple_data
                item_id, loc_id, send_id = int(item_id), int(loc_id), int(send_id)
            except (ValueError, TypeError, IndexError) as e:
                continue 

            item_key_db_index = (rid, item_index)
            item_key_batch = (room_uuid, rid, item_index) 

            is_in_db = (item_key_db_index in existing_items_by_index)
            if is_in_db or (item_key_batch in items_in_this_batch):
                items_skipped_duplicate += 1
                continue

            items_to_add.append(NotifiedItem(
                room_id=room_uuid,
                receiving_slot_id=rid,
                sending_slot_id=send_id,
                item_id=item_id,
                location_id=loc_id,
                item_index=item_index,
                item_flags=flags,
                timestamp=datetime.now(timezone.utc)
            ))
            items_in_this_batch.add(item_key_batch)
            items_added_count += 1
            added_items_details.append(f"(Slot:{rid}, Index:{item_index}, Item:{item_id})")

            if has_item_history: 
                receiver_game = game_map.get(rid, "Unknown")
                game_checksum = game_checksums.get(receiver_game)
                if game_checksum:
                    cache_keys_to_fetch.add((game_checksum, 'item', item_id))

                sender_game = game_map.get(send_id, "Unknown")
                sender_checksum = game_checksums.get(sender_game)
                if sender_checksum:
                    cache_keys_to_fetch.add((sender_checksum, 'location', loc_id))
                
                new_items_for_notify.append({
                    'item_key_batch': item_key_batch,
                    'receiving_slot_id': rid,
                    'sending_slot_id': send_id,
                    'item_id': item_id,
                    'location_id': loc_id,
                    'flags': flags,
                    'receiver_game': receiver_game,
                    'game_checksum': game_checksum,
                    'sender_game': sender_game,
                    'sender_checksum': sender_checksum
                })
            else:
                items_skipped_backfill += 1

    if items_processed_count > 0: 
        added_str = ", ".join(added_items_details) if added_items_details else "None"
        logging.debug(f"[POLLER_DEBUG][RoomDBID:{room_db_id}] Items: Proc={items_processed_count}, SkipClass={items_skipped_classification}, SkipDupe={items_skipped_duplicate}, Added={items_added_count}")
    
    if items_skipped_backfill > 0:
        logging.info(f"[POLLER_INFO][RoomDBID:{room_db_id}] Suppressed {items_skipped_backfill} item notifications (backfill).")

    return items_to_add, new_items_for_notify, cache_keys_to_fetch, items_added_count

def _process_hints(tracker_data, room_uuid, room_db_id, existing_hints_map, game_map, game_checksums, has_hint_history):
    """
    Iterates hints, dedupes, creates objects, detects found hints, preps notifications.
    NOW: Filters by Item Flags (Progression/Useful only).
    """
    hints_to_add = []
    new_hints_for_notify = []
    cache_keys_to_fetch = set()
    just_found_hint_item_loc_pairs = set()
    hints_in_this_batch = set()

    hints_processed_count = 0
    hints_added_count = 0
    hints_skipped_backfill = 0
    hints_skipped_classification = 0
    hints_skipped_found = 0

    for p_hints in tracker_data.get('hints', []):
         for hint_data in p_hints.get('hints', []):
            hints_processed_count += 1
            try:
                if len(hint_data) < 5: continue 
                
                io_id = int(hint_data[0])
                lo_id = int(hint_data[1])
                loc_id = int(hint_data[2])
                item_id = int(hint_data[3])
                is_found_from_tracker = bool(hint_data[4])
                flags = int(hint_data[6]) if len(hint_data) > 6 else 0
                
            except (ValueError, IndexError):
                continue

            hint_key_db = (io_id, lo_id, item_id, loc_id)
            hint_key_batch = (room_uuid, io_id, lo_id, item_id, loc_id)

            existing_hint_obj = existing_hints_map.get(hint_key_db)

            if not existing_hint_obj:
                if hint_key_batch in hints_in_this_batch: continue
                
                hints_to_add.append(NotifiedHint(
                    room_id=room_uuid,
                    item_owner_id=io_id,
                    location_owner_id=lo_id,
                    item_id=item_id,
                    location_id=loc_id,
                    is_found=is_found_from_tracker,
                    timestamp=datetime.now(timezone.utc),
                    item_flags=flags
                ))
                hints_in_this_batch.add(hint_key_batch)
                hints_added_count += 1

                if has_hint_history:
                    if is_found_from_tracker:
                        # Already found the first time we ever see it: the location was
                        # checked before this poll, so the item is long gone and a
                        # "New Hint!" tells the user nothing they can act on. The pair
                        # is still recorded so the item notification keeps its bulb
                        # prefix when the two land in the same cycle (issue #15), and
                        # the row is still stored above so hint history stays complete
                        # -- the history view hides found hints by default anyway.
                        just_found_hint_item_loc_pairs.add((loc_id, item_id))
                        hints_skipped_found += 1
                    else:
                        io_game = game_map.get(io_id, "Unknown")
                        lo_game = game_map.get(lo_id, "Unknown")
                        io_checksum = game_checksums.get(io_game)
                        lo_checksum = game_checksums.get(lo_game)

                        if io_checksum:
                            cache_keys_to_fetch.add((io_checksum, 'item', item_id))
                        if lo_checksum:
                            cache_keys_to_fetch.add((lo_checksum, 'location', loc_id))

                        new_hints_for_notify.append({
                            'hint_key_batch': hint_key_batch,
                            'io_id': io_id, 'lo_id': lo_id, 'item_id': item_id, 'loc_id': loc_id,
                            'io_game': io_game, 'lo_game': lo_game,
                            'io_checksum': io_checksum, 'lo_checksum': lo_checksum,
                            'flags': flags
                        })
                else:
                    hints_skipped_backfill += 1
            
            else:
                if is_found_from_tracker and not existing_hint_obj.is_found:
                    existing_hint_obj.is_found = True                     
                    existing_hint_obj.timestamp = datetime.now(timezone.utc)                    
                    existing_hint_obj.updated_at = datetime.utcnow()
                    just_found_hint_item_loc_pairs.add((loc_id, item_id))                    
                    logging.debug(f"[POLLER_HINT_UPDATE] Marked hint {item_id} as found. Bumped timestamp.")
    
    if hints_processed_count > 0:
         logging.debug(f"[POLLER_DEBUG][RoomDBID:{room_db_id}] Hints: Proc={hints_processed_count}, SkipClass={hints_skipped_classification}, Added={hints_added_count}")
    if hints_skipped_backfill > 0:
        logging.info(f"[POLLER_INFO][RoomDBID:{room_db_id}] Suppressed {hints_skipped_backfill} hint notifications (backfill).")
    if hints_skipped_found > 0:
        logging.info(f"[POLLER_INFO][RoomDBID:{room_db_id}] Suppressed {hints_skipped_found} hint notifications (already found).")

    return hints_to_add, new_hints_for_notify, cache_keys_to_fetch, just_found_hint_item_loc_pairs

def _slot_is_finished_for_user(slot_id, goaled_ids, all_checks_ids, user_prefs, slot_prefs, checks_known):
    """
    Whether one slot reads as finished for one user, under their own definition.

    checks_known False means the room has no trustworthy check counts, so the
    all-checks fact is passed as unknown and every definition falls back to goal.
    """
    has_all_checks = (slot_id in all_checks_ids) if checks_known else None
    definition = resolve_finished_definition(user_prefs, slot_prefs)
    return evaluate_finished(slot_id in goaled_ids, has_all_checks, definition)


def _room_is_complete(total_players, goaled_ids, all_checks_ids, checks_known, totals_known=True):
    """
    Whether a room should stop being polled entirely.

    is_complete gates every room-selection query and is never reset, so this has
    to be conservative: a room marked complete while items are still being sent
    goes dark permanently and every subscriber silently stops getting notified.

    All-goaled alone is not sufficient. With release disabled, goaling leaves a
    player's remaining locations unchecked and they keep playing so other players
    still receive their items -- a normal, long-lived state in those communities,
    and the bug in issue #263. Require the room to be drained as well.

    Deliberately room-global and independent of per-user finished definitions:
    there is no user to attribute the column to, and letting a preference feed
    into it would let one user's setting drive polling cost for everyone.

    When check counts are unknown -- a host that never serves player_checks_done
    -- this falls back to goal-only. Requiring a fact the host cannot supply
    would keep those rooms polling until db_check_stale_rooms suspends them, for
    no correctness gain.

    totals_known is the same escape hatch for the other half of the comparison.
    has_all_checks is checks_done >= total_locations, so a slot whose
    total_locations is 0 -- the sentinel for a static-tracker fetch that came back
    without player_locations_total -- can never satisfy it. Those rooms are not
    self-healing either: the re-setup guard only tests that the total_locations
    key is present, not that it holds a real number. Without this, such a room
    would be permanently ineligible for completion even though its checks are
    perfectly well known, and would poll until the stale sweep suspended it.
    """
    if total_players <= 0:
        return False
    if len(goaled_ids) < total_players:
        return False
    if not (checks_known and totals_known):
        return True
    return len(all_checks_ids) >= total_players


def _resolve_names_and_notify(session, room_db_id, room_uuid, game_checksums, cache_keys_to_fetch, new_items_for_notify, new_hints_for_notify, users_by_id, prefs_by_user_slot, tracked_slots_by_user, aliases_by_user, full_name_map, short_name_map, backfill_check_set, just_found_hint_item_loc_pairs, goaled_ids, all_checks_ids, checks_known, connected_slots_set, item_counts):
    """
    Fetches names from DB in chunks and constructs final notification payloads.
    Applies filtering, backfill checks, ignore lists, alias/condensed formatting, and snooze logic.
    """
    notifications_by_user = {}
    name_lookup_map = {}
    
    # We capture the current time once at the start of the batch for consistent comparison
    now_utc = datetime.now(timezone.utc)

    # 0. Pre-fetch Threshold Groups for all slots in this batch
    all_db_slot_ids = []
    for user_slots in prefs_by_user_slot.values():
        for slot_obj in user_slots.values():
            all_db_slot_ids.append(slot_obj.id)
    
    groups_by_slot = {}  # user_tracked_slot_id -> [ThresholdGroup]
    if all_db_slot_ids:
        try:
            from sqlalchemy.orm import selectinload
            groups = session.query(ThresholdGroup).options(
                selectinload(ThresholdGroup.items)
            ).filter(
                ThresholdGroup.user_tracked_slot_id.in_(all_db_slot_ids),
                ThresholdGroup.is_triggered == False
            ).all()
            for g in groups:
                groups_by_slot.setdefault(g.user_tracked_slot_id, []).append(g)
        except Exception as e:
            logging.error(f"[POLLER_THRESHOLD_ERROR] Failed to fetch threshold groups: {e}")

    # 0.5. Pre-fetch group memberships for the checksums involved in this poll batch.
    # Include both item checksums and hint item-owner checksums, so group-based
    # ignore/whitelist rules resolve for hint notifications too (item groups are
    # version-specific, keyed by datapackage checksum).
    filter_checksums = set()
    for item in new_items_for_notify:
        if item.get('game_checksum'):
            filter_checksums.add(item['game_checksum'])
    for h in new_hints_for_notify:
        if h.get('io_checksum'):
            filter_checksums.add(h['io_checksum'])
    group_members_lookup = fetch_group_members_lookup(session, filter_checksums)

    # 1. Fetch Names from DatapackageCache
    if cache_keys_to_fetch:
        logging.debug(f"[POLLER_DEBUG][RoomDBID:{room_db_id}] Fetching {len(cache_keys_to_fetch)} names...")
        try:
            ids_to_fetch = {k[2] for k in cache_keys_to_fetch}
            checksums_to_fetch = {k[0] for k in cache_keys_to_fetch}
            
            ids_list = list(ids_to_fetch)
            chunk_size = 1000
            
            for i in range(0, len(ids_list), chunk_size):
                id_chunk = ids_list[i:i + chunk_size]
                
                results = session.query(
                    DatapackageCache.checksum,
                    DatapackageCache.entity_type, DatapackageCache.entity_id,
                    DatapackageCache.entity_name
                ).filter(
                    DatapackageCache.checksum.in_(checksums_to_fetch),
                    DatapackageCache.entity_id.in_(id_chunk)
                ).all()

                for chk, etype, eid, name in results:
                    key = (chk, etype, eid)
                    if key in cache_keys_to_fetch:
                        name_lookup_map[key] = name

        except Exception as e:
            logging.error(f"[POLLER_DB_ERROR][RoomDBID:{room_db_id}] Failed to bulk-fetch names: {e}", exc_info=True)
            return {}

    # 2. Notify Items
    for item_data in new_items_for_notify:
        item_name = name_lookup_map.get(
            (item_data['game_checksum'], 'item', item_data['item_id']),
            f"ID {item_data['item_id']}"
        )
        loc_name = name_lookup_map.get(
            (item_data['sender_checksum'], 'location', item_data['location_id']),
            f"ID {item_data['location_id']}"
        )
        
        item_id = item_data['item_id']
        loc_id = item_data['location_id']
        rid = item_data['receiving_slot_id']
        send_id = item_data['sending_slot_id']
        is_a_found_hint = (loc_id, item_id) in just_found_hint_item_loc_pairs

        for user_id, tracked_slots in tracked_slots_by_user.items():
            if rid in tracked_slots:
                # 1. Load User/Slot Preferences
                user_prefs = users_by_id.get(user_id)
                slot_prefs = prefs_by_user_slot.get(user_id, {}).get(rid)
                
                if not user_prefs or not slot_prefs: continue

                if is_snoozed(user_prefs, slot_prefs, now_utc, user_id, rid, "item"):
                    continue

                # Helper to resolve overrides
                def get_pref(attr, default_attr):
                    val = getattr(user_prefs, default_attr)
                    if slot_prefs and getattr(slot_prefs, attr) is not None:
                        val = getattr(slot_prefs, attr)
                    return val

                remove_emojis = get_pref('remove_emojis', 'remove_emojis_default')

                # Check Backfill Suppression (always respected, even for milestones)
                if (user_id, rid) in backfill_check_set:
                    logging.debug(f"[NOTIFY_SKIP][RoomDBID:{room_db_id}] User {user_id} tracking Slot {rid} is backfilling. Suppressing item {item_data['item_id']}.")
                    continue

                # --- PREFERENCE-BASED SUPPRESSION ---
                if True:
                    suppress_own = get_pref('suppress_own_events', 'suppress_own_events_default')
                    suppress_self = get_pref('suppress_self_found', 'suppress_self_found_default')
                    should_suppress_connected = get_pref('suppress_connected', 'suppress_connected_default')

                    if should_suppress_connected and (rid in connected_slots_set):
                        logging.debug(f"[NOTIFY_SUPPRESSED] User {user_id}: Slot {rid} is connected.")
                        continue

                    # Suppression Logic
                    is_from_self = (rid == send_id)

                    if is_from_self:
                        if suppress_self:
                            logging.debug(f"[NOTIFY_SUPPRESSED] User {user_id}: Self-found item (Slot {rid}).")
                            continue
                    elif send_id in tracked_slots:
                        if suppress_own:
                            logging.debug(f"[NOTIFY_SUPPRESSED] User {user_id}: Cross-slot item (From {send_id} to {rid}).")
                            continue

                    # Check Finished Suppression.
                    #
                    # This is the whole scope of notify_finished: the ongoing item and
                    # hint stream for a slot that has already finished. The "Player(s)
                    # Finished!" announcement itself always fires regardless -- see
                    # _check_player_completion.
                    wants_finished_notifs = slot_prefs.notify_finished if slot_prefs.notify_finished is not None else user_prefs.notify_finished_default
                    if not wants_finished_notifs and _slot_is_finished_for_user(rid, goaled_ids, all_checks_ids, user_prefs, slot_prefs, checks_known):
                        logging.info(f"[NOTIFY_SUPPRESSED] User {user_id} suppressed item for Slot {rid} (Slot Finished).")
                        continue

                room_alias = aliases_by_user.get(user_id, "Unknown Room")
                receiver_alias = short_name_map.get(rid, f"Slot {rid}")
                receiver_original = full_name_map.get(rid, f"Slot {rid}")

                # --- WHITELIST / IGNORE CHECK ---
                should_ignore, is_whitelisted, matched_ignore_rule, _ = evaluate_item_filter_status(
                    item_name=item_name,
                    game_name=item_data['receiver_game'],
                    game_checksum=item_data['game_checksum'],
                    ignore_items=user_prefs.ignore_items,
                    whitelist_items=user_prefs.whitelist_items,
                    group_members_lookup=group_members_lookup
                )

                if is_whitelisted:
                    logging.info(f"[NOTIFY_WHITELISTED] User {user_id} whitelisted item '{item_name}' for game '{item_data['receiver_game']}'.")

                if should_ignore:
                    logging.info(f"[NOTIFY_SUPPRESSED] User {user_id} ignored item '{item_name}' (matched rule '{matched_ignore_rule.item_name}' is_group={getattr(matched_ignore_rule, 'is_group', False)}) for game '{item_data['receiver_game']}'.")
                    continue

                # --- CONDENSED MESSAGING CHECK ---
                use_condensed = user_prefs.use_condensed_messages_default
                if slot_prefs.use_condensed_messages is not None:
                    use_condensed = slot_prefs.use_condensed_messages

                current_name_map = short_name_map if use_condensed else full_name_map
                sender_name = current_name_map.get(send_id, f'P{send_id}')
                receiver_name = current_name_map.get(rid, f'P{rid}')

                # Build Body
                if use_condensed:
                    body = f"Sent to {receiver_name} by {sender_name}"
                else:
                    body = f"{sender_name} sent {item_name} to {receiver_name} ({loc_name})"

                is_progression = bool(item_data['flags'] & 1)
                is_useful = bool(item_data['flags'] & 2)
                is_trap = bool(item_data['flags'] & 4)
                
                should_notify = False
                title_prefix = ""
                item_type = ""
                
                # Icons
                icon_prog = "" if remove_emojis else "🏆 "
                icon_useful = "" if remove_emojis else "✅ "
                icon_trap = "" if remove_emojis else "💣 "
                icon_filler = "" if remove_emojis else "📃 "
                icon_bulb = "" if remove_emojis else "💡 "
                
                if is_progression:
                    title_prefix = f"{icon_prog}{item_name}"
                    item_type = "item_progression"
                    notify_override = slot_prefs.notify_progression
                    should_notify = is_whitelisted or (notify_override if notify_override is not None else user_prefs.notify_progression_default)
                elif is_useful:
                    title_prefix = f"{icon_useful}{item_name}"
                    item_type = "item_useful"
                    notify_override = slot_prefs.notify_useful
                    should_notify = is_whitelisted or (notify_override if notify_override is not None else user_prefs.notify_useful_default)
                elif is_trap:
                    title_prefix = f"{icon_trap}{item_name}"
                    item_type = "item_trap"
                    notify_override = slot_prefs.notify_trap
                    should_notify = is_whitelisted or (notify_override if notify_override is not None else user_prefs.notify_trap_default)
                else:
                    title_prefix = f"{icon_filler}{item_name}"
                    item_type = "item_filler"
                    notify_override = slot_prefs.notify_filler
                    should_notify = is_whitelisted or (notify_override if notify_override is not None else user_prefs.notify_filler_default)
                
                if is_a_found_hint:
                    title_prefix = icon_bulb + title_prefix
                
                title = f"{title_prefix} - [{room_alias}]"
                
                if should_notify:
                    notifications_by_user.setdefault(user_id, []).append({
                        'title': title, 
                        'body': body, 
                        'type': item_type, 
                        'details': item_data['item_key_batch'],
                        'item_context': {
                            'item_name': item_name,
                            'alias': receiver_alias,
                            'original': receiver_original
                        }
                    })

    # 3. Notify Hints
    for hint_data in new_hints_for_notify:
        item_name = name_lookup_map.get(
            (hint_data['io_checksum'], 'item', hint_data['item_id']),
            f"ID {hint_data['item_id']}"
        )
        loc_name = name_lookup_map.get(
            (hint_data['lo_checksum'], 'location', hint_data['loc_id']),
            f"ID {hint_data['loc_id']}"
        )
        io_id, lo_id = hint_data['io_id'], hint_data['lo_id']

        for user_id, tracked_slots in tracked_slots_by_user.items():
            is_for_us = io_id in tracked_slots
            is_at_our_location = lo_id in tracked_slots

            if is_for_us or is_at_our_location:
                
                if io_id == lo_id:
                    logging.debug(f"[POLLER_DEBUG] Skipped Hint {hint_data['item_id']} for User {user_id}: Self-hint.")
                    continue

                user_prefs = users_by_id.get(user_id)
                if not user_prefs: continue
                
                relevant_slot = io_id if is_for_us else lo_id
                relevant_slot_prefs = prefs_by_user_slot.get(user_id, {}).get(relevant_slot)

                if is_snoozed(user_prefs, relevant_slot_prefs, now_utc, user_id, relevant_slot, "hint"):
                    continue

                # Check Finished. As with items above, this governs the post-finish
                # stream only, never the finish announcement itself.
                wants_finished_notifs = user_prefs.notify_finished_default
                if relevant_slot_prefs and relevant_slot_prefs.notify_finished is not None:
                    wants_finished_notifs = relevant_slot_prefs.notify_finished

                if not wants_finished_notifs and _slot_is_finished_for_user(relevant_slot, goaled_ids, all_checks_ids, user_prefs, relevant_slot_prefs, checks_known):
                    logging.info(f"[NOTIFY_SUPPRESSED] User {user_id} suppressed hint for Slot {relevant_slot} (Slot Finished).")
                    continue

                # --- IGNORE CHECK ---
                # A hint is about the item owner's item, so evaluate against the item
                # owner's game/checksum (mirrors process_hints_for_user in history_routes).
                # This keeps hint notifications consistent with the hint history view,
                # which already hides ignored items.
                hint_ignored, _, matched_hint_rule, _ = evaluate_item_filter_status(
                    item_name=item_name,
                    game_name=hint_data.get('io_game'),
                    game_checksum=hint_data.get('io_checksum'),
                    ignore_items=user_prefs.ignore_items,
                    whitelist_items=user_prefs.whitelist_items,
                    group_members_lookup=group_members_lookup
                )
                if hint_ignored:
                    logging.info(f"[NOTIFY_SUPPRESSED] User {user_id} ignored hint for item '{item_name}' (matched rule '{matched_hint_rule.item_name}' is_group={getattr(matched_hint_rule, 'is_group', False)}) for game '{hint_data.get('io_game')}'.")
                    continue

                # Check Notification Rules
                should_send_notification = False

                # Rule 1: Hints for MY Items
                if is_for_us:
                    wants_remote = getattr(user_prefs, 'notify_hints_remote_items_default', True)
                    if relevant_slot_prefs and relevant_slot_prefs.notify_hints_remote_items is not None:
                        wants_remote = relevant_slot_prefs.notify_hints_remote_items
                    if wants_remote:
                        should_send_notification = True

                # Rule 2: Hints for Items in MY World
                if is_at_our_location and not should_send_notification:
                    wants_local = user_prefs.notify_hints_default
                    if relevant_slot_prefs and relevant_slot_prefs.notify_hints is not None:
                          wants_local = relevant_slot_prefs.notify_hints
                    if wants_local:
                        should_send_notification = True
                
                if not should_send_notification:
                    continue

                # Check Backfill
                relevant_slot_for_backfill = io_id if (is_for_us and should_send_notification) else lo_id
                if (user_id, relevant_slot_for_backfill) in backfill_check_set:
                    continue

                # Check Emoji Pref
                remove_emojis = user_prefs.remove_emojis_default
                if relevant_slot_prefs and relevant_slot_prefs.remove_emojis is not None:
                    remove_emojis = relevant_slot_prefs.remove_emojis

                # Condensed Check
                use_condensed = user_prefs.use_condensed_messages_default
                if relevant_slot_prefs and relevant_slot_prefs.use_condensed_messages is not None:
                    use_condensed = relevant_slot_prefs.use_condensed_messages

                current_name_map = short_name_map if use_condensed else full_name_map
                
                # --- BUILD NOTIFICATION ---
                room_alias = aliases_by_user.get(user_id, "Unknown Room")
                
                icon_bulb = "" if remove_emojis else "💡 "
                hint_sub_icon = ""
                if not remove_emojis:
                    flags = hint_data.get('flags', 0)
                    if flags & 1:
                        hint_sub_icon = "🏆"
                    elif flags & 2:
                        hint_sub_icon = "✅"
                    elif flags & 4:
                        hint_sub_icon = "💣"
                    else:
                        hint_sub_icon = "📃"
                
                if hint_sub_icon:
                      title = f"{icon_bulb}{hint_sub_icon} New Hint! - {item_name} - [{room_alias}]"
                else:
                      title = f"{icon_bulb}New Hint! - {item_name} - [{room_alias}]"
                
                item_owner_name = current_name_map.get(io_id, f'P{io_id}')
                location_owner_name = current_name_map.get(lo_id, f'P{lo_id}')
                
                body = f"{item_owner_name}'s {item_name} is at {loc_name} in {location_owner_name}'s World"
                
                notifications_by_user.setdefault(user_id, []).append({
                    'title': title, 'body': body, 'type': 'hint', 'details': hint_data['hint_key_batch']
                })
    
    # 4. Evaluate Threshold Groups
    group_notifs = _evaluate_threshold_groups(
        session, room_db_id, room_uuid, game_checksums,
        groups_by_slot, new_items_for_notify,
        users_by_id, prefs_by_user_slot, tracked_slots_by_user,
        aliases_by_user, full_name_map, short_name_map,
        backfill_check_set, now_utc
    )
    for uid, notif_list in group_notifs.items():
        notifications_by_user.setdefault(uid, []).extend(notif_list)

    return notifications_by_user


def _milestone_notification(group, room_alias, player_name, room_db_id, user_id, remove_emojis):
    """
    The push for one milestone group a slot has reached.

    Carries `item_context` like an item push does, so a combined notification
    lists it as "Boss Keys [PlayerName]". Without it the bundler kept only the
    title, and a bundle of several milestones never said which slot hit which
    (#337).
    """
    icon_milestone = "" if remove_emojis else "🚩 "

    # Build title
    if group.name:
        label = f"{icon_milestone}{group.name}"
    else:
        # Dynamic fallback: "Milestone Reached! Item1 + N others"
        first_item = group.items[0].item_name if group.items else "Unknown"
        if len(group.items) > 1:
            label = f"{icon_milestone}Milestone Reached! {first_item} + {len(group.items) - 1} others"
        else:
            label = f"{icon_milestone}Milestone Reached! {first_item}"

    # Build body: list all items with quantities
    item_parts = []
    for item_req in group.items:
        suffix = " (Group)" if item_req.is_group else ""
        item_parts.append(f"{item_req.quantity}× {item_req.item_name}{suffix}")

    return {
        'title': f"{label} - [{room_alias}]",
        'body': f"{player_name}: {', '.join(item_parts)}",
        'type': 'item_milestone',
        'details': (room_db_id, user_id, group.id),
        'item_context': {
            'item_name': label,
            'alias': None,
            'original': player_name,
        },
    }


def _evaluate_threshold_groups(session, room_db_id, room_uuid, game_checksums, groups_by_slot, new_items_for_notify, users_by_id, prefs_by_user_slot, tracked_slots_by_user, aliases_by_user, full_name_map, short_name_map, backfill_check_set, now_utc):
    """
    Evaluates threshold groups for slots that received items in this batch.
    For each untriggered group, checks if ALL item conditions are met (AND logic).
    Supports both individual items and item_group expansion.
    Returns notifications_by_user dict.
    """
    notifications_by_user = {}
    
    if not groups_by_slot or not new_items_for_notify:
        return notifications_by_user
    
    # 1. Identify which (user_tracked_slot_id) received items and have groups to evaluate
    evaluation_targets = {}  # user_tracked_slot_id -> {slot_id, game_checksum, user_id}
    for item_data in new_items_for_notify:
        rid = item_data['receiving_slot_id']
        game_checksum = item_data.get('game_checksum')
        
        for user_id, tracked_slots in tracked_slots_by_user.items():
            if rid in tracked_slots:
                sp = prefs_by_user_slot.get(user_id, {}).get(rid)
                if sp and sp.id in groups_by_slot:
                    if sp.id not in evaluation_targets:
                        evaluation_targets[sp.id] = {
                            'slot_id': rid,
                            'game_checksum': game_checksum,
                            'user_id': user_id
                        }
    
    if not evaluation_targets:
        return notifications_by_user
    
    # 2. Batch-fetch name-to-ID maps and group expansions for involved checksums
    all_checksums = set(info['game_checksum'] for info in evaluation_targets.values() if info['game_checksum'])
    
    name_to_id_by_checksum = {}
    group_expansion_by_checksum = {}
    
    if all_checksums:
        try:
            # Name -> ID mapping (items only)
            name_results = session.query(
                DatapackageCache.checksum, DatapackageCache.entity_name, DatapackageCache.entity_id
            ).filter(
                DatapackageCache.checksum.in_(all_checksums),
                DatapackageCache.entity_type == 'item'
            ).all()
            for chk, name, eid in name_results:
                name_to_id_by_checksum.setdefault(chk, {})[name.lower().strip()] = eid
            
            # Group expansion: group_name -> set(member_item_names)
            member_results = session.query(
                DatapackageCache.checksum, DatapackageCache.entity_name
            ).filter(
                DatapackageCache.checksum.in_(all_checksums),
                DatapackageCache.entity_type == 'item_name_groups_json'
            ).all()
            for chk, name_groups_str in member_results:
                try:
                    parsed_data = json.loads(name_groups_str)
                    if isinstance(parsed_data, dict):
                        for g_name, items in parsed_data.items():
                            if isinstance(items, list):
                                group_expansion_by_checksum.setdefault(chk, {}).setdefault(
                                    g_name.lower().strip(), set()
                                ).update(item.lower().strip() for item in items)
                except Exception:
                    pass
        except Exception as e:
            logging.error(f"[THRESHOLD_GROUP_ERROR] Failed to fetch name/group mappings: {e}", exc_info=True)
            return notifications_by_user
    
    # 3. Batch-fetch item counts for all relevant slots
    counts_by_slot = {info['slot_id']: {} for info in evaluation_targets.values()}
    slot_ids = list(counts_by_slot.keys())
    if slot_ids:
        try:
            counts = session.query(SlotItemCount).filter(
                SlotItemCount.room_id == room_uuid,
                SlotItemCount.slot_id.in_(slot_ids)
            ).all()
            for c in counts:
                counts_by_slot[c.slot_id][c.item_id] = c.count
        except Exception as e:
            logging.error(f"[THRESHOLD_GROUP_ERROR] Failed to batch fetch counts: {e}")
    
    # 4. Evaluate each group
    for db_slot_id, info in evaluation_targets.items():
        slot_id = info['slot_id']
        user_id = info['user_id']
        game_checksum = info['game_checksum']
        
        if not game_checksum:
            continue
        
        # Check backfill
        if (user_id, slot_id) in backfill_check_set:
            continue
        
        # Check snooze
        user_prefs = users_by_id.get(user_id)
        slot_prefs = prefs_by_user_slot.get(user_id, {}).get(slot_id)
        if not user_prefs or not slot_prefs:
            continue
        if is_snoozed(user_prefs, slot_prefs, now_utc, user_id, slot_id, "milestone"):
            continue
        
        name_to_id = name_to_id_by_checksum.get(game_checksum, {})
        group_expansions = group_expansion_by_checksum.get(game_checksum, {})
        item_counts_for_slot = counts_by_slot.get(slot_id, {})
        
        groups = groups_by_slot.get(db_slot_id, [])
        
        for group in groups:
            if group.is_triggered:
                continue
            
            all_met = True
            for item_req in group.items:
                if item_req.is_group:
                    # Expand group and sum counts of all member items
                    members = group_expansions.get(item_req.item_name.lower().strip(), set())
                    total = 0
                    for member_name in members:
                        member_id = name_to_id.get(member_name)
                        if member_id is not None:
                            total += item_counts_for_slot.get(member_id, 0)
                    if total < item_req.quantity:
                        all_met = False
                        break
                else:
                    item_id = name_to_id.get(item_req.item_name.lower().strip())
                    if item_id is None:
                        all_met = False
                        break
                    if item_counts_for_slot.get(item_id, 0) < item_req.quantity:
                        all_met = False
                        break
            
            if all_met:
                group.is_triggered = True
                logging.info(f"[THRESHOLD_GROUP_HIT] User {user_id}: Slot {slot_id} group '{group.name or 'unnamed'}' (ID={group.id}) triggered!")
                
                # Build notification
                remove_emojis = user_prefs.remove_emojis_default
                if slot_prefs and slot_prefs.remove_emojis is not None:
                    remove_emojis = slot_prefs.remove_emojis
                
                room_alias = aliases_by_user.get(user_id, "Unknown Room")
                player_name = full_name_map.get(slot_id, f"Slot {slot_id}")
                notifications_by_user.setdefault(user_id, []).append(
                    _milestone_notification(group, room_alias, player_name, room_db_id, user_id, remove_emojis)
                )
    
    return notifications_by_user


def db_process_poll_data(db_id, room_uuid, tracker_data, room_data, remote_activity_ts=None, updated_address=None, connected_slots=None):
    """
    Synchronously processes tracker data and updates the database.
    """
    connected_slots_set = set(connected_slots) if connected_slots else set()
    session = Session()
    try:
        room = session.query(TrackedRoom).filter_by(id=db_id).first()
        if not room: 
            logging.warning(f"[POLLER_DB_ERROR][RoomDBID:{db_id}] Room vanished before poll processing.")
            return

        if not tracker_data:
            room.failed_poll_count += 1
            if room.failed_poll_count >= 60: room.is_suspended = True
            session.commit()
            return

        room.failed_poll_count = 0
        room.last_successful_poll = datetime.utcnow()

        if remote_activity_ts:
            room.last_remote_activity = remote_activity_ts

        if updated_address:
            # Only log if it's actually different to avoid noise
            if room.cached_full_address != updated_address:
                logging.info(f"[POLLER_PORT] Updating address for Room {db_id}: {room.cached_full_address} -> {updated_address}")
                room.cached_full_address = updated_address
        
        cached_players_json_str = room_data['cached_players_json_str']
        game_checksums_json_str = room_data['game_checksums_json_str']
        is_complete_status = room_data['is_complete_status']
        
        # 1. Load existing player cache
        players = json.loads(cached_players_json_str if cached_players_json_str else '[]')
        game_checksums = json.loads(game_checksums_json_str if game_checksums_json_str else '{}')

        aliases_raw = tracker_data.get('aliases', [])
        alias_map = {}
        
        if isinstance(aliases_raw, list):
            for entry in aliases_raw:
                if entry.get('alias') and 'player' in entry:
                    alias_map[entry['player']] = entry['alias']

        # --- SELF-HEALING CHECK ---
        local_slot_ids = {p['slot_id'] for p in players}
        remote_alias_ids = set(alias_map.keys())
        unknown_ids = remote_alias_ids - local_slot_ids
        
        if len(unknown_ids) > 0:
            logging.warning(f"[POLLER_HEALING][RoomDBID:{db_id}] Detected {len(unknown_ids)} unknown slots in Alias Map (e.g. {list(unknown_ids)[:3]}). Local cache is stale. Forcing Re-Setup.")
            room.is_setup = False
            session.commit()
            return # Stop processing this poll cycle

        players_updated_local = False 
        
        # Update local player objects if aliases have changed
        for player in players:
            slot_id = player.get('slot_id')
            current_stored_alias = player.get('alias') 
            new_remote_alias = alias_map.get(slot_id)

            if new_remote_alias != current_stored_alias:
                player['alias'] = new_remote_alias
                players_updated_local = True
                logging.info(f"[POLLER] Detected alias change for Slot {slot_id}: {current_stored_alias} -> {new_remote_alias}")

        # --- IMMEDIATE COMMIT FOR ALIASES ---
        if players_updated_local:
            try:
                room.cached_players_json = json.dumps(players)
                session.commit()
                logging.info(f"[POLLER] Persisted alias updates for Room {db_id}.")
            except Exception as e:
                logging.error(f"[POLLER_ERROR] Failed to persist aliases: {e}")
                session.rollback()
                return

        full_name_map = {}   # Format: Alias (Original)
        short_name_map = {}  # Format: Alias (or Original if no alias)

        for p in players:
            original_name = p.get('name', f"Player {p['slot_id']}")
            alias = p.get('alias')
            
            if alias:
                full_name_map[p['slot_id']] = f"{alias} ({original_name})"
                short_name_map[p['slot_id']] = alias
            else:
                full_name_map[p['slot_id']] = original_name
                short_name_map[p['slot_id']] = original_name

        game_map = {p['slot_id']: p['game'] for p in players}

        # Purge legacy un-indexed items for this room so items 0..N backfill cleanly with exact sequence indices
        try:
            legacy_count = session.query(NotifiedItem).filter(NotifiedItem.room_id == room_uuid, NotifiedItem.item_index == None).delete(synchronize_session=False)
            if legacy_count > 0:
                session.query(SlotItemCount).filter(SlotItemCount.room_id == room_uuid).delete(synchronize_session=False)
                session.commit()
                logging.info(f"[POLLER_MIGRATION][RoomDBID:{db_id}] Purged {legacy_count} legacy un-indexed items and reset item counts to allow full sequence backfill.")
        except Exception as e:
            session.rollback()

        has_item_history = session.query(NotifiedItem.id).filter_by(room_id=room_uuid).limit(1).scalar() is not None
        has_hint_history = session.query(NotifiedHint.id).filter_by(room_id=room_uuid).limit(1).scalar() is not None

        existing_items_in_db = set(session.query(NotifiedItem.receiving_slot_id, NotifiedItem.item_index, NotifiedItem.item_id, NotifiedItem.location_id).filter_by(room_id=room_uuid).all())

        # The dedup floor that outlives a retention purge. Seeded from surviving
        # rows for any room that predates the column, which is safe only because
        # the backfill in a3e71c94b8d2 ran before retention could delete
        # anything; a room purged first would seed a floor that is too low.
        index_floor_by_slot = parse_index_watermarks(room.item_index_watermark_json)
        if not index_floor_by_slot and existing_items_in_db:
            for entry in existing_items_in_db:
                r_id, idx = entry[0], entry[1]
                if idx is None:
                    continue
                if index_floor_by_slot.get(r_id) is None or idx > index_floor_by_slot[r_id]:
                    index_floor_by_slot[r_id] = idx
        existing_hints_map = {
            (h.item_owner_id, h.location_owner_id, h.item_id, h.location_id): h
            for h in session.query(NotifiedHint).filter_by(room_id=room_uuid)
        }

        # 1. Primary Query (Should filter archived, but we will double check)
        all_tracked_slots_in_room = session.query(UserTrackedSlot)\
            .join(UserTrackedSlot.subscription)\
            .filter(
                UserTrackedSlot.room_id == db_id,
                UserRoomSubscription.is_archived == False
            ).all()

        if not all_tracked_slots_in_room:
             session.commit()
             return

        slots_to_clear_backfill = [slot for slot in all_tracked_slots_in_room if slot.needs_backfill]
        backfill_check_set = {(slot.user_id, slot.slot_id) for slot in slots_to_clear_backfill}


        tracked_slots_by_user = {}
        prefs_by_user_slot = {}
        all_user_ids_in_room = set()
        for slot in all_tracked_slots_in_room:
            tracked_slots_by_user.setdefault(slot.user_id, set()).add(slot.slot_id)
            prefs_by_user_slot.setdefault(slot.user_id, {})[slot.slot_id] = slot
            all_user_ids_in_room.add(slot.user_id)

        users_by_id = {
            u.id: u for u in session.query(User)
            .options(selectinload(User.ignore_items), selectinload(User.whitelist_items))
            .filter(User.id.in_(all_user_ids_in_room))
        }
        
        # --- SAFETY CHECK: Explicitly verify Archive Status ---
        aliases_by_user = {}
        archived_users_found = set()
        
        # We fetch is_archived explicitly here to verify the User IDs we collected
        sub_check_query = session.query(
            UserRoomSubscription.user_id, 
            UserRoomSubscription.alias, 
            UserRoomSubscription.is_archived
        ).filter(
            UserRoomSubscription.user_id.in_(all_user_ids_in_room), 
            UserRoomSubscription.room_id == db_id
        ).all()
        
        for uid, alias, is_arch in sub_check_query:
            if is_arch:
                archived_users_found.add(uid)
            else:
                aliases_by_user[uid] = alias

        # If any users are actually archived (despite the initial query), remove them now.
        if archived_users_found:
            logging.info(f"[POLLER_GUARD] Pruning {len(archived_users_found)} archived users who slipped through initial query.")
            for uid in archived_users_found:
                tracked_slots_by_user.pop(uid, None)
                prefs_by_user_slot.pop(uid, None)
                users_by_id.pop(uid, None)
                backfill_check_set = {k for k in backfill_check_set if k[0] != uid}

        # --- LOGIC STEP 1: Check Player Completions ---
        prior_checks_known = bool(parse_cached_checks(room.cached_checks_json))

        finish_notifs, goaled_ids, all_checks_ids, checks_counts, checks_known, players_updated_finished = _check_player_completion(
            tracker_data, players, db_id, users_by_id, prefs_by_user_slot,
            tracked_slots_by_user, backfill_check_set, full_name_map, short_name_map, aliases_by_user,
            prior_checks_known
        )

        if players_updated_finished:
             room.cached_players_json = json.dumps(players)

        # Written on change only. cached_players_json is TOASTed for anything past
        # ~15 slots, which is exactly why the per-poll counter lives in its own
        # narrow column instead of being folded in there.
        if checks_counts:
            new_checks_json = serialize_cached_checks(checks_counts)
            if new_checks_json != (room.cached_checks_json or '{}'):
                room.cached_checks_json = new_checks_json

        total_players = len(players)
        # A slot with no total_locations can never register as drained, so treat the
        # room's totals as unusable and fall back to goal-only rather than pinning it
        # open forever. See _room_is_complete.
        totals_known = all((p.get('total_locations', 0) or 0) > 0 for p in players)
        if _room_is_complete(total_players, goaled_ids, all_checks_ids, checks_known, totals_known):
            if not is_complete_status:
                room.is_complete = True
                logging.info(f"[POLLER_ACTION][RoomDBID:{db_id}] Room marked as complete.")

        # --- LOGIC STEP 2: Process Items ---
        items_to_add, new_items_notif, item_cache_keys, items_added_count = _process_received_items(
            tracker_data, room_uuid, db_id, existing_items_in_db, tracked_slots_by_user, 
            game_map, game_checksums, has_item_history, index_floor_by_slot
        )

        # --- LOGIC STEP 3: Process Hints ---
        # The room's hints as they stand before this poll changes any (it updates found hints in
        # place): where a push's hint payload starts when it has no cursor yet (#416).
        hint_snapshot = [(h.item_owner_id, h.location_owner_id, h.updated_at) for h in existing_hints_map.values()]
        hints_to_add, new_hints_notif, hint_cache_keys, just_found_hints = _process_hints(
            tracker_data, room_uuid, db_id, existing_hints_map, game_map, game_checksums, has_hint_history
        )

        # --- LOGIC STEP 4: Materialized Item Counts ---
        # Calculate updated totals for the items we are about to add
        count_updates = {} # (room_id, slot_id, item_id) -> new_total
        existing_count_objs = {}
        
        if items_to_add:
            item_keys = list(set((item.room_id, item.receiving_slot_id, item.item_id) for item in items_to_add))
            
            # Fetch existing counts in one query
            for chunk in chunked_iterable(item_keys, 1000):
                objs = session.query(SlotItemCount).filter(
                    tuple_(SlotItemCount.room_id, SlotItemCount.slot_id, SlotItemCount.item_id).in_(chunk)
                ).all()
                for obj in objs:
                    existing_count_objs[(obj.room_id, obj.slot_id, obj.item_id)] = obj
            
            # Increment counts based on the current batch
            # We track the count for each specific item instance to handle thresholds correctly
            notif_counts = {}
            for item in items_to_add:
                key = (item.room_id, item.receiving_slot_id, item.item_id)
                if key not in count_updates:
                    if key in existing_count_objs:
                        count_updates[key] = existing_count_objs[key].count
                    else:
                        count_updates[key] = 0
                count_updates[key] += 1
                # Map the specific count to this item instance (by item_index)
                notif_counts[(item.room_id, item.receiving_slot_id, item.item_index)] = count_updates[key]
            
            # Attach the specific count to the notification data for threshold checks
            for notif in new_items_notif:
                notif['current_total_count'] = notif_counts.get(notif['item_key_batch'])
            
            # Update objects in session or create new ones
            for key, new_count in count_updates.items():
                if key in existing_count_objs:
                    existing_count_objs[key].count = new_count
                else:
                    new_count_obj = SlotItemCount(
                        room_id=key[0],
                        slot_id=key[1],
                        item_id=key[2],
                        count=new_count
                    )
                    session.add(new_count_obj)

        # Auto-apply milestone templates to slots the user has newly started playing. This has
        # to happen during a poll rather than when the slot is tracked: for a brand new room the
        # game a slot is playing is not known until one has run.
        #
        # Position matters twice over. It is after this poll's SlotItemCount writes, so a group
        # for a milestone the slot has already passed is recognised as such and marked triggered
        # silently instead of firing a push for something long finished. And it is before
        # _resolve_names_and_notify, which re-queries the groups, so anything genuinely still
        # outstanding is evaluated this poll like any other group.
        milestone_template_service.apply_pending_for_room(
            session, room, players, game_checksums, all_tracked_slots_in_room
        )

        # --- LOGIC STEP 5: Resolve Names & Build Notifications ---
        all_cache_keys = item_cache_keys | hint_cache_keys
        data_notifs = _resolve_names_and_notify(
            session, db_id, room_uuid, game_checksums,
            all_cache_keys, new_items_notif, new_hints_notif,
            users_by_id, prefs_by_user_slot, tracked_slots_by_user, aliases_by_user,
            full_name_map, short_name_map,
            backfill_check_set, just_found_hints, goaled_ids, all_checks_ids, checks_known, connected_slots_set,
            count_updates
        )

        # Combine notifications (Finished + Items + Hints)
        notifications_to_send = {}
        
        def merge_notifs(source, dest):
            for uid, notif_list in source.items():
                dest.setdefault(uid, []).extend(notif_list)

        merge_notifs(finish_notifs, notifications_to_send)
        merge_notifs(data_notifs, notifications_to_send)

        # Users whose push can carry its items and hint changes, so their phones need not sync
        # (#416). See push_history for what the payload proves and where it starts.
        #
        # Its queries run in savepoints. On Postgres a failed statement aborts the whole
        # transaction, so without one an error here would lose the poll's items and its pushes,
        # not just the payload. The flush first keeps a failure of the poll's own writes out of
        # the guard, where it fails the poll as it always has.
        # Devices first: a payload is only worth building for a user with an Android device.
        tokens_by_user = {}
        data_only_by_user = {}
        if notifications_to_send:
            for device in session.query(Device).filter(Device.user_id.in_(notifications_to_send.keys())):
                platform = (device.platform or 'android').lower().strip()
                if platform not in ['android', 'ios']:
                    platform = 'android'
                tokens_by_user.setdefault(device.user_id, {}).setdefault(platform, []).append(device.fcm_token)
                if device.data_only_push and platform == 'android':
                    data_only_by_user.setdefault(device.user_id, set()).add(device.fcm_token)
        eligible_users = history_push_users(notifications_to_send)
        history_users = {u for u in eligible_users if tokens_by_user.get(u, {}).get('android')}
        # Why a push went without its payload, for the coverage log line below: one reason for
        # the whole poll, or one per user.
        payload_withheld = None
        withheld_by_user = {}
        prior_max_by_slot = {}
        subs_by_user = {}
        if notifications_to_send:
            subs_by_user = {
                sub.user_id: sub for sub in session.query(UserRoomSubscription).filter(
                    UserRoomSubscription.room_id == db_id,
                    UserRoomSubscription.user_id.in_(notifications_to_send.keys())
                )
            }
        # A slot with no cursor starts from the poll before this one, so read where it stood
        # before the insert. Every tracked slot is in the proof, not only those with new items:
        # one left out could hide items that arrived with no push of their own.
        uncursored = {
            slot.slot_id for u in history_users for slot in prefs_by_user_slot.get(u, {}).values()
            if slot.push_item_cursor is None
        }
        if uncursored:
            session.flush()
            try:
                with session.begin_nested():
                    prior_max_by_slot = dict(session.query(
                        NotifiedItem.receiving_slot_id, func.max(NotifiedItem.id)
                    ).filter(
                        NotifiedItem.room_id == room_uuid,
                        NotifiedItem.receiving_slot_id.in_(uncursored)
                    ).group_by(NotifiedItem.receiving_slot_id).all())
            except Exception:
                logging.error(f"[POLLER_ERROR][RoomDBID:{db_id}] Could not read the cursors for the push's item payload.", exc_info=True)
                history_users = set()
                payload_withheld = 'cursor_error'

        if items_to_add:
            session.bulk_save_objects(items_to_add)
            if not has_item_history:
                logging.debug(f"[POLLER][RoomDBID:{db_id}] Silently backfilled {len(items_to_add)} historical items.")
            elif not new_items_notif:
                logging.debug(f"[POLLER][RoomDBID:{db_id}] Silently added {len(items_to_add)} new items (Suppressed/Untracked).")

            # Advance the dedup floor in the same transaction as the rows it
            # describes. Committed together or not at all: a watermark ahead of
            # the rows would silently swallow items, and one behind them is the
            # duplicate-notification bug this exists to close.
            advanced = dict(index_floor_by_slot)
            for item in items_to_add:
                if item.item_index is None:
                    continue
                current = advanced.get(item.receiving_slot_id)
                if current is None or item.item_index > current:
                    advanced[item.receiving_slot_id] = item.item_index
            new_watermark_json = serialize_index_watermarks(advanced)
            if new_watermark_json != (room.item_index_watermark_json or '{}'):
                room.item_index_watermark_json = new_watermark_json

        if hints_to_add:
            session.bulk_save_objects(hints_to_add)
            if not has_hint_history:
                logging.debug(f"[POLLER][RoomDBID:{db_id}] Silently backfilled {len(hints_to_add)} historical hints.")

        if slots_to_clear_backfill:
            logging.debug(f"[POLLER_ACTION][RoomDBID:{db_id}] Clearing 'needs_backfill' for {len(slots_to_clear_backfill)} slots.")
            for slot in slots_to_clear_backfill:
                slot.needs_backfill = False

        history_by_user = {}
        cursors_by_user = {}
        if history_users:
            session.flush()
            try:
                with session.begin_nested():
                    for user_id in history_users:
                        sub = subs_by_user.get(user_id)
                        if sub is None:
                            withheld_by_user[user_id] = 'no_subscription'
                            continue
                        tracked = tracked_slots_by_user.get(user_id, set())
                        item_after = {
                            slot_id: item_start(slot.push_item_cursor, prior_max_by_slot.get(slot_id))
                            for slot_id, slot in prefs_by_user_slot.get(user_id, {}).items()
                        }
                        hint_after = hint_start(sub.push_hint_cursor, newest_relevant_hint(hint_snapshot, tracked))
                        payload, item_cursors, hint_cursor = build_history_payload(
                            session, user_id, room, sub, tracked, item_after, hint_after, players, checks_known
                        )
                        if payload:
                            history_by_user[user_id] = payload
                            cursors_by_user[user_id] = (item_cursors, hint_cursor)
                        else:
                            withheld_by_user[user_id] = 'too_large'
            except Exception:
                # Never at the cost of the push itself: without the field the app syncs.
                logging.error(f"[POLLER_ERROR][RoomDBID:{db_id}] Could not build the push's item payload.", exc_info=True)
                history_by_user = {}
                cursors_by_user = {}
                payload_withheld = 'build_error'

        final_payloads = {}
        if notifications_to_send:
            for user_id, raw_notifs in notifications_to_send.items():
                user_tokens = tokens_by_user.get(user_id)
                if user_tokens and any(user_tokens.values()):
                    user_prefs = users_by_id.get(user_id)
                    
                    # Dedupe first
                    unique_notifications = list({json.dumps(d): d for d in raw_notifs}.values())
                    
                    # Compress
                    processed_notifications = compress_notifications(
                        unique_notifications, 
                        user_prefs, 
                        prefs_by_user_slot.get(user_id, {})
                    )

                    history = history_by_user.get(user_id)
                    # The raw types: combining relabels a bundle of milestones item_progression.
                    if any(n.get('type', '') in ('item_progression', 'item_useful', 'item_trap', 'item_filler', 'hint')
                           for n in raw_notifs):
                        try:
                            history = _log_payload_coverage(
                                db_id, user_id, history, processed_notifications, user_tokens,
                                data_only_by_user.get(user_id, set()),
                                payload_withheld or withheld_by_user.get(user_id)
                                or ('mixed_batch' if user_id not in eligible_users else 'too_large')
                            )
                        except Exception:
                            # A log line, never at the cost of the poll's commit. The sender still
                            # checks the payload fits each message.
                            logging.error(f"[POLLER_ERROR][RoomDBID:{db_id}] Could not log the push's payload coverage.", exc_info=True)

                    # Where this user's next payload starts. Carried: after what it carried.
                    # Not carried: the phone syncs instead, so the next one starts from the poll
                    # before it, as a payload with no cursor does.
                    if user_tokens.get('android'):
                        item_cursors, hint_cursor = cursors_by_user.get(user_id, ({}, None)) if history else ({}, None)
                        _store_push_cursors(session, db_id, user_id, prefs_by_user_slot.get(user_id, {}),
                                            subs_by_user.get(user_id), item_cursors, hint_cursor)

                    final_payloads[user_id] = {
                        'notifications': processed_notifications,
                        'tokens': user_tokens,
                        'data_only_tokens': data_only_by_user.get(user_id, set()),
                        'alias': aliases_by_user.get(user_id),
                        'history': history
                    }

        session.commit()
        return final_payloads

    except OperationalError as oe: 
        logging.error(f"[POLLER_ERROR][RoomDBID:{db_id}] Database locked. Skipping. Error: {oe}")
        session.rollback()
    except Exception as e:
        logging.error(f"[POLLER_ERROR][RoomDBID:{db_id}] Unhandled exception in db_process_poll_data!", exc_info=True)
        session.rollback()
    finally:
        Session.remove()
    return None


async def run_room_poll(room_info, loop):
    """Runs a single lightweight poll cycle for an already set up room."""
    db_id = room_info['db_id']
    hostname = room_info['hostname']

    access = host_breaker.acquire(hostname)
    if access is None:
        return

    outcome_recorded = False
    try:
        room_data = await loop.run_in_executor(None, db_read_room_poll_state, db_id)
        if not room_data:
            return

        tracker_id = room_data['tracker_id']
        room_uuid = room_data['room_uuid']
        last_known_activity = room_data['last_remote_activity']
        cached_address = room_data.get('cached_full_address')
        needs_backfill = room_data.get('needs_backfill', False)
        has_tracked_slots = room_data.get('has_tracked_slots', False)

        # Rooms cached before completion facts existed carry no 'has_all_checks'
        # key. Mirrors the has_total_locations re-setup guard in the supervisor.
        has_completion_facts = '"has_all_checks":' in (room_data.get('cached_players_json_str') or "")

        if not tracker_id:
            return

        # --- GATEKEEPER START ---
        status_url = f"https://{hostname}/api/room_status/{room_uuid}"
        status_data, status_code = await fetch_json_with_status(
            status_url,
            session=get_aiohttp_session(),
            timeout=GATEKEEPER_TIMEOUT_SECONDS,
        )

        current_remote_activity = None
        new_full_address = None

        if status_code == 404:
            await loop.run_in_executor(None, db_suspend_room, db_id, "404 Not Found (Gatekeeper)")
            return

        if _is_host_outage(status_code, status_data):
            host_breaker.record_failure(hostname, from_probe=(access == 'probe'))
            outcome_recorded = True
            return

        if status_code != 200:
            logging.warning(f"[POLLER_GATE] Skipping room {db_id}; status endpoint returned HTTP {status_code}.")
            return

        # We assume we can skip, then check for any reason to force a poll
        should_fetch_tracker = False

        # Reason 1: Tracker ID Mismatch (Re-gen)
        remote_tracker_id = status_data.get('tracker')
        if remote_tracker_id and remote_tracker_id != tracker_id:
            logging.info(f"[POLLER_GATE] Tracker ID mismatch for room {db_id}. Forcing poll.")
            should_fetch_tracker = True

        # Reason 2: Port Mismatch
        remote_port = status_data.get('last_port')
        if remote_port:
            check_address = f"{hostname}:{remote_port}"
            if check_address != cached_address:
                logging.info(f"[POLLER_GATE] Port changed for Room {db_id} ({cached_address} -> {check_address}). Forcing poll.")
                new_full_address = check_address
                should_fetch_tracker = True

        # Reason 3: Timestamp is New (or we can't read it)
        remote_activity_str = status_data.get('last_activity')
        if remote_activity_str:
            try:
                dt_aware = parsedate_to_datetime(remote_activity_str)
                current_remote_activity = dt_aware.astimezone(timezone.utc).replace(tzinfo=None)

                if not last_known_activity or current_remote_activity > last_known_activity:
                    if not should_fetch_tracker:
                        logging.debug(f"[POLLER_GATE] New activity detected for Room {db_id}.")
                    should_fetch_tracker = True
            except Exception as e:
                logging.warning(f"[POLLER_GATE] Date parse error for room {db_id}: {e}")
                should_fetch_tracker = True
        else:
            should_fetch_tracker = True

        if needs_backfill:
            logging.info(f"[POLLER_GATE] needs_backfill detected for Room {db_id}. Forcing poll to backfill new slots.")
            should_fetch_tracker = True

        # Reason 4: no completion facts yet. Without this a room that is already
        # finished never sees new activity, so the gate never opens, so its check
        # counts are never fetched -- and every goaled slot would read as unfinished
        # under a definition that needs them. One poll is enough: 'has_all_checks'
        # is written unconditionally once processing reaches that point, so this
        # clears itself even on hosts that never serve player_checks_done.
        if not has_completion_facts and has_tracked_slots:
            logging.info(f"[POLLER_GATE] Room {db_id} has no completion facts cached. Forcing one poll to populate them.")
            should_fetch_tracker = True

        if not should_fetch_tracker:
            host_breaker.record_success(hostname)
            outcome_recorded = True
            return
        # --- GATEKEEPER END ---

        tracker_url = f"https://{hostname}/api/tracker/{tracker_id}"
        start_wait_time = time.time()

        async with get_ap_poll_semaphore(hostname):
            wait_duration = time.time() - start_wait_time
            if wait_duration > SEMAPHORE_WAIT_WARNING_THRESHOLD:
                logging.warning(f"[HIGH_LOAD] Room {db_id} ({hostname}) waited {wait_duration:.2f}s for semaphore.")

            # is_open() is also true while a probe runs, so the probe must not bail on itself.
            if access != 'probe' and host_breaker.is_open(hostname):
                return

            tracker_data, tracker_status = await fetch_json_with_status(
                tracker_url,
                session=get_aiohttp_session(),
                timeout=TRACKER_FETCH_TIMEOUT_SECONDS,
            )

        if _is_host_outage(tracker_status, tracker_data):
            host_breaker.record_failure(hostname, from_probe=(access == 'probe'))
            outcome_recorded = True
            return

        if tracker_status != 200 or not tracker_data:
            logging.warning(f"[POLLER] Skipping room {db_id}; no tracker data (HTTP {tracker_status}).")
            return

        host_breaker.record_success(hostname)
        outcome_recorded = True

        connected_slots = set()
        player_statuses_raw = tracker_data.get('player_status', {})

        if isinstance(player_statuses_raw, dict):
            for slot_id, status in player_statuses_raw.items():
                if status == 5:
                    connected_slots.add(int(slot_id))
        elif isinstance(player_statuses_raw, list):
            for entry in player_statuses_raw:
                if isinstance(entry, dict) and entry.get('status') == 5:
                    pid = entry.get('player')
                    if pid is not None:
                        connected_slots.add(int(pid))

        try:
            def _throttled_db_process():
                with db_process_semaphore:
                    return db_process_poll_data(
                        db_id,
                        room_uuid,
                        tracker_data,
                        room_data,
                        current_remote_activity,
                        new_full_address,
                        list(connected_slots)
                    )

            notifications_to_send = await loop.run_in_executor(None, _throttled_db_process)

            if notifications_to_send:
                for user_id, data in notifications_to_send.items():
                    logging.info(f"[NOTIFY] Sending {len(data['notifications'])} notification(s) to user {user_id}")
                    tokens_data = data['tokens']
                    if isinstance(tokens_data, dict):
                        for platform, tokens in tokens_data.items():
                            if tokens:
                                await send_push_notifications(data['notifications'], tokens, loop, platform=platform,
                                                              history=data.get('history'),
                                                              data_only_tokens=data.get('data_only_tokens'))
                    else:
                        await send_push_notifications(data['notifications'], tokens_data, loop, platform='android',
                                                      history=data.get('history'),
                                                      data_only_tokens=data.get('data_only_tokens'))

        except Exception as e:
            logging.error(f"[POLLER_ERROR][RoomDBID:{db_id}] Error in run_room_poll!", exc_info=True)
    finally:
        if access == 'probe' and not outcome_recorded:
            host_breaker.release_probe(hostname)

async def run_cheese_poll(room_info, loop):
    """
    Async task to check Cheese Tracker for updates.

    Returns False when the task running it should stop: its tracker id is stale.
    Anything else means keep polling.
    """
    db_id = room_info['db_id']
    ct_id = room_info['cheese_tracker_id']
    last_updated_at_db = room_info.get('cheese_updated_at') # datetime object or None

    # 1. Fetch Public Data (No Auth needed for reads)
    base_url = os.environ.get('CHEESE_BASE_URL', 'https://cheesetrackers.theincrediblewheelofchee.se/api')
    url = f"{base_url}/tracker/{ct_id}"

    # Use semaphore to limit concurrent requests to Cheese API
    async with cheese_semaphore:
        new_data, status, answered_by_cheese = await fetch_cheese_tracker(url)

    # Only an explicit not-found from Cheese itself counts as deletion. A
    # timeout, 5xx, 429 or a 404 from anything in front of Cheese keeps the link.
    if status == 404 and answered_by_cheese:
        misses = room_info.get('cheese_404_streak', 0) + 1
        room_info['cheese_404_streak'] = misses
        if misses < CHEESE_DELETED_CONFIRMATIONS:
            logging.info(
                f"[CHEESE_UNLINK] Tracker {ct_id} not found "
                f"({misses}/{CHEESE_DELETED_CONFIRMATIONS}); confirming on the next poll.")
            return True

        cutoff = datetime.utcnow() - timedelta(hours=1)
        _recent_cheese_unlinks[:] = [t for t in _recent_cheese_unlinks if t > cutoff]
        if len(_recent_cheese_unlinks) >= CHEESE_UNLINK_LIMIT_PER_HOUR:
            logging.error(
                f"[CHEESE_UNLINK] {len(_recent_cheese_unlinks)} trackers already unlinked in "
                f"the last hour; holding tracker {ct_id} for room {db_id} in case Cheese is "
                f"answering 404 in error.")
            return True

        if await loop.run_in_executor(None, unlink_deleted_tracker, db_id, ct_id):
            _recent_cheese_unlinks.append(datetime.utcnow())
        # Stale whatever happened: unlinked, re-pointed since, or a failed write.
        # The supervisor starts a fresh task for whatever the room holds now.
        return False

    room_info['cheese_404_streak'] = 0

    if not new_data:
        return

    # 2. Timestamp Efficiency Check
    remote_time_str = new_data.get('updated_at')
    if not remote_time_str: 
        return # Should not happen on valid API

    # Convert remote string to compare with DB datetime
    # Simple string comparison is risky due to timezone formatting diffs, 
    # but if the DB stored the exact string, we could compare strings. 
    # For safety, we let the DB Update function handle the decision logic or compare here loosely.
    # Optimization: If we stored the raw string in DB, we could compare here instantly.
    # For now, we proceed to the thread if data exists.
    
    # 3. Offload Processing to Thread
    # The sync function will check if the timestamps match exactly before processing logic
    notifications_payload = await loop.run_in_executor(
        None, 
        process_cheese_update, 
        db_id, 
        new_data, 
        remote_time_str
    )

    # 4. Send Pushes (if any)
    if notifications_payload:
        for user_id, data in notifications_payload.items():
            logging.info(f"[CHEESE_NOTIFY] Sending {len(data['notifications'])} to user {user_id}")
            tokens_data = data['tokens']
            if isinstance(tokens_data, dict):
                for platform, tokens in tokens_data.items():
                    if tokens:
                        await send_push_notifications(data['notifications'], tokens, loop, platform=platform,
                                                      data_only_tokens=data.get('data_only_tokens'))
            else:
                await send_push_notifications(data['notifications'], tokens_data, loop, platform='android',
                                              data_only_tokens=data.get('data_only_tokens'))

    # 5. Retry pushes that did not reach Cheese (#304). Only now, after Cheese has
    # answered this poll, and after the sync, which leaves a pending claim alone
    # rather than demoting it.
    #
    # Held under the Cheese semaphore: a retry is blocking I/O on the shared
    # executor, and a slow Cheese can make one take many seconds per slot. Without
    # the cap, every tracker with pending rows would hold a thread at once and
    # starve AP polling along with it.
    flask_app = room_info.get('app')
    if flask_app is not None:
        from app.api_cheese import retry_pending_cheese_pushes
        async with cheese_semaphore:
            await loop.run_in_executor(None, retry_pending_cheese_pushes, flask_app, ct_id, new_data)

def db_read_room_poll_state(db_id):
    session = Session()
    try:
        room = session.query(TrackedRoom).filter_by(id=db_id).first()
        if not room: return None
        
        # Check if any active tracked slot in this room needs backfill
        needs_backfill = session.query(UserTrackedSlot.id).join(
            UserRoomSubscription
        ).filter(
            UserTrackedSlot.room_id == db_id,
            UserTrackedSlot.needs_backfill == True,
            UserRoomSubscription.is_archived == False
        ).first() is not None

        # db_process_poll_data bails before computing completion facts when a
        # room has no active tracked slots, so the gatekeeper must not force
        # polls for those rooms -- it would refetch forever and never persist.
        has_tracked_slots = session.query(UserTrackedSlot.id).join(
            UserRoomSubscription
        ).filter(
            UserTrackedSlot.room_id == db_id,
            UserRoomSubscription.is_archived == False
        ).first() is not None

        return {
            'room_uuid': room.room_id,
            'tracker_id': room.tracker_id,
            'has_tracked_slots': has_tracked_slots,
            'cached_players_json_str': room.cached_players_json,
            'game_checksums_json_str': room.game_checksums_json,
            'is_complete_status': room.is_complete,
            'last_remote_activity': room.last_remote_activity,
            'cached_full_address': room.cached_full_address,
            'hostname': room.hostname,
            'needs_backfill': needs_backfill,
            'is_setup': room.is_setup
        }
    except Exception as e:
        return None
    finally:
        Session.remove()

# =============================================================================
# SETUP LOGIC
# =============================================================================

def _defer_setup_for_outage(db_id, hostname, status_code):
    """Retry later without db_handle_setup_failure, whose fifth call suspends the room."""
    _global_setup_cooldowns[db_id] = datetime.utcnow() + timedelta(seconds=SETUP_OUTAGE_RETRY_SECONDS)
    logging.warning(
        f"[POLLER_SETUP_WARN][RoomDBID:{db_id}] Host {hostname} unavailable (HTTP {status_code}). "
        f"Retrying setup in {SETUP_OUTAGE_RETRY_SECONDS}s."
    )

async def run_room_setup(room_info, loop):
    """
    Performs setup for a new room, including fetching static tracker data
    for total check counts.
    """
    db_id = room_info['db_id']
    hostname = room_info['hostname']
    room_uuid = room_info['room_uuid']

    access = host_breaker.acquire(hostname)
    if access is None:
        return

    logging.info(f"[POLLER_SETUP][RoomDBID:{db_id}] Starting setup...")

    setup_data = {}
    last_activity_dt = None
    outcome_recorded = False

    try:
        status_url = f"https://{hostname}/api/room_status/{room_uuid}"
        room_status, status_code = await fetch_json_with_status(
            status_url,
            session=get_aiohttp_session(),
            timeout=GATEKEEPER_TIMEOUT_SECONDS,
        )
        if _is_host_outage(status_code, room_status):
            host_breaker.record_failure(hostname, from_probe=(access == 'probe'))
            outcome_recorded = True
            _defer_setup_for_outage(db_id, hostname, status_code)
            return

        if status_code != 200 or not room_status:
            logging.error(f"[POLLER_SETUP_ERROR][RoomDBID:{db_id}] Failed to fetch room status (HTTP {status_code}).")
            await loop.run_in_executor(None, db_handle_setup_failure, db_id)
            return

        remote_activity_str = room_status.get('last_activity')
        if remote_activity_str:
            try:
                dt_aware = parsedate_to_datetime(remote_activity_str)
                last_activity_dt = dt_aware.astimezone(timezone.utc).replace(tzinfo=None)
                setup_data['last_remote_activity'] = last_activity_dt
            except Exception as e:
                logging.warning(f"[POLLER_SETUP_WARN][RoomDBID:{db_id}] Failed to parse last_activity '{remote_activity_str}': {e}")
        
        new_tracker_id = room_status.get('tracker')
        if not new_tracker_id:
            host_breaker.record_success(hostname)
            outcome_recorded = True
            logging.warning(f"[POLLER_SETUP_WARN][RoomDBID:{db_id}] No tracker ID found in status. Cannot fetch static data.")
            await loop.run_in_executor(None, db_handle_setup_failure, db_id, last_activity_dt)
            return
        
        setup_data['tracker_id'] = new_tracker_id

        # --- INITIALIZE PLAYER CACHE ---
        players = room_status.get('players', [])
        if players:
            player_list = [{'slot_id': i + 1, 'name': p[0], 'game': p[1], 'is_finished': False, 'has_all_checks': False, 'total_locations': 0} for i, p in enumerate(players)]
            setup_data['cached_players_json'] = json.dumps(player_list)
            setup_data['cached_total_slots'] = len(player_list)
            logging.info(f"[POLLER_SETUP][RoomDBID:{db_id}] Found {len(players)} players. Initializing cache.")
        # ------------------------------

        tracker_url = f"https://{hostname}/api/tracker/{new_tracker_id}"
        tracker_data = await fetch_json(tracker_url)
        
        finished_slots = set()
        if tracker_data:
            statuses = tracker_data.get('player_status', {})
            if isinstance(statuses, dict):
                finished_slots = {int(p) for p, s in statuses.items() if s == 30}
            elif isinstance(statuses, list):
                for s in statuses:
                    if isinstance(s, dict) and s.get('status') == 30:
                        finished_slots.add(s.get('player'))

        static_tracker_url = f"https://{hostname}/api/static_tracker/{new_tracker_id}"
        static_data, static_status = await fetch_json_with_status(
            static_tracker_url,
            session=get_aiohttp_session(),
            timeout=TRACKER_FETCH_TIMEOUT_SECONDS,
        )
        if _is_host_outage(static_status, static_data):
            host_breaker.record_failure(hostname, from_probe=(access == 'probe'))
            outcome_recorded = True
            _defer_setup_for_outage(db_id, hostname, static_status)
            return

        if not static_data:
             logging.warning(f"[POLLER_SETUP_WARN][RoomDBID:{db_id}] Failed to fetch static tracker data. Aborting setup to avoid saving 0s.")
             await loop.run_in_executor(None, db_handle_setup_failure, db_id, last_activity_dt)
             return

        host_breaker.record_success(hostname)
        outcome_recorded = True
        
        totals_map = {}
        if static_data and 'player_locations_total' in static_data:
            for entry in static_data['player_locations_total']:
                if 'player' in entry and 'total_locations' in entry:
                    totals_map[entry['player']] = entry['total_locations']

        players_raw = room_status.get('players', [])
        player_list = []
        for i, p in enumerate(players_raw):
            slot_id = i + 1
            player_list.append({
                'slot_id': slot_id, 
                'name': p[0], 
                'game': p[1],
                'total_locations': totals_map.get(slot_id, 0),
                'is_finished': slot_id in finished_slots,
                # Seeded false; the first poll computes it from player_checks_done.
                'has_all_checks': False
            })
        
        setup_data['cached_players_json'] = json.dumps(player_list)
        setup_data['cached_total_slots'] = len(player_list)
        setup_data['cached_full_address'] = f"{hostname}:{room_status.get('last_port', '')}"
        setup_data['last_api_check'] = datetime.utcnow()

        port = room_status.get('last_port')
        checksums = {}

        if port:
            uris_to_try = [
                f"wss://{hostname}:{port}",
                f"ws://{hostname}:{port}"
            ]
            
            parts = hostname.split('.')
            base_domain = None 
            
            if len(parts) > 2:
                base_domain = ".".join(parts[1:])
                uris_to_try.extend([
                    f"wss://{base_domain}:{port}",
                    f"ws://{base_domain}:{port}"
                ])

            max_ws_retries = 2
            ws_success = False

            any_datapackage_failed = False

            for uri in uris_to_try:
                if ws_success:
                    break
                    
                for attempt in range(1, max_ws_retries + 1):
                    try:
                        logging.debug(f"[POLLER_SETUP] WebSocket attempt {attempt}/{max_ws_retries} for {uri}")
                        session = get_aiohttp_session()
                        async with session.ws_connect(uri, timeout=5, max_msg_size=16*1024*1024) as ws:
                            msg = await ws.receive(timeout=5)
                            if msg.type == aiohttp.WSMsgType.TEXT:
                                room_info_msg = json.loads(msg.data)
                                
                                # --- ZOMBIE PORT GUARDRAIL ---
                                ws_games = set(room_info_msg[0].get('games', []))
                                ws_games.discard('Archipelago')
                                
                                http_games = set(p[1] for p in players_raw)
                                http_games.discard('Archipelago')
                                
                                if ws_games != http_games:
                                    logging.warning(f"[POLLER_SETUP_WARN][RoomDBID:{db_id}] Zombie port detected on {uri}! WS Games: {ws_games} | HTTP Games: {http_games}")
                                    continue 
                                # -----------------------------

                                checksums = room_info_msg[0].get('datapackage_checksums', {})
                                ws_success = True
                                
                                # --- TRACKER AUTHENTICATION ---
                                authenticated = False
                                server_version = room_info_msg[0].get('version', {"major": 0, "minor": 4, "build": 4, "class": "Version"})
                                
                                tracker_player = None
                                for p in players_raw:
                                    if len(p) >= 2 and p[1] != 'Archipelago':
                                        tracker_player = p
                                        break
                                if not tracker_player and players_raw:
                                    tracker_player = players_raw[0]
                                    
                                if tracker_player:
                                    p_name, p_game = tracker_player[0], tracker_player[1]
                                    connect_packet = {
                                        "cmd": "Connect",
                                        "password": "",
                                        "game": p_game,
                                        "name": p_name,
                                        "uuid": f"poller-uuid-{db_id}",
                                        "tags": ["Tracker"],
                                        "version": server_version,
                                        "items_handling": 0
                                    }
                                    try:
                                        logging.info(f"[POLLER_SETUP][RoomDBID:{db_id}] Attempting Tracker handshake as '{p_name}' ({p_game})...")
                                        await ws.send_json([connect_packet])
                                        
                                        connect_timeout = 3.0
                                        start_conn_time = time.time()
                                        while time.time() - start_conn_time < connect_timeout:
                                            conn_msg = await ws.receive(timeout=1.0)
                                            if conn_msg.type == aiohttp.WSMsgType.TEXT:
                                                payload = json.loads(conn_msg.data)
                                                if isinstance(payload, list):
                                                     connected_cmd = next((p for p in payload if p.get("cmd") == "Connected"), None)
                                                     refused_cmd = next((p for p in payload if p.get("cmd") == "ConnectionRefused"), None)
                                                     if connected_cmd:
                                                         logging.info(f"[POLLER_SETUP][RoomDBID:{db_id}] Tracker authentication succeeded.")
                                                         authenticated = True
                                                         break
                                                     elif refused_cmd:
                                                         logging.warning(f"[POLLER_SETUP_WARN][RoomDBID:{db_id}] Tracker authentication refused: {refused_cmd.get('errors')}")
                                                         break
                                            elif conn_msg.type in (aiohttp.WSMsgType.CLOSE, aiohttp.WSMsgType.CLOSED, aiohttp.WSMsgType.ERROR):
                                                logging.warning(f"[POLLER_SETUP_WARN][RoomDBID:{db_id}] WebSocket closed during Tracker handshake.")
                                                break
                                    except Exception as conn_err:
                                        logging.warning(f"[POLLER_SETUP_WARN][RoomDBID:{db_id}] Tracker handshake exception: {conn_err}")
                                
                                if base_domain and (uri.startswith(f"wss://{base_domain}") or uri.startswith(f"ws://{base_domain}")):
                                    setup_data['cached_full_address'] = f"{base_domain}:{port}"
                                if checksums:
                                    # Before the cache check, not after it: the
                                    # checksums it reports as already cached are
                                    # ones this setup will never download, so
                                    # nothing else would keep the sweep off them.
                                    if not await loop.run_in_executor(
                                            None, db_record_room_checksums, db_id, json.dumps(checksums)):
                                        return
                                    missing_checksums = await loop.run_in_executor(None, db_get_missing_checksums, list(checksums.values()))
                                    missing_games = [game for game, chk in checksums.items() if chk in missing_checksums]
                                    
                                    if missing_games:
                                        logging.info(f"[POLLER_SETUP][RoomDBID:{db_id}] Fetching {len(missing_games)} missing datapackages via WebSocket (one at a time)...")
                                        
                                        batch_size = 1
                                        batches = [missing_games[i:i + batch_size] for i in range(0, len(missing_games), batch_size)]
                                        
                                        for batch_idx, batch in enumerate(batches):
                                             logging.info(f"[POLLER_SETUP][RoomDBID:{db_id}] Fetching datapackage {batch_idx + 1}/{len(batches)}: {batch[0]}")
                                             
                                             # Request name groups if authenticated
                                             if authenticated:
                                                 get_keys = []
                                                 for game in batch:
                                                     get_keys.extend([
                                                         f"_read_item_name_groups_{game}",
                                                         f"_read_location_name_groups_{game}"
                                                     ])
                                                 logging.info(f"[POLLER_SETUP][RoomDBID:{db_id}] Requesting name groups for: {batch}")
                                                 await ws.send_json([{"cmd": "Get", "keys": get_keys}])
                                             
                                             await ws.send_json([{"cmd": "GetDataPackage", "games": batch}])
                                             
                                             remaining_in_batch = set(batch)
                                             batch_timeout = 30
                                             start_batch_time = time.time()
                                             
                                             received_game_data = {}
                                             retrieved_groups = {game: {"item_name_groups": {}, "location_name_groups": {}} for game in batch}
                                             
                                             while remaining_in_batch:
                                                 elapsed = time.time() - start_batch_time
                                                 remaining_time = batch_timeout - elapsed
                                                 if remaining_time <= 0:
                                                     logging.warning(f"[POLLER_SETUP_WARN][RoomDBID:{db_id}] WebSocket timeout waiting for DataPackage payload for batch.")
                                                     any_datapackage_failed = True
                                                     break
                                                 
                                                 try:
                                                     ws_msg = await ws.receive(timeout=remaining_time)
                                                     if ws_msg.type == aiohttp.WSMsgType.TEXT:
                                                         payload = json.loads(ws_msg.data)
                                                         if isinstance(payload, list):
                                                             for packet in payload:
                                                                 cmd = packet.get("cmd")
                                                                 if cmd == "Retrieved":
                                                                     keys_dict = packet.get("keys", {})
                                                                     for k_name, k_val in keys_dict.items():
                                                                         if not isinstance(k_val, dict):
                                                                             continue
                                                                         if k_name.startswith("_read_item_name_groups_"):
                                                                             g_name = k_name[len("_read_item_name_groups_"):]
                                                                             if g_name in retrieved_groups:
                                                                                 retrieved_groups[g_name]["item_name_groups"] = k_val
                                                                         elif k_name.startswith("_read_location_name_groups_"):
                                                                             g_name = k_name[len("_read_location_name_groups_"):]
                                                                             if g_name in retrieved_groups:
                                                                                 retrieved_groups[g_name]["location_name_groups"] = k_val
                                                                 elif cmd == "DataPackage":
                                                                     dp_data = packet.get("data") or packet.get("datapackage")
                                                                     actual_datapackage = dp_data.get("games") if isinstance(dp_data, dict) else {}
                                                                     if not isinstance(actual_datapackage, dict):
                                                                         actual_datapackage = {}
                                                                     for game_name, game_data in actual_datapackage.items():
                                                                         matched_game = next((g for g in remaining_in_batch if g.lower() == game_name.lower()), None)
                                                                         if matched_game:
                                                                             received_game_data[matched_game] = game_data
                                                                             remaining_in_batch.discard(matched_game)
                                                     elif ws_msg.type in (aiohttp.WSMsgType.CLOSE, aiohttp.WSMsgType.CLOSED, aiohttp.WSMsgType.ERROR):
                                                         logging.warning(f"[POLLER_SETUP_WARN][RoomDBID:{db_id}] WebSocket connection closed while fetching datapackages.")
                                                         any_datapackage_failed = True
                                                         break
                                                 except asyncio.TimeoutError:
                                                     logging.warning(f"[POLLER_SETUP_WARN][RoomDBID:{db_id}] WebSocket timeout waiting for DataPackage payload for batch.")
                                                     any_datapackage_failed = True
                                                     break
                                             
                                             # Process and write all received games in this batch to DB
                                             for game_name, game_data in received_game_data.items():
                                                 chk = checksums.get(game_name)
                                                 if not chk or not isinstance(game_data, dict):
                                                     continue
                                                 
                                                 # Inject retrieved groups into game_data
                                                 if game_name in retrieved_groups:
                                                     if retrieved_groups[game_name]["item_name_groups"]:
                                                         game_data["item_name_groups"] = retrieved_groups[game_name]["item_name_groups"]
                                                     if retrieved_groups[game_name]["location_name_groups"]:
                                                         game_data["location_name_groups"] = retrieved_groups[game_name]["location_name_groups"]
                                                 
                                                 # Use a lock keyed by checksum to prevent concurrent writes/insertions
                                                 if chk not in datapackage_locks:
                                                     if len(datapackage_locks) > 500:
                                                         to_remove = [k for k, v in datapackage_locks.items() if not v.locked()]
                                                         for k in to_remove[:100]:
                                                             del datapackage_locks[k]
                                                     datapackage_locks[chk] = asyncio.Lock()
                                                 
                                                 async with datapackage_locks[chk]:
                                                     still_missing = await loop.run_in_executor(None, db_get_missing_checksums, [chk])
                                                     if not still_missing:
                                                         continue
                                                         
                                                     current_game_entries = []
                                                     seen_ids = set()
                                                     
                                                     # 1. Items
                                                     for n, eid in game_data.get('item_name_to_id', {}).items():
                                                         if ('item', eid) in seen_ids:
                                                             continue
                                                         seen_ids.add(('item', eid))
                                                         current_game_entries.append(DatapackageCache(
                                                             game=game_name, checksum=chk, entity_type='item', entity_id=eid, entity_name=n
                                                         ))
                                                         
                                                     # 2. Locations
                                                     for n, eid in game_data.get('location_name_to_id', {}).items():
                                                         if ('location', eid) in seen_ids:
                                                             continue
                                                         seen_ids.add(('location', eid))
                                                         current_game_entries.append(DatapackageCache(
                                                             game=game_name, checksum=chk, entity_type='location', entity_id=eid, entity_name=n
                                                         ))
                                                         
                                                     # 3. Process Item Groups
                                                     for g_name, g_items in game_data.get('item_name_groups', {}).items():
                                                         g_id = generate_negative_id('item_group', g_name)
                                                         current_game_entries.append(DatapackageCache(
                                                             game=game_name, checksum=chk, entity_type='item_group', entity_id=g_id, entity_name=g_name
                                                         ))
                                                         
                                                     item_groups = game_data.get('item_name_groups', {})
                                                     if item_groups:
                                                         current_game_entries.append(DatapackageCache(
                                                             game=game_name, checksum=chk, entity_type='item_name_groups_json', entity_id=0, entity_name=json.dumps(item_groups)
                                                         ))
                                                         
                                                     # 4. Process Location Groups
                                                     for g_name, g_locations in game_data.get('location_name_groups', {}).items():
                                                         g_id = generate_negative_id('location_group', g_name)
                                                         current_game_entries.append(DatapackageCache(
                                                             game=game_name, checksum=chk, entity_type='location_group', entity_id=g_id, entity_name=g_name
                                                         ))
                                                         
                                                     loc_groups = game_data.get('location_name_groups', {})
                                                     if loc_groups:
                                                         current_game_entries.append(DatapackageCache(
                                                             game=game_name, checksum=chk, entity_type='location_name_groups_json', entity_id=0, entity_name=json.dumps(loc_groups)
                                                         ))
                                                                 
                                                     if not current_game_entries:
                                                         current_game_entries.append(DatapackageCache(
                                                             game=game_name, checksum=chk, entity_type='_metadata', entity_id=0, entity_name='_empty_datapackage'
                                                         ))
                                                     else:
                                                         current_game_entries.append(DatapackageCache(
                                                             game=game_name, checksum=chk, entity_type='_metadata', entity_id=0, entity_name='_completed_v2'
                                                         ))
                                                         
                                                     try:
                                                         await loop.run_in_executor(None, db_cache_datapackage, current_game_entries)
                                                     except Exception as e:
                                                         logging.error(f"[POLLER_SETUP_ERROR][RoomDBID:{db_id}] Failed to save WS datapackage: {e}")
                                                         any_datapackage_failed = True
                                             
                                             if remaining_in_batch:
                                                 any_datapackage_failed = True
                                                 logging.warning(f"[POLLER_SETUP_WARN][RoomDBID:{db_id}] Failed to fetch all missing datapackages in batch via WebSocket. Remaining: {remaining_in_batch}")
                                                 break
                                break
                            
                    except Exception as ws_e:
                        logging.warning(f"[POLLER_SETUP_WARN][RoomDBID:{db_id}] WebSocket attempt {attempt} failed for {uri}: {ws_e}")
                        
                        if attempt < max_ws_retries:
                            logging.info(f"[POLLER_SETUP] Waiting 2 seconds before retry...")
                            await asyncio.sleep(2)
                        else:
                            logging.info(f"[POLLER_SETUP_INFO][RoomDBID:{db_id}] Exhausted attempts for {uri}.")

            if not ws_success:
                 logging.warning(f"[POLLER_SETUP_WARN][RoomDBID:{db_id}] WebSocket setup failed. Cannot fetch checksums.")
                 any_datapackage_failed = True

        if not ws_success or not checksums:
            logging.warning(f"[POLLER_SETUP_WARN][RoomDBID:{db_id}] No valid checksums or connection. Aborting setup.")
            await loop.run_in_executor(None, db_handle_setup_failure, db_id, last_activity_dt)
            return

        new_checksums_json_str = json.dumps(checksums)
        setup_data['game_checksums_json'] = new_checksums_json_str

        # Unconditional, where this used to run only after a download error.
        # A clean run can still reach here with a datapackage missing: one the
        # cache check found present and the retention sweep removed while the
        # rest were downloading. Marking is_setup on that leaves the room
        # polling against names it cannot resolve until the supervisor's next
        # 15 minute cache check notices (#528). One indexed query per setup.
        still_missing_chks = await loop.run_in_executor(None, db_get_missing_checksums, list(checksums.values()))
        if still_missing_chks:
            still_missing_names = [g for g, c in checksums.items() if c in still_missing_chks]
            logging.warning(f"[POLLER_SETUP_WARN][RoomDBID:{db_id}] Setup incomplete. Still missing datapackages for: {still_missing_names}")
            await loop.run_in_executor(None, db_handle_setup_failure, db_id, last_activity_dt)
            return
        elif any_datapackage_failed:
            logging.info(f"[POLLER_SETUP][RoomDBID:{db_id}] All datapackages now cached despite earlier errors. Proceeding with setup.")

        setup_data['is_setup'] = True 
        logging.info(f"[POLLER_SETUP][RoomDBID:{db_id}] Setup complete.")


    except Exception as e:
        logging.error(f"[POLLER_SETUP_ERROR][RoomDBID:{db_id}] Setup error: {e}", exc_info=True)
        await loop.run_in_executor(None, db_handle_setup_failure, db_id, last_activity_dt)
        return
    finally:
        if access == 'probe' and not outcome_recorded:
            host_breaker.release_probe(hostname)

    try:
        await loop.run_in_executor(None, db_commit_setup_data, db_id, setup_data)
    except Exception as e:
        logging.error(f"[POLLER_SETUP_ERROR][RoomDBID:{db_id}] Failed to commit setup data: {e}", exc_info=True)

    finally:
        Session.remove()

def collect_required_checksums(rooms):
    """Every checksum the given rooms need, naming any room whose data is unreadable.

    Such a room used to be skipped by a bare except with nothing in the logs (#336).
    """
    required = set()
    unreadable = []
    for room in rooms:
        values = room_checksums(room.game_checksums_json)
        if values is None:
            unreadable.append(room.id)
            continue
        required.update(values)
    if unreadable:
        logging.warning(
            f"[CACHE_CHECK] Skipped {len(unreadable)} room(s) with unreadable "
            f"game_checksums_json: {unreadable[:20]}")
    return required


def log_unresolved_checksums(missing, required, rooms):
    """Warn when checksums cannot be resolved, and how many rooms that holds back.

    Each such room is re-queued for setup behind a backoff that caps at five
    minutes and never gives up. On 2026-09-11 that was ~1,577 checksums and the
    only way to see it was a database query (#336). Zero after #339, so this is
    the signal that it has come back.
    """
    if not missing:
        return
    held = sum(
        1 for room in rooms
        if any(c in missing for c in (room_checksums(room.game_checksums_json) or ())))
    sample = sorted(missing)[:5]
    logging.warning(
        f"[CACHE_CHECK] {len(missing)} of {len(required)} checksums unresolved "
        f"(e.g. {sample}), holding {held} room(s) in the setup retry loop.")


def db_get_missing_checksums(checksums_to_check):
    if not checksums_to_check: return set()
    session = Session()
    try:
        # Self-healing: if a checksum is marked completed (old) or has 0 items and locations, delete it
        # to trigger a redownload/rebuild.
        completed_old_checksums = [c[0] for c in session.query(DatapackageCache.checksum).filter(
            DatapackageCache.checksum.in_(checksums_to_check),
            DatapackageCache.entity_type == '_metadata',
            DatapackageCache.entity_name == '_completed'
        ).all()]
        
        completed_v2_checksums = [c[0] for c in session.query(DatapackageCache.checksum).filter(
            DatapackageCache.checksum.in_(checksums_to_check),
            DatapackageCache.entity_type == '_metadata',
            DatapackageCache.entity_name == '_completed_v2'
        ).all()]
        
        checksums_to_delete = set(completed_old_checksums)
        
        # Also check completed_v2 caches with 0 items/locations or missing group members
        if completed_v2_checksums:
            from sqlalchemy import exists
            from sqlalchemy.orm import aliased
            D2 = aliased(DatapackageCache)
            
            checksums_without_data = [c[0] for c in session.query(DatapackageCache.checksum).filter(
                DatapackageCache.checksum.in_(completed_v2_checksums),
                DatapackageCache.entity_type == '_metadata',
                DatapackageCache.entity_name == '_completed_v2',
                ~exists().where(
                    (D2.checksum == DatapackageCache.checksum) &
                    D2.entity_type.in_(['item', 'location'])
                )
            ).all() if c and c[0]]
            
            for chk in checksums_without_data:
                checksums_to_delete.add(chk)

            # Check if any cache version has item groups but lacks the serialized JSON row
            # We fetch both sets separately and do a set difference in Python to avoid slow SQL NOT IN subqueries
            has_groups = set(c[0] for c in session.query(DatapackageCache.checksum).filter(
                DatapackageCache.checksum.in_(completed_v2_checksums),
                DatapackageCache.entity_type == 'item_group'
            ).distinct().all() if c and c[0])
            
            has_json = set(c[0] for c in session.query(DatapackageCache.checksum).filter(
                DatapackageCache.checksum.in_(completed_v2_checksums),
                DatapackageCache.entity_type == 'item_name_groups_json'
            ).distinct().all() if c and c[0])
            
            bad_checksums = list(has_groups - has_json)
            for chk in bad_checksums:
                checksums_to_delete.add(chk)
                    
        if checksums_to_delete:
            for chk in checksums_to_delete:
                logging.info(f"[SELF_HEALING] Checksum {chk} is outdated or has 0 items/locations. Deleting from cache to trigger redownload.")
            session.query(DatapackageCache).filter(DatapackageCache.checksum.in_(list(checksums_to_delete))).delete(synchronize_session=False)
            session.commit()

        # A checksum is considered cached if and only if it has a '_completed_v2' or '_empty_datapackage' marker
        existing = set(c[0] for c in session.query(DatapackageCache.checksum).filter(
            DatapackageCache.checksum.in_(checksums_to_check),
            DatapackageCache.entity_type == '_metadata',
            DatapackageCache.entity_name.in_(['_completed_v2', '_empty_datapackage'])
        ).distinct())
        return set(checksums_to_check) - existing
    except Exception as e:
        logging.error(f"[POLLER_DB_ERROR] Failed to check missing checksums: {e}")
        return set()
    finally:
        Session.remove()

def db_cache_datapackage(entries):
    """
    Synchronously caches a single game's datapackage entries using atomic upserts.
    Wipes existing entries for the checksum first to clean legacy structures.
    """
    if not entries: return
    session = Session()
    try:
        checksum = entries[0].checksum
        session.query(DatapackageCache).filter_by(checksum=checksum).delete()
        
        insert_stmt = sqlite_insert if is_sqlite else pg_insert
        
        # Convert DatapackageCache objects to dictionaries for bulk execution
        values = [
            {
                'game': e.game,
                'checksum': e.checksum,
                'entity_type': e.entity_type,
                'entity_id': e.entity_id,
                'entity_name': e.entity_name
            }
            for e in entries
        ]
        
        chunk_size = 500
        for i in range(0, len(values), chunk_size):
            chunk = values[i:i + chunk_size]
            stmt = insert_stmt(DatapackageCache).values(chunk)
            stmt = stmt.on_conflict_do_nothing(
                index_elements=['checksum', 'entity_type', 'entity_id']
            )
            session.execute(stmt)
            session.commit()
            
    except Exception as e:
        session.rollback()
        logging.error(f"[POLLER_DB_ERROR] Failed to save datapackage: {e}", exc_info=True)
        raise e
    finally:
        Session.remove()

def db_record_room_checksums(db_id, game_checksums_json_str):
    """Claim a room's checksums before setup starts relying on their datapackages.

    The retention sweep evicts any cached checksum no room references (#528),
    and game_checksums_json is written once, by db_commit_setup_data, at the
    very end of setup. Until then this room references nothing, so a sweep
    running alongside it -- the janitor is a background task and fires on the
    first supervisor pass after every restart, which is exactly when the setup
    burst happens -- can delete a datapackage this setup either just downloaded
    or found already cached and therefore skipped.

    Deliberately not db_commit_setup_data, which also resets failed_poll_count
    and would flatten the setup backoff. is_setup is untouched, so a room whose
    setup then fails is retried as before; it now also counts in
    log_unresolved_checksums, which is accurate.
    """
    session = Session()
    try:
        updated = session.query(TrackedRoom).filter_by(id=db_id).update(
            {'game_checksums_json': game_checksums_json_str},
            synchronize_session=False)
        session.commit()
        if not updated:
            logging.warning(f"[POLLER_DB_ERROR][RoomDBID:{db_id}] Room vanished before recording checksums.")
        return bool(updated)
    except Exception as e:
        session.rollback()
        raise e
    finally:
        Session.remove()

def db_commit_setup_data(db_id, setup_data):
    session = Session()
    try:
        room = session.query(TrackedRoom).filter_by(id=db_id).first()
        if not room: 
            logging.warning(f"[POLLER_DB_ERROR][RoomDBID:{db_id}] Room vanished before setup commit.")
            return
        
        room.failed_poll_count = 0

        if 'cached_players_json' in setup_data: room.cached_players_json = setup_data['cached_players_json']
        if 'cached_total_slots' in setup_data: room.cached_total_slots = setup_data['cached_total_slots']
        if 'cached_full_address' in setup_data: room.cached_full_address = setup_data['cached_full_address']
        if 'last_api_check' in setup_data: room.last_api_check = setup_data['last_api_check']
        if 'tracker_id' in setup_data: room.tracker_id = setup_data['tracker_id']
        if 'game_checksums_json' in setup_data: room.game_checksums_json = setup_data['game_checksums_json']
        if 'last_remote_activity' in setup_data: room.last_remote_activity = setup_data['last_remote_activity']
        if setup_data.get('is_setup'): room.is_setup = True

        session.commit()
        
    except Exception as e:
        session.rollback()
        raise e
    finally:
        Session.remove()

def db_handle_setup_failure(db_id, last_remote_activity=None):
    """
    Synchronously increments the failure count for a room during setup.
    If it exceeds the limit, suspends the room to stop the error loop.
    Also records the last known remote activity if provided.
    """
    session = Session()
    try:
        room = session.query(TrackedRoom).filter_by(id=db_id).first()
        if not room:
            return

        room.failed_poll_count += 1
        if last_remote_activity:
            room.last_remote_activity = last_remote_activity
        
        # Explicitly set is_setup to False since setup failed/is incomplete
        room.is_setup = False

        if room.failed_poll_count >= 5:
            room.is_suspended = True
            logging.warning(f"[POLLER_ACTION][RoomDBID:{db_id}] Suspended room after repeated setup failures.")
        
        session.commit()
    except Exception as e:
        logging.error(f"[POLLER_DB_ERROR] Failed to handle setup failure: {e}")
        session.rollback()
        raise e
    finally:
        Session.remove()


# =============================================================================
# SUPERVISOR & WORKERS
# =============================================================================

async def poll_room_with_interval(room_info, loop):
    await asyncio.sleep(random.uniform(1, 60))
    while True:
        try:
            await run_room_poll(room_info, loop)
        except asyncio.CancelledError:
            break
        except Exception as e:
            logging.error(f"[POLLER_ERROR] Interval error: {e}", exc_info=True)
        
        try:
            # Add per-cycle jitter to prevent rooms from re-synchronizing into waves
            jitter = random.uniform(-30, 30)
            sleep_duration = max(1.0, POLLING_INTERVAL_SECONDS + jitter)
            await asyncio.sleep(sleep_duration)
        except asyncio.CancelledError:
            break

def cheese_task_is_current(task, ct_id):
    """Whether a room's running Cheese task is still polling the room's tracker.

    A task keeps the room_info it started with, tracker id included, for its whole
    life. When a room is re-pointed -- a replacement imported after an unlink
    (#352), or a pending-room merge -- a task that only had to exist would go on
    polling the old id forever and the new tracker would never be polled. A task
    that has finished, which it does after any unlink attempt, is not current
    either.
    """
    return (
        task is not None
        and not task.done()
        and getattr(task, 'cheese_tracker_id', None) == ct_id
    )

async def poll_cheese_with_interval(room_info, loop):
    """
    Dedicated loop for Cheese polling to keep it independent of AP polling errors.
    """
    # Stagger start slightly to avoid thundering herd with AP poll
    await asyncio.sleep(random.randint(5, 60))    
    
    while True:
        try:
            if await run_cheese_poll(room_info, loop) is False:
                break
        except asyncio.CancelledError:
            break
        except Exception as e:
            logging.error(f"[CHEESE_LOOP_ERROR] {room_info['db_id']}: {e}")
        
        try:
            # Add per-cycle jitter to prevent rooms from re-synchronizing into waves
            jitter = random.uniform(-30, 30)
            sleep_duration = max(1.0, POLLING_INTERVAL_SECONDS + jitter)
            await asyncio.sleep(sleep_duration)
        except asyncio.CancelledError:
            break

async def setup_worker(setup_queue, setup_semaphore, rooms_in_setup, loop):
    while True:
        room_info = None
        try:
            room_info = await setup_queue.get()
            async with setup_semaphore:
                await run_room_setup(room_info, loop)
        except (asyncio.CancelledError, RuntimeError):
            # Graceful shutdown or loop closed
            break
        except Exception as e:
            logging.error(f"[SETUP_WORKER_ERROR] Unhandled error: {e}", exc_info=True)
        finally:
            if room_info:
                rooms_in_setup.discard(room_info['db_id'])
                try:
                    setup_queue.task_done()
                except (ValueError, RuntimeError):
                    pass # Loop might be closing

_global_setup_cooldowns = {}

async def run_janitor(loop):
    """The daily cleanup, run off the supervisor loop. See poller_supervisor."""
    try:
        # 1. Delete orphaned rooms (No subscribers), and their history
        await loop.run_in_executor(None, db_run_cleanup)

        # 2. Suspend stale active rooms (Has subscribers, but no activity)
        await loop.run_in_executor(None, db_check_stale_rooms)

        # 3. Age out history past the retention window, inactive guests
        # and expired blocklist entries. Written long before this call
        # existed: nothing outside the test suite had ever invoked it,
        # while LLM.md and architecture.md both described the policy as
        # active. Each task is batched and capped per run.
        await loop.run_in_executor(None, run_all_retention_tasks)
    except asyncio.CancelledError:
        raise
    except Exception as e:
        # Logged here because nothing awaits this task. Before it moved off the
        # supervisor loop, the loop's own handler caught and logged this.
        logging.error(f"[JANITOR] Daily cleanup failed: {e}", exc_info=True)

async def poller_supervisor(app, loop):
    logging.info("[POLLER] Background polling service starting...")
    running_tasks = {}
    # Backdated so the janitor runs on the first supervisor pass, matching
    # last_cache_check and last_revive_check below. Initialised to utcnow() it
    # only fired 24 hours after boot, and every deploy or crash reset the clock,
    # so on a service that restarts more often than daily it never ran at all.
    # Each task it calls is bounded and cheap when there is nothing to do, so
    # running once per restart is affordable.
    last_cleanup_time = datetime.utcnow() - timedelta(hours=24)
    janitor_task = None

    setup_queue = asyncio.Queue()
    setup_semaphore = asyncio.Semaphore(2) 
    rooms_in_setup = set()
    
    asyncio.create_task(setup_worker(setup_queue, setup_semaphore, rooms_in_setup, loop))
    asyncio.create_task(setup_worker(setup_queue, setup_semaphore, rooms_in_setup, loop))

    # No SlotItemCount reconciliation here (#486). It used to run before the first
    # pass whenever any NotifiedItem lacked an item_index, as a one-time repair of
    # the legacy backfill's undercounts. That gate never closed: retention skips
    # un-indexed rows on purpose and polls only reach them in active rooms, so
    # 2.46M rows from before 30 Jul 2026 kept it open, and every restart spent
    # 2-5 minutes with no room polled. The repair only raises counts and no new
    # un-indexed rows are written, so every run after the first was a no-op.
    # reconcile_slot_item_counts is still there to run by hand.

    last_cache_check = datetime.utcnow() - timedelta(minutes=15)
    last_revive_check = datetime.utcnow() - timedelta(hours=2)
    missing_checksums = set()
    
    while True:
        try:
            log_resource_usage(app)
            active_rooms_in_db = await loop.run_in_executor(None, db_get_active_rooms)
            
            if active_rooms_in_db is None:
                await asyncio.sleep(SUPERVISOR_INTERVAL_SECONDS)
                continue
                
            now = datetime.utcnow()

            # --- SMART HEALING: Revive suspended rooms with new activity ---
            if now - last_revive_check > timedelta(hours=2):
                logging.info("[SUPERVISOR] Running periodic check to revive suspended rooms...")
                async def run_healing_task():
                    try:
                        await heal_suspended_rooms(loop)
                    except Exception as ex:
                        logging.error(f"[HEALING_ERROR] Failed during periodic revive check: {ex}", exc_info=True)
                asyncio.create_task(run_healing_task())
                last_revive_check = now

            # --- SMART HEALING: Batch check for missing cache entries ---
            if now - last_cache_check > timedelta(minutes=15):
                logging.info("[SUPERVISOR] Running batch cache check...")
                all_required_checksums = collect_required_checksums(active_rooms_in_db)

                missing_checksums = await loop.run_in_executor(None, db_get_missing_checksums, list(all_required_checksums))
                log_unresolved_checksums(missing_checksums, all_required_checksums, active_rooms_in_db)
                last_cache_check = now
            
            current_active_room_ids = {room.id for room in active_rooms_in_db}
            
            for room in active_rooms_in_db:
                room_info = {
                    'db_id': room.id, 
                    'hostname': room.hostname, 
                    'room_uuid': room.room_id,
                    'cheese_tracker_id': room.cheese_tracker_id,
                    'cheese_updated_at': room.cheese_updated_at,
                    # Retrying a Cheese push decrypts the user's key, which needs
                    # the app's config. See run_cheese_poll.
                    'app': app,
                }
                
                # --- GUARD: Check if this is a "Cheese Only" / Pending room ---
                is_pending_discovery = room.room_id.startswith("PENDING_DISCOVERY")

                # --- 1. Archipelago Task ---
                # ONLY run this if we have a real Room ID
                if not is_pending_discovery:
                    is_missing_data = not room.tracker_id or not room.game_checksums_json or room.game_checksums_json == '{}'
                    is_missing_players = not room.cached_players_json or room.cached_players_json == '[]'
                    has_total_locations = '"total_locations":' in (room.cached_players_json or "")
                    
                    # Detect if the underlying cache for this room's games is missing
                    # Silent on unreadable JSON: this runs every tick, and the
                    # batch cache check already names those rooms every 15 minutes.
                    checksums_for_room = room_checksums(room.game_checksums_json)
                    is_missing_cache = bool(checksums_for_room) and any(c in missing_checksums for c in checksums_for_room)

                    needs_setup = (not room.is_setup) or (room.is_setup and is_missing_data) or (not has_total_locations) or is_missing_players or is_missing_cache

                    if needs_setup:
                        # Exponential backoff based on failed_poll_count instead of hardcoded 10-minute delay
                        backfill_failures = getattr(room, 'failed_poll_count', 0) or 0
                        delay_seconds = min(10 * (2 ** backfill_failures), 300)
                        
                        cooldown_until = _global_setup_cooldowns.get(room.id)
                        # No `continue` here: the Cheese task below runs whatever the AP host is doing.
                        setup_deferred = (
                            host_breaker.is_open(room.hostname)
                            or (cooldown_until and now < cooldown_until)
                        )

                        if setup_deferred:
                            logging.debug(f"[SUPERVISOR] Setup for room {room.id} deferred.")
                        elif room.id not in running_tasks and room.id not in rooms_in_setup:
                            logging.info(f"[SUPERVISOR] Queuing room {room.id} for setup (Failures: {backfill_failures}, Retry in {delay_seconds}s).")
                            rooms_in_setup.add(room.id)
                            _global_setup_cooldowns[room.id] = now + timedelta(seconds=delay_seconds)
                            await setup_queue.put(room_info)
                            # THROTTLE: Stagger setup queuing
                            await asyncio.sleep(0.02)

                        elif room.id in running_tasks and room.id not in rooms_in_setup:
                            logging.info(f"[SUPERVISOR] Re-queuing running room {room.id} for metadata repair.")
                            rooms_in_setup.add(room.id)
                            _global_setup_cooldowns[room.id] = now + timedelta(seconds=delay_seconds)
                            await setup_queue.put(room_info)
                            # THROTTLE: Stagger setup repair
                            await asyncio.sleep(0.02)
                    else:
                        if room.id not in running_tasks:
                            logging.info(f"[SUPERVISOR] Starting AP poller for room {room.id}")
                            task = asyncio.create_task(poll_room_with_interval(room_info, loop))
                            running_tasks[room.id] = task
                            # THROTTLE: Stagger poller startup (Thundering Herd Fix)
                            await asyncio.sleep(0.02)
                
                # --- 2. Cheese Task ---
                # We run this regardless of AP status (even if Pending!)
                cheese_task_key = f"cheese_{room.id}"
                
                if room.cheese_tracker_id:
                    existing = running_tasks.get(cheese_task_key)
                    if not cheese_task_is_current(existing, room.cheese_tracker_id):
                        if existing is not None and not existing.done():
                            existing.cancel()
                        logging.info(f"[SUPERVISOR] Starting Cheese poller for room {room.id} (tracker {room.cheese_tracker_id})")
                        c_task = asyncio.create_task(poll_cheese_with_interval(room_info, loop))
                        c_task.cheese_tracker_id = room.cheese_tracker_id
                        running_tasks[cheese_task_key] = c_task
                        # THROTTLE: Stagger cheese startup
                        await asyncio.sleep(0.02)
                else:
                    if cheese_task_key in running_tasks:
                        running_tasks[cheese_task_key].cancel()
                        del running_tasks[cheese_task_key]

            # Cleanup inactive tasks
            active_task_keys = current_active_room_ids.union(
                {f"cheese_{rid}" for rid in current_active_room_ids}
            )
            
            inactive_keys = set(running_tasks.keys()) - active_task_keys
            for key in inactive_keys:
                logging.info(f"[SUPERVISOR] Stopping poller task {key}.")
                task_to_stop = running_tasks.pop(key, None)
                if task_to_stop:
                    task_to_stop.cancel()

            # Started as a background task, never awaited here. It used to run
            # inline, and since the janitor runs on the first pass after every
            # restart, the supervisor stopped ticking for as long as the janitor
            # took: over 20 minutes in production on 2026-10-20. Rooms already
            # polling carried on, but no new room was set up, no unarchived
            # room resumed and no failed setup was retried until it finished.
            # One run at a time: a run still going when the next is due is left
            # to finish, and the next starts on the first tick after it does.
            janitor_idle = janitor_task is None or janitor_task.done()
            if janitor_idle and datetime.utcnow() - last_cleanup_time > timedelta(hours=24):
                # Stamped before the work, not after. It used to be set at the
                # end, so any exception from the janitor skipped it and the next
                # 60 second tick re-ran the whole thing. A failure that repeats
                # turns into a retry loop against the largest tables in the
                # database.
                last_cleanup_time = datetime.utcnow()
                janitor_task = asyncio.create_task(run_janitor(loop))

        except Exception as e:
            logging.error(f"[SUPERVISOR] An unhandled error occurred: {e}", exc_info=True)

        await asyncio.sleep(SUPERVISOR_INTERVAL_SECONDS)

def _has_active_subscriber():
    """A room counts as watched only while someone has it unarchived (#347).

    Archived subscriptions are skipped by db_process_poll_data before it records
    anything, so polling a room whose every subscription is archived refreshed
    only room metadata (the player list, last_successful_poll) and stored no
    items, hints or counts. It cost a fetch per cycle for nothing the user sees,
    and production held about 1,900 of them. Archiving now pauses the room: the
    subscription and its history stay, and unarchiving puts the room back on
    the next supervisor tick. That is what the app's Archive action already
    promised ("Stop tracking updates but keep history").

    db_run_cleanup deliberately does not use this: an archived subscription
    still keeps its room from being collected.
    """
    return TrackedRoom.subscriptions.any(UserRoomSubscription.is_archived == False)


def db_get_active_rooms():
    """Rooms the supervisor should be running tasks for.

    The subscription filter is what stops a room nobody tracks from keeping
    itself alive. Polling stamps last_successful_poll, and that is the field
    db_run_cleanup reads to decide a room has gone unused long enough to
    delete, so an unwatched room that stayed active upstream refreshed its own
    liveness on every cycle and was never collected. Suspension did not catch
    it either: that needs 30 days of upstream silence, which a long-running
    async nobody tracks never provides. Production reached 1,651 such rooms.

    Safe against the window where a room exists without a subscription: both
    creation paths (rooms_routes.add_room, api_cheese.import_available_cheese_rooms)
    add the room and the subscription in one transaction, so no other session
    observes the gap. A room whose subscriptions are all archived is paused,
    not dropped: see _has_active_subscriber.

    Both the Archipelago and the Cheese task hang off this list, so an
    unwatched Cheese room stops costing a tracker fetch as well.
    """
    session = Session()
    try:
        return session.query(TrackedRoom).filter(
            TrackedRoom.is_complete == False,
            TrackedRoom.is_suspended == False,
            _has_active_subscriber()
        ).all()
    except Exception as e:
        logging.error(f"[SUPERVISOR_DB_ERROR] Failed to get active rooms: {e}", exc_info=True)
        session.rollback()
        return None
    finally:
        Session.remove()

# Rooms removed per transaction. Bounds both the lock footprint and the size of
# the IN list used to reach their history.
ROOM_CLEANUP_CHUNK = 100


def _delete_room_chunk(session, chunk):
    """Delete a block of orphaned rooms and their history in one transaction.

    Returns (rooms, items, hints). Raises on failure, leaving the caller to
    decide between rolling the block back and retrying it row by row.
    """
    chunk_ids = [r[0] for r in chunk]
    uuids = [r[1] for r in chunk]

    # notified_items and notified_hints key on the room UUID string with no
    # foreign key, so no cascade reaches them. Delete them here or they outlive
    # the room forever as rows no query can return.
    items = session.query(NotifiedItem).filter(
        NotifiedItem.room_id.in_(uuids)
    ).delete(synchronize_session=False)
    hints = session.query(NotifiedHint).filter(
        NotifiedHint.room_id.in_(uuids)
    ).delete(synchronize_session=False)

    # Bulk delete rather than session.delete per room. The only ORM cascade on
    # TrackedRoom is subscriptions, and these rooms have none by definition;
    # slot_item_counts cascades in the database. If one gains a subscriber
    # between the query and here, the foreign key refuses the delete rather than
    # quietly removing it.
    # The row count, not len(chunk): a room already gone by the time this runs
    # should not be reported as removed.
    rooms = session.query(TrackedRoom).filter(
        TrackedRoom.id.in_(chunk_ids)
    ).delete(synchronize_session=False)

    session.commit()
    return rooms, items, hints


def _delete_rooms_individually(session, chunk):
    """Retry a failed block one room at a time.

    Without this a single undeletable room costs the other 99 in its block, on
    every run, because the same block is selected again each day. Returns
    (rooms, items, hints, skipped).
    """
    rooms = items = hints = skipped = 0
    for room in chunk:
        try:
            r, i, h = _delete_room_chunk(session, [room])
        except IntegrityError as e:
            session.rollback()
            skipped += 1
            logging.error(
                "[JANITOR_DB_ERROR] Could not delete orphaned room %s (%s); "
                "skipping it.", room[1], e,
            )
            continue
        rooms += r
        items += i
        hints += h
    return rooms, items, hints, skipped


def db_run_cleanup():
    """Remove orphaned rooms and the history that keys on them.

    Guest accounts are not pruned here. This used to do it on a hardcoded 30 day
    window while retention_service did the same job on a configurable 90 day
    one, and because this runs first in the janitor it silently won: guests were
    removed 60 days earlier than every doc promised, and RETENTION_DAYS had no
    effect on them. purge_inactive_guest_accounts is the single owner now.

    Rooms are read as plain (id, uuid) tuples rather than ORM instances. The
    commit at the end of each chunk expires every instance still loaded, so
    reading .room_id on the next chunk issued a SELECT per room, and
    session.delete() on an expired instance issued another. Against the 1,651
    orphaned rooms in production that was thousands of round trips.
    """
    thirty_days_ago = datetime.utcnow() - timedelta(days=30)

    session = Session()
    try:
        orphaned_rooms = session.query(TrackedRoom.id, TrackedRoom.room_id).filter(
            TrackedRoom.subscriptions.any() == False,
            or_(
                TrackedRoom.last_successful_poll == None,
                TrackedRoom.last_successful_poll < thirty_days_ago
            )
        ).all()

        total_rooms = total_items = total_hints = skipped_rooms = 0
        for start in range(0, len(orphaned_rooms), ROOM_CLEANUP_CHUNK):
            chunk = orphaned_rooms[start:start + ROOM_CLEANUP_CHUNK]

            # Guarded per chunk, not once around the whole loop. It used to sit
            # outside, so a chunk that failed took every chunk after it with it,
            # and the selection is deterministic enough that the same chunk
            # failed again the next day. One bad room stopped the cleanup
            # permanently rather than costing itself.
            #
            # IntegrityError only, here and in the per-room retry. That is the
            # row-level fault this isolates: a foreign key the delete cannot get
            # past. A dropped connection or a lock timeout fails every chunk the
            # same way, and retrying each room would turn one failed run into a
            # log line per orphaned room. Anything else reaches the handler below
            # and stops the run once.
            #
            # A warning without a traceback, because the retry is expected to
            # recover. The per-room line and the summary are the signals to act
            # on, and a stuck room would otherwise raise an error-level trace
            # every day.
            try:
                rooms, items, hints = _delete_room_chunk(session, chunk)
            except IntegrityError as e:
                session.rollback()
                logging.warning(
                    "[JANITOR] Chunk of %s rooms hit a constraint (%s); retrying "
                    "them one at a time.", len(chunk), e,
                )
                rooms, items, hints, skipped = _delete_rooms_individually(session, chunk)
                skipped_rooms += skipped

            total_rooms += rooms
            total_items += items
            total_hints += hints

        if total_rooms:
            logging.info(
                "[JANITOR] Removed %s orphaned rooms, %s items and %s hints.",
                total_rooms, total_items, total_hints,
            )
        if skipped_rooms:
            # A number that does not move day to day is the signal that a room
            # needs looking at, without anyone having to read a stack trace.
            logging.warning(
                "[JANITOR] %s orphaned room(s) could not be deleted and were "
                "left in place.", skipped_rooms,
            )
    except Exception as e:
        logging.error(f"[JANITOR_DB_ERROR] Failed to remove orphaned rooms: {e}", exc_info=True)
        session.rollback()
    finally:
        Session.remove()


def trigger_immediate_room_poll(room_db_id, publish_to_redis=True):
    """
    Submits an immediate room poll event via Redis Pub/Sub if connected,
    or falls back to the in-process worker thread pool.
    """
    _global_setup_cooldowns.pop(room_db_id, None)

    # 1. Try publishing event to Redis queue if requested
    if publish_to_redis and publish_event('immediate_poll', {'room_db_id': room_db_id}):
        logging.info(f"[POLLER_TRIGGER] Published immediate_poll event to Redis for Room {room_db_id}.")
        return

    # 2. Fallback to in-process worker thread pool if Redis is unavailable or processing Redis event
    with _active_immediate_polls_lock:
        if room_db_id in _active_immediate_polls:
            logging.info(f"[POLLER_TRIGGER] Immediate poll already in progress for Room {room_db_id}. Skipping submit.")
            return
        _active_immediate_polls.add(room_db_id)

    def worker():
        loop = asyncio.new_event_loop()
        try:
            room_info = {
                'db_id': room_db_id,
                'room_uuid': None,
                'hostname': 'archipelago.gg'
            }
            state = db_read_room_poll_state(room_db_id)
            if state:
                room_info['hostname'] = state['hostname']
                room_info['room_uuid'] = state['room_uuid']
                
                is_setup = state.get('is_setup', False)
                is_missing_data = not state.get('tracker_id') or not state.get('game_checksums_json_str') or state.get('game_checksums_json_str') == '{}'
                is_missing_players = not state.get('cached_players_json_str') or state.get('cached_players_json_str') == '[]'
                has_total_locations = '"total_locations":' in (state.get('cached_players_json_str') or "")
                
                needs_setup = (not is_setup) or is_missing_data or is_missing_players or (not has_total_locations)
                
                if needs_setup:
                    logging.info(f"[POLLER_TRIGGER] Room {room_db_id} needs setup/repair (IsSetup: {is_setup}). Running immediate setup...")
                    loop.run_until_complete(run_room_setup(room_info, loop))
                else:
                    loop.run_until_complete(run_room_poll(room_info, loop))
        except Exception as e:
            logging.error(f"[POLLER_TRIGGER] Failed to run immediate poll/setup for room {room_db_id}: {e}", exc_info=True)
        finally:
            with _active_immediate_polls_lock:
                _active_immediate_polls.discard(room_db_id)
            try:
                loop.run_until_complete(close_aiohttp_session())
            except Exception as e:
                logging.error(f"[POLLER_TRIGGER] Failed to close aiohttp session: {e}", exc_info=True)
            loop.close()

    _immediate_poll_executor.submit(worker)

async def immediate_poll_checker(app, loop):
    """
    Subscribes to Redis 'immediate_poll' channel for instant event handling.
    Falls back to periodic database check if Redis is disabled.
    """
    redis_client = get_redis_client()
    if redis_client:
        try:
            pubsub = redis_client.pubsub()
            pubsub.subscribe('immediate_poll')
            logging.info("[POLLER] Subscribed to Redis 'immediate_poll' channel.")
            
            while True:
                message = await loop.run_in_executor(None, pubsub.get_message, True, 1.0)
                if message and message['type'] == 'message':
                    try:
                        data = json.loads(message['data'])
                        room_db_id = data.get('room_db_id')
                        if room_db_id:
                            logging.info(f"[POLLER_EVENT] Received immediate_poll event from Redis for Room {room_db_id}.")
                            trigger_immediate_room_poll(room_db_id, publish_to_redis=False)
                    except Exception as ex:
                        logging.error(f"[POLLER_EVENT_ERROR] Failed parsing Redis message: {ex}")
                await asyncio.sleep(0.1)
        except Exception as e:
            logging.error(f"[POLLER_REDIS_ERROR] Redis pubsub loop error: {e}. Falling back to DB poll mode.")

    # Fallback to periodic DB check (10-second interval to eliminate DB load)
    while True:
        try:
            def check_and_get_rooms():
                session = Session()
                try:
                    rooms = session.query(TrackedRoom).filter(
                        TrackedRoom.needs_immediate_poll == True
                    ).all()
                    room_ids = []
                    for r in rooms:
                        r.needs_immediate_poll = False
                        room_ids.append(r.id)
                    if room_ids:
                        session.commit()
                    return room_ids
                except Exception as e:
                    logging.error(f"[IMMEDIATE_POLL_CHECKER_DB_ERROR] Failed to query needs_immediate_poll: {e}", exc_info=True)
                    session.rollback()
                    return []
                finally:
                    Session.remove()

            room_ids = await loop.run_in_executor(None, check_and_get_rooms)
            for rid in room_ids:
                logging.info(f"[POLLER] Found needs_immediate_poll flag for Room {rid}. Triggering immediate poll.")
                trigger_immediate_room_poll(rid)
        except Exception as e:
            logging.error(f"[IMMEDIATE_POLL_CHECKER_ERROR] Exception in loop: {e}", exc_info=True)

        await asyncio.sleep(10)

def run_poller(app):
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    main_task = loop.create_task(poller_supervisor(app, loop))
    poll_check_task = loop.create_task(immediate_poll_checker(app, loop))
    try:
        loop.run_until_complete(main_task)
    except Exception as e:
        logging.critical(f"[POLLER_CRITICAL] asyncio.run() failed: {e}", exc_info=True)
    finally:
        # Cancel all pending tasks to avoid "no running event loop" errors on shutdown
        pending = asyncio.all_tasks(loop)
        for task in pending:
            task.cancel()
        
        if pending:
            # Give tasks a chance to finish cancelling
            loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))

        loop.run_until_complete(close_aiohttp_session())
        loop.close()

def db_check_stale_rooms():
    """
    Suspends rooms that have had NO activity (Items or Hints) for 30 days.
    Sets failed_poll_count to 0 to differentiate from connection errors.
    """
    session = Session()
    try:
        limit_date = datetime.utcnow() - timedelta(days=30)

        # Same subscription filter as db_get_active_rooms, and for the same
        # reason: suspending a room nobody polls achieves nothing, and every
        # room it does suspend joins the healing pool, which then fetches
        # room_status over HTTP for it every two hours (#345).
        #
        # Not relying on the janitor's ordering to keep these out. Today
        # db_run_cleanup runs first and deletes orphaned rooms before this can
        # see them, but that is a property of the call order in the supervisor
        # rather than an invariant, and it does not hold during the 30-day
        # drain after this ships, when the orphans are not yet old enough to
        # delete. Two queries per room per run, so it is worth not walking them.
        active_rooms = session.query(TrackedRoom).filter(
            TrackedRoom.is_complete == False,
            TrackedRoom.is_suspended == False,
            _has_active_subscriber()
        ).all()
        if not active_rooms:
            return

        # Rooms with any item or hint inside the window, in one range scan per
        # table over the timestamp index. This used to ask each room for its
        # latest item and latest hint, two queries per room, and no index
        # serves "latest row for this room" (the composite indexes lead with
        # room_id and then slot). In production that took over 20 minutes per
        # run. On 2026-10-20 it ran
        # inline in the supervisor loop after a restart, and new rooms went
        # unset-up for the whole run.
        recent_room_ids = {
            rid for (rid,) in session.query(NotifiedItem.room_id)
            .filter(NotifiedItem.timestamp >= limit_date).distinct()
        }
        recent_room_ids.update(
            rid for (rid,) in session.query(NotifiedHint.room_id)
            .filter(NotifiedHint.timestamp >= limit_date).distinct()
        )

        stale_count = 0
        for room in active_rooms:
            if room.room_id in recent_room_ids:
                continue

            # room.last_remote_activity counts as activity because history is
            # purgeable. With the default settings it cannot actually matter:
            # retention keeps 90 days and this window is 30, so any room active
            # inside the window still has the rows proving it. It matters if
            # RETENTION_DAYS is ever set below 30, where a purge would otherwise
            # read as silence and suspend a live room. Normalised to naive UTC
            # because it reaches us from more than one write path.
            remote = room.last_remote_activity
            if remote is not None:
                remote = remote.replace(tzinfo=None) if remote.tzinfo else remote
                if remote >= limit_date:
                    continue
            else:
                # A room with no activity on record at all is left alone, as
                # before: no history and no remote timestamp means we have never
                # seen it do anything, not that it has gone quiet. Only rooms
                # reaching this branch pay for the lookup, and it is a single
                # probe on the room_id index.
                has_history = (
                    session.query(NotifiedItem.id).filter_by(room_id=room.room_id).first() is not None
                    or session.query(NotifiedHint.id).filter_by(room_id=room.room_id).first() is not None
                )
                if not has_history:
                    continue

            room.is_suspended = True
            room.failed_poll_count = 0 # Distinct from Error Suspension (which is >= 60)
            stale_count += 1
            logging.info(f"[POLLER_STALE] Suspending Room {room.id} due to inactivity (no activity since {limit_date:%Y-%m-%d}; last remote activity: {room.last_remote_activity})")

        if stale_count > 0:
            session.commit()
            logging.info(f"[POLLER_STALE] Suspended {stale_count} stale rooms.")
            
    except Exception as e:
        logging.error(f"[POLLER_STALE_ERROR] Failed to check stale rooms: {e}", exc_info=True)
        session.rollback()
    finally:
        Session.remove()

def db_get_suspended_rooms_for_healing():
    """
    Retrieves rooms that are suspended and not complete, but either have no last_remote_activity,
    or last_remote_activity is within the past 30 days.

    Only rooms somebody has unarchived (#345, #347). Healing costs one HTTP
    request per room, and reviving an unwatched room changes nothing:
    db_get_active_rooms applies the same filter, so it would still never be polled. Nothing is
    lost by skipping them -- once a room gains a subscriber it matches this
    query again, and rooms_routes.add_room clears is_suspended on subscribe
    anyway.
    """
    session = Session()
    try:
        thirty_days_ago = datetime.utcnow() - timedelta(days=30)
        rooms = session.query(TrackedRoom).filter(
            TrackedRoom.is_suspended == True,
            TrackedRoom.is_complete == False,
            _has_active_subscriber(),
            or_(
                TrackedRoom.last_remote_activity == None,
                TrackedRoom.last_remote_activity > thirty_days_ago
            )
        ).all()
        # Return simple dictionaries to be safe outside database session
        return [
            {
                'id': r.id,
                'room_uuid': r.room_id,
                'hostname': r.hostname,
                'last_remote_activity': r.last_remote_activity
            }
            for r in rooms
        ]
    except Exception as e:
        logging.error(f"[HEALING_DB_ERROR] Failed to fetch suspended rooms: {e}")
        return []
    finally:
        Session.remove()

def db_revive_suspended_room(db_id, remote_activity):
    """
    Revives a suspended room and sets its last_remote_activity.
    """
    session = Session()
    try:
        room = session.query(TrackedRoom).filter_by(id=db_id).first()
        if room:
            room.is_suspended = False
            room.failed_poll_count = 0
            room.last_remote_activity = remote_activity
            session.commit()
            logging.info(f"[HEALING] Revived Room {db_id} (UUID: {room.room_id}) due to remote activity at {remote_activity}")
            return True
        return False
    except Exception as e:
        session.rollback()
        logging.error(f"[HEALING_DB_ERROR] Failed to revive room {db_id}: {e}")
        return False
    finally:
        Session.remove()

def db_update_suspended_room_activity(db_id, remote_activity):
    """
    Updates the last_remote_activity of a suspended room without reviving it.
    This is used to prevent future status requests for rooms whose activity is > 30 days.
    """
    session = Session()
    try:
        room = session.query(TrackedRoom).filter_by(id=db_id).first()
        if room:
            room.last_remote_activity = remote_activity
            session.commit()
            logging.info(f"[HEALING] Recorded remote activity {remote_activity} for suspended Room {db_id} (older than 30 days limit).")
            return True
        return False
    except Exception as e:
        session.rollback()
        logging.error(f"[HEALING_DB_ERROR] Failed to update room activity {db_id}: {e}")
        return False
    finally:
        Session.remove()

async def heal_suspended_rooms(loop):
    """
    Periodically queries and checks suspended rooms for new activity, reviving them if appropriate.
    """
    suspended_rooms = await loop.run_in_executor(None, db_get_suspended_rooms_for_healing)
    if not suspended_rooms:
        return

    logging.info(f"[HEALING] Checking {len(suspended_rooms)} suspended rooms for new activity...")
    thirty_days_ago = datetime.utcnow() - timedelta(days=30)
    session = get_aiohttp_session()

    for r in suspended_rooms:
        db_id = r['id']
        room_uuid = r['room_uuid']
        hostname = r['hostname']
        last_known = r['last_remote_activity']

        access = host_breaker.acquire(hostname)
        if access is None:
            continue

        outcome_recorded = False
        try:
            status_url = f"https://{hostname}/api/room_status/{room_uuid}"
            status_data, status_code = await fetch_json_with_status(
                status_url, session=session, timeout=GATEKEEPER_TIMEOUT_SECONDS
            )

            if status_code == 404:
                logging.warning(f"[HEALING] Room {db_id} (UUID: {room_uuid}) returned 404 from status endpoint. Skipping.")
                continue

            if _is_host_outage(status_code, status_data):
                host_breaker.record_failure(hostname, from_probe=(access == 'probe'))
                outcome_recorded = True
                continue

            if status_code != 200 or not isinstance(status_data, dict):
                continue

            host_breaker.record_success(hostname)
            outcome_recorded = True
        finally:
            if access == 'probe' and not outcome_recorded:
                host_breaker.release_probe(hostname)

        remote_activity_str = status_data.get('last_activity')
        if not remote_activity_str:
            continue

        try:
            dt_aware = parsedate_to_datetime(remote_activity_str)
            remote_activity = dt_aware.astimezone(timezone.utc).replace(tzinfo=None)
        except Exception as e:
            logging.warning(f"[HEALING_WARN] Failed to parse activity time for Room {db_id}: {e}")
            continue

        # Check if remote activity is in the past 30 days
        if remote_activity > thirty_days_ago:
            # Check if it has had new activity since our local database record
            if not last_known or remote_activity > last_known:
                await loop.run_in_executor(None, db_revive_suspended_room, db_id, remote_activity)
        else:
            # If remote activity is older than 30 days and local is None, we store it
            # so that we won't query the host API again (filtered out by the thirty_days_ago query constraint)
            if not last_known:
                await loop.run_in_executor(None, db_update_suspended_room_activity, db_id, remote_activity)

def compress_notifications(user_notifications, user_prefs, slot_prefs_map):
    """
    Combines notifications of the same type if the user has 'combine_notifications' enabled.
    """
    # 1. Check if we should combine
    # We use the user default, unless the specific slot involved overrides it. 
    # Since a batch might involve multiple slots, we'll stick to the Global Default 
    # or the default of the first tracked slot found in the batch to keep it simple.
    should_combine = user_prefs.combine_notifications_default
    remove_emojis = user_prefs.remove_emojis_default

    # Simple check: if NO notifications, return empty
    if not user_notifications: return []
    
    # --- SLAM GUARD ---
    item_notif_count = sum(1 for n in user_notifications if n.get('type', '').startswith('item_'))
    if item_notif_count >= 10:
        should_combine = True
    
    if not should_combine:
        return user_notifications

    # 2. Group by Type
    items = []
    hints = []
    finishes = []
    others = []

    for n in user_notifications:
        t = n.get('type', '')
        if t.startswith('item_'):
            items.append(n)
        elif t == 'hint':
            hints.append(n)
        elif t == 'player_finish':
            finishes.append(n)
        else:
            others.append(n)

    compressed = []
    compressed.extend(others) # Pass through unknown types

    # 3. Helper to squash
    def squash(notif_list, title_base):
        if not notif_list: return
        if len(notif_list) == 1:
            compressed.append(notif_list[0])
            return
        
        # We will grab the room alias from the first item
        first_title = notif_list[0]['title']
        room_suffix = ""
        if " - [" in first_title:
            room_suffix = first_title.split(" - [")[-1]
            room_suffix = " - [" + room_suffix

        item_strings = []
        for n in notif_list:
            if n.get('type') == 'hint':
                item_strings.append(n['body'])
            elif 'item_context' in n:
                ctx = n['item_context']
                # Format: "Item Name [Alias (Original)]"
                formatted = f"{ctx['item_name']} [{ctx['original']}]"
                item_strings.append(formatted)
            else:
                # Fallback to old parsing if context is missing (safety net)
                raw = n['title'].split(" - [")[0]
                clean = raw.replace("🏆 ", "").replace("✅ ", "").replace("💡 ", "").replace("💣 ", "").replace("📃 ", "")
                item_strings.append(clean)

        count = len(item_strings)
        
        # Show up to 5 items in the collapsed body text
        VISIBLE_LIMIT = 5 
        display_names = item_strings[:VISIBLE_LIMIT]
        remainder = count - VISIBLE_LIMIT
        
        body_str = ", ".join(display_names)
        if remainder > 0:
            body_str += f", and {remainder} others"
        
        final_title = f"{title_base} ({count}){room_suffix}"
        
        # If any item in the batch is progression/milestone, ensure the batch resolves to progression
        resolved_type = notif_list[0]['type']
        if any(n.get('type') in ('item_progression', 'item_milestone') for n in notif_list):
            resolved_type = 'item_progression'

        compressed.append({
            'title': final_title,
            'body': body_str,
            'type': resolved_type,
            'bundled_items': json.dumps(item_strings) 
        })

    t_items = "New Items" if remove_emojis else "📦 New Items"
    t_hints = "New Hints" if remove_emojis else "💡 New Hints"
    t_finish = "Finished" if remove_emojis else "🏁 Finished"

    squash(items, t_items)
    squash(hints, t_hints)
    squash(finishes, t_finish)

    return compressed