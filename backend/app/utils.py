import logging
import aiohttp
import os
import ssl
import certifi
from urllib.parse import urlparse
from datetime import timezone
from app import Session
from app import changelog
from app.models import TrackedRoom

CHEESE_USER_AGENT_BASE = 'ArchipelagoAlerts'
CHEESE_CONTACT = 'github.com/wrjones104'

def get_server_version(changelog_data=None):
    """Server version: APP_VERSION env override, else newest server changelog entry."""
    env_version = os.environ.get("APP_VERSION")
    if env_version:
        return env_version.lstrip("v")

    version = changelog.latest_version("server", changelog_data)
    if version:
        return version.lstrip("v")

    return changelog.FALLBACK_VERSION

def get_android_version(changelog_data=None):
    """Android app version: newest app changelog entry (single source of truth)."""
    version = changelog.latest_version("app", changelog_data)
    if version:
        return version.lstrip("v")

    return get_server_version(changelog_data)

def get_app_version():
    """Alias for server version used in Cheese User-Agent header."""
    return get_server_version()

def get_user_agent_string():
    """Returns the raw User-Agent string for use in any HTTP client."""
    version = get_app_version()
    return f'{CHEESE_USER_AGENT_BASE}/{version} (contact: {CHEESE_CONTACT})'

def get_cheese_headers():
    """Returns the full headers dict for Cheese Tracker."""
    return {
        'User-Agent': get_user_agent_string(),
        'Content-Type': 'application/json'
    }

from ipaddress import ip_address
import json

def _validate_ip(ip):
    """Checks if an IP address is safe to connect to."""
    if os.environ.get('FLASK_ENV', 'production') == 'development' and (ip.is_loopback or ip.is_private):
        return

    if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved or not ip.is_global:
        raise ValueError(f"Blocked request to forbidden IP: {ip}")
    if str(ip) == "169.254.169.254":
        raise ValueError("Blocked request to Cloud Metadata IP")

class SSRFProtectedResolver(aiohttp.DefaultResolver):
    async def resolve(self, host: str, port: int, family: int) -> list[dict]:
        addresses = await super().resolve(host, port, family)
        for addr in addresses:
            ip = ip_address(addr['host'])
            _validate_ip(ip)
        return addresses

class SSRFProtectedTCPConnector(aiohttp.TCPConnector):
    def __init__(self, *args, **kwargs):
        kwargs['resolver'] = SSRFProtectedResolver()
        super().__init__(*args, **kwargs)

    async def connect(self, req, traces, timeout):
        try:
            ip = ip_address(req.host)
            _validate_ip(ip)
        except ValueError as e:
            if "Blocked request" in str(e):
                raise
            pass

        return await super().connect(req, traces, timeout)


def extract_ap_room_id(url_string):
    if not url_string: return None
    try:
        parsed = urlparse(url_string)
        parts = parsed.path.strip('/').split('/')
        if len(parts) >= 2 and parts[0] == 'room':
            return parts[1]
    except Exception:
        pass
    return None

def get_web_base_url(hostname: str) -> str:
    """
    Returns the full web base URL (scheme + host [+ port]) for the given hostname.
    In development, if the hostname is a loopback/private address or contains a local host/port,
    it defaults to http:// instead of https://.
    """
    if not hostname:
        return "https://archipelago.gg"
        
    use_http = False
    if os.environ.get('FLASK_ENV', 'production') == 'development':
        host_only = hostname.split(':')[0]
        if host_only in ('localhost', '127.0.0.1', '10.0.2.2'):
            use_http = True
        else:
            import socket
            try:
                resolved_ip = socket.gethostbyname(host_only)
                from ipaddress import ip_address
                ip = ip_address(resolved_ip)
                if ip.is_private or ip.is_loopback:
                    use_http = True
            except Exception:
                pass

            if not use_http:
                if '.' not in host_only:
                    use_http = True
                elif host_only.endswith(('.local', '.lan', '.internal', '.test', '.example')):
                    use_http = True
                
    scheme = "http" if use_http else "https"
    return f"{scheme}://{hostname}"

async def verify_ap_server(hostname: str, room_id: str):
    """
    Verifies that the given Archipelago server URL is valid and reachable.
    It checks the status endpoint and performs a websocket handshake to verify it's an AP server.
    Raises ValueError with a user-friendly message if any step fails.
    """
    if not hostname or not room_id:
        raise ValueError("Hostname and room_id are required.")

    # Create a strict default SSL context pointing to certifi's bundle
    ssl_context = ssl.create_default_context(cafile=certifi.where())

    # Pass the customized bundle context down into your secure custom connector
    connector = SSRFProtectedTCPConnector(ssl=ssl_context)
    
    async with aiohttp.ClientSession(connector=connector, connector_owner=True) as session:
        # Step 1: Check room status endpoint
        base_url = get_web_base_url(hostname)
        status_url = f"{base_url}/api/room_status/{room_id}"

        try:
            # We enforce a strict timeout of 30 seconds, and payload size limit by reading raw bytes
            async with session.get(status_url, timeout=aiohttp.ClientTimeout(total=30)) as response:
                if response.status == 404:
                    raise ValueError(f"Room {room_id} not found on server {hostname}.")
                response.raise_for_status()

                # Limit read to 5MB to prevent DoS via memory exhaustion
                raw_data = bytearray()
                limit = 5 * 1024 * 1024
                while len(raw_data) < limit:
                    chunk = await response.content.read(65536)
                    if not chunk:
                        break
                    raw_data.extend(chunk)
                else:
                    raise ValueError("Server response is too large.")

                status_data = json.loads(raw_data)

                if not isinstance(status_data, dict):
                    raise ValueError("Unexpected response format from room status API.")

                port = status_data.get('last_port', '')
                ap_tracker_id = status_data.get('tracker')

                if not port:
                    raise ValueError("Could not find server port from room status.")
        except ValueError:
            raise
        except Exception as e:
            raise ValueError(f"Could not connect to the room to verify its status: {e}")

        # Step 2: Attempt WebSocket handshake
        clean_host = hostname.split(':')[0]
        uris_to_try = [
            f"wss://{clean_host}:{port}",
            f"ws://{clean_host}:{port}"
        ]

        parts = clean_host.split('.')
        base_domain = None
        if len(parts) > 2:
            base_domain = ".".join(parts[1:])
            uris_to_try.extend([
                f"wss://{base_domain}:{port}",
                f"ws://{base_domain}:{port}"
                ])

        ws_success = False
        successful_hostname = clean_host

        for uri in uris_to_try:
            if ws_success:
                break

            try:
                # 10-second timeout for websocket connection and read
                async with session.ws_connect(uri, timeout=10) as ws:
                    msg = await ws.receive(timeout=10)
                    if msg.type == aiohttp.WSMsgType.TEXT:
                        room_info_msg = json.loads(msg.data)
                        if isinstance(room_info_msg, list) and len(room_info_msg) > 0:
                            if room_info_msg[0].get('cmd') == 'RoomInfo':
                                ws_success = True
                                # Keep track of which hostname succeeded
                                if uri.startswith(f"wss://{base_domain}") or uri.startswith(f"ws://{base_domain}"):
                                    successful_hostname = base_domain
                                break
            except Exception as e:
                pass

        if not ws_success:
            raise ValueError("Failed to perform Archipelago server handshake. Ensure the server is running and accessible.")

        # Return relevant data to be used by the caller
        players_raw = status_data.get('players', [])
        player_list = [{'slot_id': i + 1, 'name': p[0], 'game': p[1]} for i, p in enumerate(players_raw)]
        total_slots = len(player_list)
        players_json = json.dumps(player_list)

        # Extract the correct address format
        final_address = f"{successful_hostname}:{port}"

        return {
            'hostname': hostname, 
            'room_id': room_id,
            'ap_tracker_id': ap_tracker_id,
            'cached_full_address': final_address,
            'cached_players_json': players_json,
            'cached_total_slots': total_slots
        }


def format_http_error(exc_obj):
    """Names the exception, since str() of a TimeoutError is empty."""
    msg = str(exc_obj)
    return f"{type(exc_obj).__name__}: {msg}" if msg else type(exc_obj).__name__


async def fetch_json_with_status(url, session=None, headers=None, timeout=60):
    """
    Fetches JSON and returns a tuple: (json_data, status_code).
    Used when the status code (e.g. 404) matters for logic. Never raises: a
    request that got no response is logged and returned as (None, 0). A 404 is
    not logged here because callers treat it as an answer.
    """
    should_close_session = False
    if not session:
        ssl_context = ssl.create_default_context(cafile=certifi.where())
        session = aiohttp.ClientSession(connector=SSRFProtectedTCPConnector(ssl=ssl_context), connector_owner=True)
        should_close_session = True
        
    json_data = None
    status_code = 0
    
    try:
        async with session.get(url, headers=headers, timeout=aiohttp.ClientTimeout(total=timeout)) as response:
            status_code = response.status
            if status_code == 200:
                try:
                    json_data = await response.json()
                except Exception as e:
                    logging.warning(f"[HTTP_ERROR] No usable JSON from {url} (HTTP 200): {format_http_error(e)}")
            elif status_code == 429:
                retry_after = response.headers.get("Retry-After", "unknown")
                logging.warning(f"[HTTP_429] Rate limited on {url}. Retry-After: {retry_after}")
            elif status_code != 404:
                logging.warning(f"[HTTP_ERROR] Failed to fetch {url}: status {status_code}")
    except Exception as e:
        logging.warning(f"[HTTP_ERROR] Failed to fetch {url}: {format_http_error(e)}")
    finally:
        if should_close_session:
            await session.close()
            
    return json_data, status_code

def db_suspend_room(db_id, reason="Unknown"):
    """
    Suspends a room in the database to stop polling.
    """
    session = Session()
    try:
        room = session.query(TrackedRoom).filter_by(id=db_id).first()
        if room and not room.is_suspended:
            room.is_suspended = True
            room.failed_poll_count = 0 
            logging.info(f"[SUSPEND] Room {db_id} suspended. Reason: {reason}")
            session.commit()
            return True
        return False
    except Exception as e:
        logging.error(f"[DB_ERROR] Failed to suspend room {db_id}: {e}")
        session.rollback()
        return False
    finally:
        Session.remove()
        
def is_snoozed(user_prefs, slot_prefs, now_utc, user_id, slot_id, context_label="item"):
    """
    Checks if a notification should be suppressed due to Global or Slot snooze.
    Handles timezone normalization (naive -> UTC aware).
    """
    # 1. Check Global Snooze
    global_snooze = user_prefs.global_snooze_until
    if global_snooze:
        # If DB returned naive time, force it to be UTC aware
        if global_snooze.tzinfo is None:
            global_snooze = global_snooze.replace(tzinfo=timezone.utc)
        
        if global_snooze > now_utc:
            logging.debug(f"[NOTIFY_SNOOZE] User {user_id} is globally snoozed. Suppressing {context_label}.")
            return True

    # 2. Check Slot Snooze
    if slot_prefs:
        slot_snooze = slot_prefs.snooze_until
        if slot_snooze:
            # If DB returned naive time, force it to be UTC aware
            if slot_snooze.tzinfo is None:
                slot_snooze = slot_snooze.replace(tzinfo=timezone.utc)

            if slot_snooze > now_utc:
                logging.debug(f"[NOTIFY_SNOOZE] User {user_id} has snoozed Slot {slot_id} ({context_label}).")
                return True
                
    return False


def generate_negative_id(namespace: str, name: str) -> int:
    """
    Generates a deterministic 64-bit signed integer ID from a namespace and name.
    The returned ID is always negative (less than 0) to avoid colliding with AP IDs.
    """
    import hashlib
    import struct
    key = f"{namespace}:{name}"
    h = hashlib.sha256(key.encode('utf-8')).digest()
    val = struct.unpack('!q', h[:8])[0]
    if val >= 0:
        val = -val - 1
    return val




# =============================================================================
# "FINISHED" SEMANTICS
# =============================================================================
#
# Archipelago only reports one completion signal directly: ClientStatus 30
# (CLIENT_GOAL). "All checks" is derived by comparing the slot's checks-done
# count from /api/tracker's player_checks_done against total_locations from
# /api/static_tracker's player_locations_total.
#
# Those two diverge only when the room has release disabled. With auto-release
# on, goaling routes every remaining location through register_location_checks,
# so both facts land together. Release-off rooms are the case this exists for.
#
# Note that another player collecting also registers checks against the source
# player's world, so "all checks" really means "no items remain to be sent from
# this world" rather than "this player personally checked everything".

VALID_FINISHED_DEFINITIONS = {'goal', 'all_checks', 'both', 'either'}

DEFAULT_FINISHED_DEFINITION = 'goal'


def evaluate_finished(is_goaled, has_all_checks, definition):
    """
    Single source of truth for whether a slot counts as "finished".

    has_all_checks may be None, meaning "we have never fetched check counts for
    this room". That is distinct from False ("fetched, and they still have
    locations out"), and every definition degrades to goal-only when it is
    unknown. Otherwise a room whose counts we have never seen -- an archived
    async that gets un-archived, or a host that does not serve
    player_checks_done -- would report every goaled slot as unfinished, which is
    the exact complaint this feature exists to fix, inverted.

    Unrecognized definitions (including None, and values written by a newer
    server than this process) fall back to 'goal' rather than raising -- a bad
    row must never be able to break a poll cycle.
    """
    if has_all_checks is None:
        return bool(is_goaled)

    if definition == 'all_checks':
        return bool(has_all_checks)
    if definition == 'both':
        return bool(is_goaled) and bool(has_all_checks)
    if definition == 'either':
        return bool(is_goaled) or bool(has_all_checks)
    return bool(is_goaled)


def resolve_finished_definition(user_prefs, slot_prefs):
    """
    Effective definition for one user/slot pair: slot override wins, then the
    user default, then 'goal'.
    """
    if slot_prefs is not None:
        slot_value = getattr(slot_prefs, 'finished_definition', None)
        if slot_value in VALID_FINISHED_DEFINITIONS:
            return slot_value

    if user_prefs is not None:
        user_value = getattr(user_prefs, 'finished_definition_default', None)
        if user_value in VALID_FINISHED_DEFINITIONS:
            return user_value

    return DEFAULT_FINISHED_DEFINITION


def serialize_cached_checks(counts):
    """
    Encodes {slot_id: checks_done_count} for TrackedRoom.cached_checks_json.

    Keys are sorted so the output is byte-stable for a given set of counts --
    the poller compares the serialized form against the stored one to decide
    whether to write at all, and an unstable encoding would defeat that.
    """
    import json as _json
    return _json.dumps({str(k): int(v) for k, v in sorted(counts.items())})


def parse_cached_checks(cached_checks_json):
    """
    Decodes TrackedRoom.cached_checks_json into {slot_id: checks_done_count}.

    JSON object keys are strings, so they are coerced back to ints here to match
    the slot_id types used everywhere else. Bad or missing data yields {} rather
    than raising -- callers treat an absent count as 0.
    """
    if not cached_checks_json:
        return {}

    try:
        import json as _json
        raw = _json.loads(cached_checks_json)
    except (ValueError, TypeError):
        return {}

    if not isinstance(raw, dict):
        return {}

    counts = {}
    for key, value in raw.items():
        try:
            counts[int(key)] = int(value)
        except (TypeError, ValueError):
            continue
    return counts


def serialize_index_watermarks(watermarks):
    """
    Encodes {slot_id: highest item_index processed} for
    TrackedRoom.item_index_watermark_json. Same encoding as cached_checks, and
    byte-stable for the same reason: the poller only writes when it changes.
    """
    return serialize_cached_checks(watermarks)


def parse_index_watermarks(item_index_watermark_json):
    """
    Decodes TrackedRoom.item_index_watermark_json into {slot_id: highest index}.

    This is the dedup floor that has to outlive the retention purge. The
    Archipelago feed replays every item a slot has ever received, re-enumerated
    from zero every poll, so an index whose notified_items row was purged is
    otherwise indistinguishable from one the slot has never received: it gets
    re-inserted, re-notified, and counted into SlotItemCount a second time.
    Anything derived from notified_items cannot serve as the floor, because
    those are the rows retention deletes.

    Bad or missing data yields {}, which means "no floor" and falls back to the
    history set. That is the pre-retention behaviour, so a room that somehow has
    no watermark is no worse off than before.
    """
    return parse_cached_checks(item_index_watermark_json)


def room_checksums(raw):
    """The checksum values in a room's game_checksums_json, or None if unreadable.

    None rather than an empty list, so a caller can tell a room with no games yet
    from one whose data is broken. The column is written from Archipelago's
    datapackage_checksums, a map of game name to checksum string, so anything
    else counts as broken. A null or empty value is the dangerous case: it can
    never match a cached datapackage, so it would hold its room in the setup
    retry loop forever without looking like bad data.

    Lives here rather than in the poller because retention_service needs it too,
    to decide which cached datapackages no room references any more (#528), and
    the poller already imports retention_service.
    """
    try:
        parsed = json.loads(raw or '{}')
    except (ValueError, TypeError, RecursionError):
        return None
    if not isinstance(parsed, dict):
        return None
    values = list(parsed.values())
    if not all(isinstance(value, str) and value.strip() for value in values):
        return None
    return values


# --- Slot track modes -------------------------------------------------------
#
# A tracked slot answers two independent questions: "should this slot send me
# alerts?" (the row existing at all) and "is this slot mine on Cheese Tracker?"
# (track_mode). Splitting them lets a user watch a slot someone else owns --
# shared slots, async hosts, and auto-released slots in a ghosted async.
#
# TRACK_MODE_PLAY is the default and reproduces the historical behavior: the
# slot is claimed on Cheese and kept in sync with it. TRACK_MODE_WATCH is
# alerts-only: never pushed to Cheese, and never unclaimed by the poller.

TRACK_MODE_PLAY = 'play'
TRACK_MODE_WATCH = 'watch'

VALID_TRACK_MODES = {TRACK_MODE_PLAY, TRACK_MODE_WATCH}

DEFAULT_TRACK_MODE = TRACK_MODE_PLAY


def normalize_track_mode(value):
    """Coerces any stored/wire value to a valid mode, defaulting to 'play'."""
    if isinstance(value, str) and value in VALID_TRACK_MODES:
        return value
    return DEFAULT_TRACK_MODE


# --- Cheese link state ------------------------------------------------------
#
# Which rooms are in a user's library is the app's decision, not Cheese
# Tracker's. `UserRoomSubscription.cheese_link` records what the user asked us
# to do with one room, and it is the only thing that authorises a write to
# Cheese on that room's behalf:
#
#   CHEESE_LINK_NONE   -- private to the app. Never pushed to Cheese, never
#                         reconciled against a tracker, never touched by a sync.
#   CHEESE_LINK_LINKED -- mirrored to Cheese. Pushed when it has no tracker yet,
#                         and its slot claims are reconciled on every sync.
#
# Nothing here ever removes a room. A linked room that stops appearing on the
# user's Cheese dashboard is stamped with `cheese_unlisted_at` and shown as such
# in the app; deciding what to do about it belongs to the user. See #323.

CHEESE_LINK_NONE = 'none'
CHEESE_LINK_LINKED = 'linked'

VALID_CHEESE_LINKS = {CHEESE_LINK_NONE, CHEESE_LINK_LINKED}

DEFAULT_CHEESE_LINK = CHEESE_LINK_NONE


def normalize_cheese_link(value):
    """Coerces any stored/wire value to a valid link state, defaulting to 'none'."""
    if isinstance(value, str) and value in VALID_CHEESE_LINKS:
        return value
    return DEFAULT_CHEESE_LINK
