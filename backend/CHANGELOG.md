<!-- GENERATED FILE — do not edit by hand.
     Source of truth: backend/app/data/changelog.json
     Regenerate with: python scripts/generate_changelog.py -->

# Backend Server Changelog

All notable changes to the **Backend Server** are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

> This file is generated from `backend/app/data/changelog.json`.

## [1.19.2] - 2026-12-28

_Steadier During Outages_

> **GitHub Release Copy-Paste:**
> ```markdown
> ### Fixed
> - Room polls are limited per host instead of by one shared limit, so a hanging host no longer delays rooms elsewhere. PR #546.
> - After 5 failures in a row, a host is paused for 60 to 300 seconds and then retried with a single request. PR #546.
> - A poll stops when `/api/room_status` fails instead of going on to `/api/tracker`. PR #546.
> - Outages during room setup no longer count toward suspending the room. PR #546.
>
> ### Changed
> - Timeouts, network errors, bad JSON and rate limits from room hosts are now logged. PR #546.
>
> ### Compatibility
> - iOS and Android: no API, database or push changes. A room still being set up on an unreachable host stays `active` instead of becoming `suspended_stale`.
> ```

### Fixed
- **One Host's Outage Stays Contained**: Each host has its own polling limit, and a host that keeps failing is given a break. PR #546.
- **New Rooms Wait Out an Outage**: Setup failures caused by a host outage no longer count toward suspending a room. PR #546.

---

## [1.19.1] - 2026-12-09

_Logout and Milestone Fixes_

> **GitHub Release Copy-Paste:**
> ```markdown
> ### Fixed
> - `POST /auth/logout`, the path both apps call, revokes the token; it answered 404, so tokens outlived logout (#519). `/logout` is unchanged. PR #536.
> - Single create and `PUT` of a milestone group run `mark_already_satisfied`, so a group the slot already meets no longer fires a stale push; the reply carries `is_triggered` (#521). PR #536.
> - The Cheese claim-conflict push is built and sent per platform on its own Firebase app, so iOS devices receive it (#520). PR #536.
>
> ### Changed
> - The landing page server-renders its stats and What's New cards. Stats cover the 90-day retention window and refresh in the background; `/api/public/stats` adds `window_days`. PR #539.
> - Migration `c7a2e5b48f16` drops the redundant `ix_datapackage_cache_checksum` index `CONCURRENTLY`; `_checksum_entity_uc` serves those lookups (#534). PR #535.
>
> ### Compatibility
> - iOS: additive. `/auth/logout` returns 200, a group created onto items already held returns `is_triggered: true`, and iOS devices start getting the `conflict` push. `iOS_DEVELOPER_GUIDE.md` is updated.
> - Android: no impact. `MIN_APP_VERSION` unchanged.
> ```

### Changed
- **Faster Home Page**: Home page stats load with the page and cover the last 90 days. PR #539.

### Fixed
- **Logging Out Ends the Session**: Logout revokes the sign-in on the server instead of only clearing it on the phone. PR #536.
- **No Stale Milestone Alerts**: Creating or editing a group the slot already meets no longer fires a "milestone reached" alert later. PR #536.
- **Claim Alerts Reach iPhones**: The Cheese Tracker claim-conflict alert is sent to iOS devices too. PR #536.

---

## [1.19.0] - 2026-11-03

_Old Game Data Clears Out_

> **GitHub Release Copy-Paste:**
> ```markdown
> ### Added
> - The retention janitor now evicts cached datapackages no tracked room references, the last step of its daily run (#528). `datapackage_cache` had no bound at all: both existing deletes in the poller are re-download triggers, and the orphaned-room cleanup never removed the datapackages only those rooms used. Production reached 15M rows and 4.6 GB, 40% of the database. PR #529.
> - `purge_backlog.py` gained a step 5 for the same sweep, after the orphaned-room cleanup, and its dry run reports the counts. Run it to clear the existing backlog rather than waiting out the 500-checksum nightly cap. PR #529.
>
> ### Changed
> - `run_room_setup` records a room's checksums before it reads the cache, so a sweep running alongside it cannot delete a datapackage that setup found already cached and will therefore never download. PR #529.
> - Setup verifies its datapackages are still cached before marking a room `is_setup`. That check previously ran only after a download error. PR #529.
>
> ### Fixed
> - A room whose `game_checksums_json` is partly unreadable keeps its valid checksums. They were being evicted with nothing able to restore them, because every repair path reads the same column and skips the room. PR #529.
> - An interrupted sweep reports the batches that committed instead of zero, so the operator drain no longer reads a lock timeout as “nothing left to do”. PR #529.
>
> ### Internal
> - `room_checksums` moved from `poller.py` to `utils.py`; the poller re-exports it.
> - Listing cached checksums uses a loose index scan rather than `SELECT DISTINCT` over 15M index entries (the pattern #439 added for game names).
> - Test teardown disposes the engine before unlinking its SQLite file, which only corrupted on Linux (#530).
>
> ### Compatibility
> - No migration, no route or response-shape change. One build of every game is kept even when no room plays it, so `GET /games`, `GET /games/<game>/items` and the roomless item-group fallback return exactly what they did before: no impact on the Android app or the third-party iOS client.
> - Deleting rows does not return disk to the operating system. After deploying, drain the backlog with `docker compose exec api python purge_backlog.py`, then `pg_repack -t datapackage_cache` in a quiet window.
> ```

### Added
- **Old Game Data Clears Out**: Cached game data no room needs is removed daily. One copy of every game is kept, so game and item lists are unchanged. PR #529.

### Fixed
- **Room Setup Checks Its Game Data**: Setup now confirms a room's game data is there before it finishes, instead of leaving item names as numbers. PR #529.

---

## [1.18.0] - 2026-10-27

_Notifications Bring Their Hints_

> **GitHub Release Copy-Paste:**
> ```markdown
> ### Added
> - Push payload v2: item and hint pushes carry the room's hint changes plus every item since the user's last carried push, including items from polls that sent no push (#416). PR #504.
> - Per-user cursors `user_tracked_slots.push_item_cursor` and `user_room_subscriptions.push_hint_cursor` (migration `e4b9c2d7f8a1`) mark where each user's next payload starts. PR #504.
>
> ### Changed
> - `/history/sync` rows are built in `services/history_rows.py`, shared with the push payload so both send identical rows. PR #504.
> - `[PUSH_PAYLOAD]` withheld reasons are now `mixed_batch`, `too_large`, `no_subscription`, `cursor_error` and `build_error`; `hints_changed` is gone because hints now ride along. PR #504.
>
> ### Internal
> - Backend tests can no longer bind to a developer's real database: `backend/tests/__init__.py` forces SQLite, and a test checks every module. PR #504.
>
> ### Compatibility
> - Additive migration (runs on boot); no API removed. Installed apps ignore the payload; the next app release reads it. The payload is now `v: 2`, and no released app reads v1.
> ```

### Added
- **Notifications Bring Their Hints**: Notifications carry new hints and items that arrived without a notification, ready for the next app update. PR #504.

---

## [1.17.0] - 2026-10-25

_Big Releases Get Through_

> **GitHub Release Copy-Paste:**
> ```markdown
> ### Added
> - Item pushes carry a compact `history` field: the poll's new items plus each slot's previous newest id, so an app can store them without calling `/history/sync` (#416). PR #500.
> - `devices.data_only_push` (migration `d8e3f1a6b2c4`): `POST /devices` records `data_only_push: true`, and those Android devices get data-only pushes (#501). PR #502.
> - A `[PUSH_PAYLOAD]` poller log line per item push: items carried, or withheld and why. PR #502.
>
> ### Changed
> - Every push is built in `services/push_message.py`. `DATA_ONLY_PUSH=0` in `backend/.env` sends every device the notification message again. PR #502.
>
> ### Fixed
> - Combined pushes of about 130+ items exceeded FCM's 4 KB limit and were dropped; the bundle list is now trimmed to fit, and every refused send is logged (#499). PR #502.
>
> ### Compatibility
> - Additive migration (runs on boot); no API removed. Installed apps ignore the new fields and keep today's pushes; the next app release uses them.
> ```

### Added
- **Ready for Snooze Everywhere**: Notifications can carry their new items, and phones can ask for notifications they draw themselves; the next app update uses both. PRs #500, #502.

### Fixed
- **Big Releases Get Through**: Notifications for roughly 130 or more items were refused and never arrived; the item list is now shortened to fit. PR #502.

---

## [1.16.2] - 2026-10-21

_No Pause After Restarts_

> **GitHub Release Copy-Paste:**
> ```markdown
> ### Fixed
> - The poller no longer runs the SlotItemCount reconciliation before its first pass. Its gate matched 2.46M legacy rows that nothing removes, so every restart spent 2–5 minutes with no polls or pushes (#486). PR #490.
>
> ### Changed
> - `reconcile_slot_item_counts` is now a manual tool; its docstring gives the command.
>
> ### Compatibility
> - No migration, no API change. Server-only; the app is unaffected.
> ```

### Fixed
- **No Pause After Restarts**: Polling and notifications no longer pause for 2–5 minutes after every server restart. PR #490.

---

## [1.16.1] - 2026-10-20

_New Rooms Show Up Right Away_

> **GitHub Release Copy-Paste:**
> ```markdown
> ### Fixed
> - The daily janitor now runs as a background task, so the poller supervisor keeps ticking while it works. Rooms added right after a restart are set up within a minute instead of waiting out the janitor (20+ minutes in production on 2026-10-20). PR #487.
>
> ### Changed
> - The stale-room check finds recently active rooms in one range scan per table instead of two queries per room. Which rooms get suspended is unchanged. PR #487.
>
> ### Compatibility
> - No migration, no API change. Server-only; the app is unaffected.
> ```

### Fixed
- **New Rooms Show Up Right Away**: Rooms added soon after a server restart no longer sit at 0 slots while the daily cleanup runs. PR #487.

---

## [1.16.0] - 2026-10-19

_Ignore Rules That Catch Up_

> **GitHub Release Copy-Paste:**
> ```markdown
> ### Added
> - `GET /history/filter-flags` returns `{ignored_ids, whitelisted_ids}`: the user's received items that their current ignore and whitelist rules match, so the app can re-flag items cached before a rule change. Refs #464, PR #472.
>
> ### Fixed
> - `GET /rooms/<id>/players` also lists tracked slots missing from the room's cached player list (as `Player N`), so saving Manage Slots no longer untracks them. Closes #457, PR #475.
>
> ### Compatibility
> - No migration. Additive and server-first: released apps never call the new route, and the extra player rows appear only when a room's cache is incomplete. The next app release (PR #473) uses filter-flags.
> ```

### Added
- **Ignore Rules That Catch Up**: The server lists which received items your ignore and whitelist rules match now; the app uses it from its next release. Refs #464.

### Fixed
- **Manage Slots Keeps Every Slot**: Saving Manage Slots no longer untracks slots missing from the room's cached player list. Closes #457.

---

## [1.15.1] - 2026-10-19

_Lighter Room Checks_

> **GitHub Release Copy-Paste:**
> ```markdown
> ### Changed
> - `GET /users/me/tracked-slots` sends an ETag (a hash of the body) with `Cache-Control: private, no-cache`, and answers `304 Not Modified` with no body when `If-None-Match` matches. The weak ETag nginx sends after gzip matches too. Refs #417, PR #466.
>
> ### Compatibility
> - No migration. Additive and server-first: released apps send no `If-None-Match` and keep getting 200s. The next app release (PR #467) adds the HTTP cache that uses it.
> ```

### Changed
- **Lighter Room Checks**: The tracked-slots list answers "not modified" when the app already has the latest; the app uses it from its next release. Refs #417.

---

## [1.15.0] - 2026-10-13

_Milestones in One Request_

> **GitHub Release Copy-Paste:**
> ```markdown
> ### Added
> - `GET /users/me/threshold-groups`: every tracked slot's milestone groups and progress in one response, in the same group shape as the per-slot route; slots with no groups are listed as `[]`. Refs #418, PR #461.
>
> ### Changed
> - Milestone progress loads each game's datapackage item map once per request, and each slot's progress runs in a savepoint, so one failing slot cannot blank the progress of the slots after it.
> - The per-slot `threshold-groups` route returns groups ordered by id.
>
> ### Compatibility
> - No migration. Additive and server-first: no released app calls the new route yet. The next app release (PR #462) uses it and falls back to per-slot calls on a 404.
> ```

### Changed
- **Milestones in One Request**: A new endpoint returns all your tracked slots' milestone groups in one request; the app switches to it in its next release. Refs #418.

---

## [1.14.5] - 2026-10-06

_Faster Game Pickers_

> **GitHub Release Copy-Paste:**
> ```markdown
> ### Changed
> - `GET /games` walks the game index with a recursive CTE instead of `SELECT DISTINCT` (14.8 s on prod), caches the list for 5 minutes, and requires sign-in. Closes #439, PR #443.
> - The Cheese sync on app open no longer fetches trackers for archived rooms; they stay linked and return on unarchive. Closes #400, PR #444.
> - `GET /config` reads `min_app_version` from the optional `MIN_APP_VERSION` env var (default 9), and the deploy-order rule is written into `LLM.md`. Refs #343, PR #445.
>
> ### Compatibility
> - No migration. Safe server-first: every app version that calls `GET /games` already sends its sign-in token, and `min_app_version` stays 9 until `MIN_APP_VERSION` is set.
> ```

### Changed
- **Faster Game Pickers**: The game list loads at once instead of scanning the whole cache, and now needs you to be signed in. Closes #439.
- **Quicker Cheese Sync**: The sync on app open no longer fetches trackers for archived rooms; unarchiving brings them back. Closes #400.

---

## [1.14.4] - 2026-10-06

_Archived Rooms Rest_

> **GitHub Release Copy-Paste:**
> ```markdown
> ### Changed
> - Rooms whose every subscription is archived are no longer polled, stale-checked or healed; cleanup still keeps them. Closes #347, PR #431.
> - `GET /games/<game>/items` and `.../items/<item>/groups` match the game name exactly. The `lower(game)` fallback full-scanned `datapackage_cache` on a miss (~34 s on prod). Closes #407, PR #433.
> - Deleted the unused service copies of poller code (`services/datapackage_service.py`, `compress_notifications`, `evaluate_threshold_groups`). Closes #388 and #406, PR #436.
>
> ### Fixed
> - `POST /history/sync` no longer gives a cursorless room "now" when other rooms' hints fill the 100-hint batch. Closes #421, PR #434.
> - The poller and the test push prune a device only on FCM `UnregisteredError`, not any 404; other 404s are logged as a config error. Closes #389, PR #435.
> - `push_new_room_to_cheese` re-checks the link before its title/room_link PUT. A push that may not write records no tracker id, so healing or a relink retries it. Closes #409, PR #437.
>
> ### Compatibility
> - No migration. Safe for every app version: the history-sync change leaves out a key that every app already treats as "keep the cursor I sent".
> - The prod nginx config is now in the repo under `deploy/nginx/` (#410, PR #430).
> ```

### Changed
- **Archived Rooms Rest**: A room everyone has archived is no longer polled, and unarchiving it resumes updates. Closes #347.
- **Faster Game Lookups**: Looking up items for a game the server has not cached answers at once instead of scanning the whole cache. Closes #407.

### Fixed
- **No Missing Hints**: A room's hints are no longer skipped on a first sync when another room's older hints fill the batch. Closes #421.
- **Unlinking From Cheese Sticks**: A new room's Cheese update is skipped if you unlink or delete it first, and an interrupted one is retried later. Closes #409.
- **Devices Kept on Firebase Errors**: A Firebase setup error no longer removes registered devices; only tokens Firebase has retired are dropped. Closes #389.

---

## [1.14.3] - 2026-10-02

_Faster Item Groups, Lighter Syncs_

> **Discord Copy-Paste:**
> ```markdown
> **Server 1.14.3 is live** 🔧
>
> • **Item groups load fast:** tapping an item in History no longer waits several seconds for its groups.
> • **Less mobile data:** background syncs download much less, so the app is lighter on your data plan.
> • **Re-linked rooms reappear on Cheese:** linking a room again un-hides its tracker on your Cheese dashboard.
>
> No app update needed.
> ```

> **GitHub Release Copy-Paste:**
> ```markdown
> ### Changed
> - The item-group and autocomplete routes no longer run the datapackage-cache self-heal on every request; the poller already heals by checksum every 15 minutes. Server half of #401, PR #405.
> - `GET /users/me/tracked-slots` no longer returns `players`, each room's full player list. No app version read it, and it made this the largest egress source (~152 KB per call). Closes #412, PR #413.
>
> ### Fixed
> - Linking a room again clears the Cheese dashboard hide its earlier delete set. Trackers the user pinned are left alone. Closes #403, PR #408.
>
> ### Compatibility
> - No migration. The removed `players` field is safe for every app version, since none reads it.
> ```

### Changed
- **Item Groups Load Fast**: Item-group and autocomplete lookups skip a slow cache check they ran on every request. Server half of #401.
- **Less Mobile Data**: Room syncs no longer carry every room's full player list, which the app never used. Closes #412.

### Fixed
- **Re-Linked Rooms Reappear on Cheese**: Linking a deleted room again un-hides its Cheese tracker, and leaves trackers you pinned alone. Closes #403.

---

## [1.14.2] - 2026-10-02

_Deleting a Room Leaves Cheese Alone_

> **GitHub Release Copy-Paste:**
> ```markdown
> ### Fixed
> - `DELETE /rooms/<id>` hides the tracker on the user's Cheese dashboard only when the subscription is linked. An unlinked room is deleted without writing to Cheese, per the #323 rule. PR #402.
> - Deleting a room with a `cheese_tracker_id` records a `CheeseDismissedTracker`, linked or not, so the suggestions banner does not offer it back. This also covers a linked delete whose hide request fails. Importing the tracker later clears the dismissal. PR #402.
>
> ### Known
> - Re-adding a deleted linked room leaves its tracker hidden on Cheese. Tracked in #403.
>
> ### Compatibility
> - No migration, no new settings, no API changes. Deployed on 2026-10-02 ahead of this entry; the entry brings the version label in line.
> ```

### Fixed
- **Unlinked Rooms Stay on Cheese**: Deleting a room you unlinked no longer hides its tracker on your Cheese dashboard. PR #402.
- **Deleted Rooms Stay Dismissed**: A room you delete is not offered straight back by the Cheese banner, even if Cheese did not hear about the delete. PR #402.

---

## [1.14.1] - 2026-09-30

_Pushes That Survive a Phone Transfer_

> **GitHub Release Copy-Paste:**
> ```markdown
> ### Changed
> - Milestone pushes carry `item_context`, so a combined notification reads "Boss Keys [Alice], Boss Keys [Bob]". Refs #337 (part 1; the Activity-tab half is still open).
> - `POST /users/me/test-notification` sends through each device's own Firebase app, prunes unregistered tokens, and returns `sent`, `failed` and `removed`. Part of #364.
> - `POST /integrations/cheese/available/import` returns `relinked` for rooms the user already had that are now linked. Server half of #359.
> - Device prunes are logged per user and device, so a missing-notifications report can be traced.
>
> ### Fixed
> - `POST /devices` removes any other row holding the token before storing it, so a token can move to a new device ID on the same account. Closes #365.
> - `POST /devices` dry-runs the token against FCM and answers `410 fcm_token_unregistered` for a retired one. Capped at 3 s on a 4-slot pool; any other outcome stores the token as before. Server half of #364.
> - A Cheese claim or release is recorded in `cheese_pending_pushes` before it is sent, so a poll mid-push no longer demotes the slot. Closes #367. A narrower window after the push lands is tracked in #390.
>
> ### Compatibility
> - No migration, no new settings, no API removals. App 1.12.0 behaves as before; `relinked` and the 410 are used by app 1.13.0.
> - Test-only: `test_guest_upgrade` imports the app one way, and a new guard test keeps it that way. Closes #375.
> ```

### Changed
- **Milestones Name Their Slot**: Combined notifications list each milestone with its slot, like "Boss Keys [Alice]". Part of #337.
- **Test Push Cleans Up**: A test push removes devices that can no longer receive anything and reports how many it reached. Part of #364.

### Fixed
- **Push Tokens Move With the Phone**: A phone transfer on the same account no longer leaves the new device unable to register. Closes #365.
- **Dead Push Tokens Refused**: The server turns away a push token Firebase has retired, so the app can fetch a fresh one. Server half of #364.
- **Claims In Flight Stay Claimed**: A poll that lands while a claim is being sent to Cheese no longer releases the slot. Closes #367.
- **Import Counts Linked Rooms**: Importing a tracker for a room you already have now reports the room as linked. Server half of #359.

---

## [1.14.0] - 2026-09-21

_Cheese Claims That Stick_

> **GitHub Release Copy-Paste:**
> ```markdown
> ### Added
> - Failed Cheese claim and release pushes (timeout, 5xx, 429) are stored in `cheese_pending_pushes` and retried after the next sync, up to 5 attempts; the sync no longer demotes a slot whose claim is pending. Rows older than 7 days are purged by the janitor. Closes #304.
>
> ### Fixed
> - A pending room no longer re-points a room another tracker owns; its users join unlinked. Closes #350.
> - The ordinary pending-room merge keeps the importing user's Cheese link. Closes #362.
>
> ### Compatibility
> - Migration `c5d82a4f1e90` (additive) runs on boot. No API changes. A claim still in flight can still be demoted (#367).
> ```

### Added
- **Failed Cheese Pushes Retry**: Claims and releases that time out or hit a Cheese error are retried on the next poll, and the slot is not demoted meanwhile. Closes #304.

### Fixed
- **An Owned Room Kept Its Tracker**: Importing a tracker for a room another tracker already covers joins you to that room unlinked, and the room keeps its tracker. Closes #350.
- **Merged Rooms Keep Your Link**: When a pending room merges into its real room, your Cheese link survives the merge. Closes #362.

---

## [1.13.2] - 2026-09-15

_Deleted Trackers Let Go_

> **GitHub Release Copy-Paste:**
> ```markdown
> ### Changed
> - The batch cache check warns with the unresolved checksum count, a sample, and the rooms held in the setup retry loop, and names rooms whose `game_checksums_json` is not a map of non-empty strings. Closes #336.
>
> ### Fixed
> - A tracker deleted on Cheese stayed linked to its room and blocked its replacement. The Cheese poll now unlinks after two consecutive 404s carrying Cheese's `x-ct-settings` header: it clears `cheese_tracker_id` and the cached payload and sets linked subscriptions to `cheese_link = none`. Unlinks are capped at 10 per hour. Closes #352.
> - A Cheese poll task kept polling its original tracker id after its room was re-pointed. The supervisor now restarts it.
>
> ### Compatibility
> - No migrations or API changes. In the app, importing the replacement for a room the user already has reads "Added 0 rooms" until #359 ships.
> ```

### Changed
- **The Cache Check Speaks Up**: Warns when checksums cannot be resolved, with a sample and the rooms held back, and names rooms with unreadable checksum data. Closes #336.

### Fixed
- **A Deleted Cheese Tracker Kept Its Room**: Rooms unlink from a tracker Cheese confirms is gone, so its replacement imports instead of being refused. Closes #352.
- **Poller Stuck On A Replaced Tracker**: A Cheese poll task restarts when its room changes tracker, instead of polling the old id until the poller restarts.

---

## [1.13.1] - 2026-09-14

_Right Tracker, Quieter Cleanup_

> **GitHub Release Copy-Paste:**
> ```markdown
> ### Changed
> - Rooms with no subscribers are skipped by polling (`db_get_active_rooms`), the stale check and suspended-room healing, so the 30-day janitor can finally collect them. Closes #339, #345.
> - The janitor isolates row-level faults: an undeletable guest or room is skipped and counted, not rolled back with the run. Guests are re-checked under a row lock before delete. Closes #335.
>
> ### Fixed
> - Cheese import refused a room another tracker already owns only after writing that tracker's cache and claims onto it. It now refuses first and reports the tracker in the new `linked_elsewhere` list; the suggestions list stops offering it. Closes #332.
> - `POST /rooms/<id>/slots/<slot_id>/threshold-groups` enforces `MAX_GROUPS_PER_SLOT`. Growth only: slots already over keep their groups. Closes #322.
> - Retention no longer purges history rows without an `item_index`, which skipped the poller's count reset and could double a revived room's counts.
>
> ### Compatibility
> - No migrations. `linked_elsewhere` is additive; older apps ignore it, and the app's message for it ships in app 1.13.0.
> ```

### Changed
- **Unwatched Rooms Are Left Alone**: Polling, the stale check and healing skip rooms with no subscribers, so the 30-day cleanup can collect them. Closes #339, #345.
- **One Bad Row Costs One Row**: An undeletable guest or room is skipped and counted instead of rolling back the whole cleanup run. Closes #335.

### Fixed
- **Cheese Import Bound A Room To The Wrong Tracker**: Refused before anything is written, reported in `linked_elsewhere`, and no longer offered as a suggestion. Closes #332.
- **Single Create Skipped The Milestone Cap**: Now refused at 50 groups per slot with `slot_group_limit`, matching bulk create and auto-apply. Closes #322.
- **Retention Could Double A Revived Room's Counts**: History with no item index is left for the poller, which resets the room's counts when it removes it.

---

## [1.13.0] - 2026-09-11

_The Room Library Is Yours, And The Cleanup Finally Runs_

> **GitHub Release Copy-Paste:**
> ```markdown
> ### Added
> - Per-room Cheese Tracker linking. A room mirrors to Cheese per subscription rather than per account: `user_room_subscriptions.cheese_link` (`none` | `linked`), set through `PUT /rooms/<id>/cheese_link`. The link governs what Cheese may write, so a sync can no longer delete a subscription. Migration `a1c93f70d5e2` backfills every subscription whose room already carries a `cheese_tracker_id` as linked, so nothing changes state on deploy.
> - Cheese tracker suggestions. `GET /integrations/cheese/available` offers dashboard trackers the app has not seen, with `POST /integrations/cheese/available/dismiss` and `POST /integrations/cheese/available/import`. A dismissal is remembered in the new `cheese_dismissed_trackers` table; importing the room clears it.
> - `users.cheese_publish_new_rooms` seeds the add-room dialog's "also create this on Cheese Tracker" choice. A client that sends nothing gets the stored default, which is what older builds have always done.
>
> ### Changed
> - Cheese sync reports rather than acts. A linked room missing from the dashboard sets `cheese_unlisted_at` and is surfaced to the user; nothing is removed on the strength of it.
> - Retention is enforced rather than described. `run_all_retention_tasks` now runs from the poller's 24-hour janitor, ageing out history past the window, history whose room no longer exists, inactive guests, and expired blocklist entries. Every purge commits in batches and stops at a per-run ceiling, so it never holds locks against live polling.
> - Two new settings. `RETENTION_DAYS` (default 90) governs how much history is kept. `GUEST_INACTIVITY_DAYS` (default 90, floor 30) governs guest account lifetime, deliberately separate so that tightening the history window to reclaim disk cannot delete accounts as a side effect.
>
> ### Fixed
> - Account deletion failed outright for any user who owned a milestone template, and took the inactive-guest purge down with it. `MilestoneTemplate` gains the collection it was missing, and `e5d2a7c81f34` adds `ON DELETE CASCADE` across the user-owned subtree as a database-level backstop. Closes #331.
> - A guest upgrading to Discord lost the rooms they had added.
> - A revoked guest token could still bind its account to a Discord identity. The callback checks the blocklist now, like every other authenticated path.
>
> ### Maintenance
> No user-visible effect. This is why the database had been growing without bound.
>
> - The orphaned-room janitor had never completed a run. `slot_item_counts.room_id` referenced `tracked_rooms` with no `ON DELETE` clause and there is no ORM relationship for a cascade to travel along, so every room delete raised `ForeignKeyViolation`; because both halves shared one transaction, the rollback discarded the stale-guest pruning too. `b4a1c8f5e207` adds the cascade, and the halves commit separately.
> - The janitor's timer was initialised to the current time, so it first fired 24 hours after boot and every deploy reset the clock. On a service that redeploys more often than daily it never ran at all.
> - History keyed to a deleted room is now purged. `notified_items` and `notified_hints` key on the room UUID as a plain string with no foreign key, so nothing had ever removed them.
> - 367 MB of index reclaimed. `datapackage_cache_pkey` cost 268 MB and had been scanned twice in the lifetime of the table, and the `id` column behind it is read by nothing. `ix_notifieditem_item_index` cost 99 MB for 141 lifetime scans and is replaced by a partial index over the rows its only callers ask for, built `CONCURRENTLY`. `b7f4e2c9a1d3`.
> - `tracked_rooms.item_index_watermark_json` is a per-slot dedup floor that outlives a purge. The Archipelago feed is cumulative and re-enumerated from index zero every poll, so without a floor a purged index reads as new and would be re-inserted, re-notified and counted a second time. Backfilled by `a3e71c94b8d2`, which runs before retention can delete anything.
> - `backend/purge_backlog.py` drains a large first-time backlog under supervision rather than waiting out the nightly per-run cap. Space is only returned to the filesystem by a subsequent repack.
> ```

### Added
- **Per-Room Cheese Linking**: `user_room_subscriptions.cheese_link` plus `PUT /rooms/<id>/cheese_link`. The link decides what gets pushed rather than what survives a sync. Migration `a1c93f70d5e2`.
- **Cheese Tracker Suggestions**: `GET /integrations/cheese/available`, with dismiss and import routes beside it. A dismissal is remembered in the new `cheese_dismissed_trackers` table.

### Changed
- **Sync Reports Instead Of Removing**: A linked room missing from the Cheese dashboard is flagged for the user rather than acted on. Nothing is removed on the strength of it.
- **Retention Is Enforced, Not Just Documented**: `run_all_retention_tasks` runs from the 24-hour janitor, in committed batches with a per-run ceiling. `RETENTION_DAYS` and `GUEST_INACTIVITY_DAYS` are separate settings on purpose.
- **367 MB Of Index Reclaimed**: `datapackage_cache_pkey` had served 2 lifetime scans for 268 MB; `ix_notifieditem_item_index` 141 for 99 MB. Migration `b7f4e2c9a1d3`.

### Fixed
- **Account Deletion Blocked By A Milestone Template**: Deletion raised `ForeignKeyViolation` on `milestone_templates` and rolled the inactive-guest purge back with it. Closes #331.
- **Guest Upgrade Lost The User's Rooms**: Signing in with Discord after using the app as a guest discarded the rooms already added.
- **A Revoked Guest Token Could Still Claim An Account**: The Discord callback did not check the blocklist, unlike every other authenticated path. A revoked token now falls through to an ordinary login.
- **The Orphaned-Room Janitor Had Never Run**: A missing `ON DELETE CASCADE` on `slot_item_counts` failed every room delete, and a timer that reset on each deploy meant the janitor rarely fired at all. Migration `b4a1c8f5e207`.

---

## [1.12.0] - 2026-09-08

_Templates Apply Themselves, And Quieter Hints_

> **GitHub Release Copy-Paste:**
> ```markdown
> ### Added
> - `UserTrackedSlot.auto_apply_pending` and `app/services/milestone_template_service.py`: milestone templates marked `auto_apply` are applied to newly played slots by the poller, once the slot's game and cached datapackage both resolve. Migration `d7b41e9c2a55`. The flag defaults to false and is only set by a live tracking action, so enabling a template never reaches backwards into slots already in a library.
> - `POST /rooms/<id>/slots/<slot_id>/threshold-groups/bulk` creates several milestone groups in one transaction, reporting `skipped` entries with `no_valid_items`, `duplicate_name` or `slot_group_limit` rather than failing the request. Capped at `MAX_GROUPS_PER_SLOT` = 50, counted as groups are actually created.
>
> ### Changed
> - The bulk endpoint resolves item names against the seed's datapackage rather than trusting the client's resolution, which the app skips when its autocomplete list has not loaded.
> - Flipping a slot `watch` -> `play` sets `auto_apply_pending`; `play` -> `watch` clears it, and the auto-apply pass refuses any slot not in play mode.
> - The auto-apply pass runs after the poll's `SlotItemCount` writes and before the notification build, so the counts it reads are current.
> - Each slot's auto-apply writes run in their own SAVEPOINT. Previously a failed flush inside `create_group` left the session needing rollback, and every later statement in `db_process_poll_data` raised `PendingRollbackError`, losing item alerts, hints and completions for every user in the room.
> - Raised the Waitress thread count off its default of 4.
> - Auth failures log the request path instead of `remote_addr`.
>
> ### Fixed
> - A hint whose location had already been checked before it was first seen no longer raises a "New Hint!" notification. The row is still stored and the item/location pair is still recorded, so an item delivered in the same poll keeps its bulb prefix. A hint first seen unfound and found on a later poll is unaffected. Closes #326.
> - A milestone group applied to a slot already past it fired on the next unrelated item. Groups are checked against the slot's counts at creation and marked met silently. The backfill window only skips one poll's evaluation and never set `is_triggered`, which is why it did not cover this.
> - `push_new_room_to_cheese`'s catch-up claim selected every tracked slot for the room with no `track_mode` filter, so an explicit Watching became a real claim on the user's Cheese account roughly two minutes after the room was added, and did not heal.
> - Narrowed the #315 prune predicate from any tracked slot to watch slots specifically; the broad version would have started sparing played-only rooms too.
> - Cheese calls are retried and the tracker fetched once per push batch, instead of a read timeout silently dropping the claim. Closes #316.
> - The Playing/Watching claim summary is built for any user with a Cheese key, not only for rooms that already carry a `cheese_tracker_id`, and carries `is_known` so a synthesised summary is not reported as a confirmed claim. Closes #314.
> - The hint history query is scoped to tracked slots in SQL rather than filtered after loading.
> - Deleted the dead `poller_service.py`, a duplicate `run_room_poll` that would have broken all pushes if wired up. Closes #301.
>
> ```

### Added
- **Milestone Template Auto-Apply**: `UserTrackedSlot.auto_apply_pending` plus `milestone_template_service.py`, run from the poller once a slot's game resolves. Migration `d7b41e9c2a55`.
- **Bulk Milestone Group Creation**: `POST /rooms/<id>/slots/<slot_id>/threshold-groups/bulk` creates every group in one transaction and reports per-template skips with a reason.

### Changed
- **Item Names Resolved Against The Seed**: The bulk endpoint resolves names server-side rather than trusting the client, which skips resolution when its autocomplete list has not loaded.
- **Auto-Apply Cannot Cost A Room Its Poll**: Each slot's writes run in their own SAVEPOINT, so a failed group creation no longer poisons the session for every other user in the room.
- **A Fatter Waitress Thread Pool**: Raised off its default of four threads.
- **Hint History Scoped In SQL**: The hint query is restricted to tracked slots in the database rather than filtered after loading.

### Fixed
- **Hints Already Found Raised An Alert**: Nothing about them was actionable, and the history view hides found hints by default. The row is still stored. Closes #326.
- **A Fresh Milestone Could Fire For Something Long Finished**: Groups are checked against the slot's counts at creation and marked met silently when the slot is already past them.
- **Watch Slots Were Claimed By The Link Catch-Up**: The catch-up selected every tracked slot with no track-mode filter, turning an explicit Watching into a real claim that never healed.
- **Watch-Only Rooms Were Pruned By The Cheese Sync**: The prune predicate is scoped to watch slots specifically, so a room the user only plays is still pruned as before. Closes #315.
- **Cheese Pushes Were Dropped On A Read Timeout**: Calls are retried and the tracker is fetched once per push batch. Closes #316.
- **Playing And Watching Were Hidden On A Fresh Room**: The claim summary is built for anyone with a Cheese key, and carries `is_known` so the client cannot assert a claim state nobody looked up. Closes #314.
- **Dead poller_service Module**: A duplicate `run_room_poll` that would have broken every push if it were ever wired up. Deleted. Closes #301.

---

## [1.11.0] - 2026-08-31

_Watch Mode, And Settings That Stay Yours_

> **Discord Copy-Paste:**
> ```markdown
> **Server v1.11.0 is live.**
>
> 👀 **Losing a claim no longer loses the slot** — when someone else takes a slot you were tracking, or the host's tracker releases it, it drops to Watching instead of being untracked. You keep its alerts, thresholds and settings.
>
> 🔔 **And you're actually told** — the notification path for that could never run, so demotions were silent and you found out by spotting the badge. It notifies now, and distinguishes 'someone claimed it' from 'it was released on the tracker'.
>
> 🧀 **Cheese-added slots follow your global settings again** — 'notify about finished slots' was being frozen in per-slot. Both paths inherit now, and existing slots are repaired.
> ```

> **GitHub Release Copy-Paste:**
> ```markdown
> ### Added
> - `UserTrackedSlot.track_mode` (`'play' | 'watch'`), splitting "alert me about this slot" from "this slot is mine on Cheese Tracker". Migration `a7c3e91b45d2` makes every existing row `play`, so it is behaviour-neutral. Also adds `users.cheese_last_sync_demoted`.
> - Cheese writes derive from `track_mode` transitions rather than from tracking alone, so a client that omits `slot_modes` keeps existing modes and an older build re-saving the picker cannot silently re-claim a watched slot.
> - `process_cheese_update` returns a demotion push payload: `{user_id: {'notifications': [...], 'tokens': {platform: [...]}}}`. "Slot Already Claimed" and "Slot Released" are separate messages.
> - `GET /rooms/<id>/players` returns `track_mode` and `cheese_claim` from the cached tracker JSON.
> - `GET /rooms/<id>/datapackage` emits `generic_checksum` so the legacy fallback path can resolve the generic world's location IDs (-1 Cheat Console, -2 Server).
> - `send_fcm_notifications` takes a `platform` argument and selects the matching Firebase app; it defaults to `'android'`, which is what every prior caller passed.
>
> ### Changed
> - Claim collisions and remote unclaims demote `play → watch` instead of untracking. Deletion survives only when the slot vanishes from the Cheese tracker entirely.
> - Connecting mid-async demotes anything Cheese will not confirm as yours and reports the count.
> - `poller.py` carried a duplicate `process_cheese_update`, and that copy was what actually ran for the background poll and for `refresh_tracker_cache`, so fixes to `cheese_service` did nothing on those paths. `cheese_service` is now the single definition, with an AST test that fails if a second reappears.
>
> ### Fixed
> - `setup_cheese_user_task` stamped `User.notify_finished_default` into `UserTrackedSlot.notify_finished`, while `update_tracked_slots` left it NULL to inherit. Migration `c4f8a1e07b3d` clears the rows already written, but only where the override still equals the owning user's current default. `downgrade()` is a documented no-op.
> - `refresh_tracker_cache` discarded `process_cheese_update`'s return value, leaving the manual-refresh path as silent as the poller's unreachable loop had been — and it reconciles the whole room, so one user's refresh could demote another user's slot.
> - Removed the dead `item_flags` map from `GET /rooms/<id>/datapackage`. Always `{}` and unpopulatable by construction: `DatapackageCache` has no flags column, correctly, because flags belong to a `NetworkItem` instance rather than an item type. Older clients parse it with a default empty map.
> ```

### Added
- **Slot Track Mode**: `UserTrackedSlot.track_mode` ('play' | 'watch') splits alerting from ownership. Watch slots are skipped by the sync. Migration a7c3e91b45d2 is behaviour-neutral.
- **Demotion Notifications**: `process_cheese_update` returns a push payload for slots it demotes, keyed by user and grouped by platform. Claim-taken and auto-release are separate messages.
- **Track Mode And Claim State On The Players Route**: `GET /rooms/<id>/players` returns track_mode and cheese_claim from the cached tracker JSON, so no extra Cheese calls are made.

### Changed
- **Connecting Mid-Async Stops Costing You Slots**: Unconfirmed slots are demoted to Watching and the count is reported back, instead of being pruned by the poller.
- **One Definition Of The Cheese Sync**: poller.py's duplicate copy of process_cheese_update was the one actually running. cheese_service is the single definition now, with tests that fail on a second.

### Fixed
- **Cheese Sync Pinned notify_finished As A Per-Slot Override**: The sync stamped the user's default into a field where NULL means inherit. Migration c4f8a1e07b3d clears those rows, sparing any set to something else.
- **A Manual Refresh Demoted Slots Silently**: `refresh_tracker_cache` threw away the same push payload the poller now sends, so a refresh could demote another user's slot with no notification.
- **Dead item_flags In The Room Datapackage**: Always empty and unpopulatable by construction: in Archipelago, flags belong to an item instance, not an item type. Removed; older clients default it.
- **generic_checksum Missing From The Room Datapackage**: Without it a client on the legacy fallback path renders the generic-world locations (-1 Cheat Console, -2 Server) as raw numbers.

---

## [1.10.0] - 2026-08-28

_Game Data On Demand, And Quieter Notifications_

> **Discord Copy-Paste:**
> ```markdown
> **Server v1.10.0 is live.**
>
> 🔕 **Snooze now silences finish announcements** — last release made the “Player(s) Finished!” notification independent of your finished-slot setting, which accidentally left no way to quiet it at all. Snooze applies to it now, the same as items, hints and milestones.
>
> ✅ **Rooms that could never finish, can** — if a room’s host never reported how many locations a slot has in total, that room stayed on the polling schedule forever no matter how obviously done it was. Those now fall back to goals alone.
>
> ⚡ **Faster name loading for the app** — each game’s item and location names can now be fetched on their own and kept by the app permanently, instead of re-sending the whole room’s data every time you open a slot.
> ```

> **GitHub Release Copy-Paste:**
> ```markdown
> ### Added
> - `GET /datapackage/checksum/<checksum>` — one game's item and location ID → name tables, served with an ETag and `Cache-Control: private, max-age=31536000, immutable`. Checksums are content hashes, so clients cache the response indefinitely. Only `item` and `location` rows are served; group rows carry synthetic negative IDs from `generate_negative_id()` that share an ID space with real negative IDs (the generic world uses location -1 and -2) and are never referenced by ID in `PrintJSON`.
> - A checksum with only a `_metadata` completion marker returns 200 with empty tables rather than 404, so clients can cache the empty result. Both markers the writers emit (`_completed_v2` and `_empty_datapackage`) behave the same way.
> - `GET /rooms/<id>/datapackage` now emits `generic_checksum`. Without it, a client on that fallback path cannot resolve Archipelago's own location IDs (-1 Cheat Console, -2 Server) and renders them as raw numbers.
>
> ### Changed
> - `_room_is_complete` takes `totals_known` and falls back to goal-only when a slot's `total_locations` is 0, matching the existing `checks_known` escape hatch. Previously such rooms were permanently ineligible for completion and polled until `db_check_stale_rooms` suspended them.
> - `_check_player_completion` honours snooze. `notify_finished` is deliberately not a gate on the finish announcement, so snooze was the only remaining way to quiet it and was not being checked.
> - `alembic b2e75c4a19d8` sets `needs_backfill` on revived rooms' tracked slots so the catch-up poll is silent. This was amended after 1.9.1 had already applied the migration in production, so it affects environments that had not yet run it; the rooms revived by the 1.9.1 deploy did not get it.
>
> ### Fixed
> - `playerHasAllChecks` is emitted as `null` rather than `false` in `GET /history/<room_db_id>` and `POST /history/sync` when a room's check counts were never fetched. `false` reported goaled slots as still sending.
>
> ### Notes
> - `alembic upgrade heads` required for a fresh environment. No new revision in this release; `b2e75c4a19d8` is unchanged for anyone who has already applied it.
> - Deploy before or alongside app 1.9.1. An app build hitting an older backend gets a 404 per checksum and falls back to `GET /rooms/<id>/datapackage` immediately -- a 404 is read as "the backend does not hold this" rather than as a transient failure, so it does not sit through the backoff first. Degraded, not broken.
> ```

### Added
- **Per-Checksum Datapackage Endpoint**: `GET /datapackage/checksum/<checksum>` returns one game's item and location ID-to-name tables, with an ETag and a long-lived immutable Cache-Control. A checksum is a content hash, so the response can be cached by the client indefinitely without revalidation. Group rows are excluded: their synthetic negative IDs share an ID space with real negative IDs, and they are never referenced by ID in room messages.

### Changed
- **Empty Datapackages Answer 200, Not 404**: A game whose datapackage is genuinely empty returns empty tables with a 200 rather than a 404, so the client can record “nothing to resolve here” permanently instead of asking again on every connect.
- **Snooze Honoured On Finish Notifications**: `_check_player_completion` now checks snooze before announcing a finish. The finished-slot preference is intentionally not an escape hatch for this notification, so without a snooze check there was no way for a user to quiet it.
- **Silent Backfill For Rooms Revived From Here On**: The room revival migration sets `needs_backfill` on the tracked slots it revives, so the first poll after revival ingests the backlog instead of notifying on every item sent while the room was dark. This was added after the migration had already run in production, so it applies to environments that had not yet applied it, not to the rooms revived by the 1.9.1 deploy.

### Fixed
- **Rooms With Unknown Location Totals Never Completed**: `has_all_checks` is `checks_done >= total_locations`, so a slot whose `total_locations` is 0 -- the sentinel for a static-tracker fetch that returned no `player_locations_total` -- could never satisfy it, and the re-setup guard only tested that the key was present. `_room_is_complete` now takes `totals_known` and falls back to goal-only, matching the existing `checks_known` behaviour.
- **History Reported Unknown Check State As False**: `playerHasAllChecks` was emitted as `false` for rooms whose check counts had never been fetched, which is categorically different from a slot that genuinely still has checks out and made goaled slots look like they were still sending. It is now `null` in that case, which every finished definition already handles by falling back to goal-only.

---

## [1.9.1] - 2026-08-20

_Release-Off Rooms Keep Polling_

> **Discord Copy-Paste:**
> ```markdown
> **Archipelago Alerts Server v1.9.1**
>
> **Fixed**
> • **Release-off rooms keep updating**: a room where everyone has goaled but items are still being sent no longer stops polling. Previously the last goal marked the room complete and notifications went silent for a room people were still playing. Rooms already stuck this way have been revived.
> • **You always hear about a finish**: the "Player(s) Finished!" notification now arrives even with "Keep notifying finished slots" turned off. That setting only controls the items and hints that come *after* a slot finishes.
> ```

> **GitHub Release Copy-Paste:**
> ```markdown
> ### Changed
> - The "Player(s) Finished!" notification is no longer gated on `notify_finished`. That preference now governs only the item and hint stream for a slot that has already finished, which is what the in-app copy already described. Users with the preference off will begin receiving finish notifications.
>
> ### Fixed
> - `is_complete` now requires all-goaled **and** all-drained (#263). With release disabled, goaling leaves a player's locations unchecked while they keep playing so others still receive items; marking the room complete dropped it from every poll query permanently, and the column is never reset. Falls back to goal-only when check counts are unknown, so hosts that do not serve `player_checks_done` are unaffected.
> - Migration `b2e75c4a19d8` performs a one-off revival of rooms already stuck in that state, scoped to unsuspended rooms with remote activity inside the 30-day stale window. Nothing would ever have polled them again otherwise.
> ```

### Changed
- **Finish Notifications Are No Longer Optional**: The finish announcement is no longer gated on the finished-slot notification preference. That preference governs the item and hint stream for a slot that has already finished, which is what the in-app description always said it did. Anyone with it switched off will start seeing finish notifications they were not getting before.

### Fixed
- **Completion Requires An Empty Slot, Not Just A Goal**: A room is marked complete only when every slot has both reached its goal and run out of checks to send. Completion permanently removes a room from every polling query and is never undone, so firing it early took the room offline for everyone tracking it. Rooms on hosts that do not report check counts keep the previous goal-only behavior rather than polling indefinitely.
- **One-Time Repair For Rooms Marked Complete Too Early**: A migration revives rooms that were marked complete while still holding items, limited to rooms that are not suspended and had activity within the last thirty days. Rooms that really were finished are re-marked complete on their next poll, and genuinely abandoned ones are caught by the existing thirty-day inactivity check.

---

## [1.9.0] - 2026-08-18

_Groundwork for User-Defined “Finished”_

> **GitHub Release Copy-Paste:**
> ```markdown
> Server-side groundwork for user-configurable "finished" semantics. **No user-visible behavior change**: every account defaults to `goal`, which is what the app has always done. The setting UI ships separately with the Android client (Phase 2).
>
> ### Added
> - **Two independent completion facts per slot.** `is_finished` continues to mean ClientStatus 30 (goal) and is unchanged on the wire, so older app builds behave identically. A new `has_all_checks` is derived from `player_checks_done` in `/api/tracker/<id>` compared against `player_locations_total` from `/api/static_tracker/<id>` — both already fetched and parsed each poll, so no additional Archipelago requests. These diverge only when a room has release disabled, which is the case this exists for.
> - **`finished_definition` preference.** `users.finished_definition_default` (default `goal`) with a nullable `user_tracked_slots.finished_definition` override. Accepted values: `goal`, `all_checks`, `both`, `either`. Validated separately from the boolean preference loops in `slots_routes` and `user_routes`, which coerce with `bool()` and would otherwise mangle an enum string. Unrecognized values fall back to `goal` rather than raising.
> - **Per-slot check counts.** `tracked_rooms.cached_checks_json` holds `{slot_id: checks_done}`. Deliberately a separate column from `cached_players_json`, which is TOASTed past roughly 15 slots and is only rewritten when a flag flips — folding a per-poll counter into it would rewrite the whole TOAST value every poll. Written only when a count actually changes.
> - **Additive API fields**: `has_all_checks`, `checks_done` and `total_locations` on the players and tracked-slot payloads, `playerHasAllChecks` on history items, and `finished_definition` / `finished_definition_default` on the slot and profile payloads. `has_all_checks` and `checks_done` serialize as `null` when a room's counts have never been fetched, which is distinct from `false`.
> - Migration `c4d21a7f9b83`.
>
> ### Changed
> - **Finish-notification transitions are now evaluated per user.** Because the definition is per-account, "just became finished" differs between two users tracking the same slot and can no longer come from one shared flag flipping. Both facts are cached per slot and each user's false→true edge is computed from their own previous-versus-current evaluation.
> - **Notification suppression** for finished slots evaluates the effective definition (slot override, then account default) instead of a single shared set.
> - **`TrackedRoom.is_complete` remains goal-only** and is explicitly not affected by any user preference. It gates whether a room is polled at all, it is a single global column with no user to attribute it to, and a stricter definition would keep release-off rooms polling indefinitely.
> - **Gatekeeper forced poll** when a room has tracked slots but no cached completion facts, so rooms too idle for the activity gate to open still populate their counts once. Self-clearing after a single poll, including on hosts that never serve `player_checks_done`.
>
> ### Notes
> - `player_checks_done` entries carry a `team`; filtered to team 0, consistent with the existing `player_status` parsing. Multi-team rooms remain unsupported, as before.
> - `total_locations` of 0 is the failed-static-fetch sentinel and never counts as all-checks.
> - Validated against a live release-off room with staggered goals: see #260.
> - Adds 39 tests in `backend/tests/test_finished_definition.py`.
> ```

### Added
- **Separate Goal and Check-Completion Tracking**: Completion is now two independent facts per slot rather than one. Goal status still comes from the Archipelago client status; “no items left to send” is derived by comparing each slot's completed locations against its total. Both come from tracker data the poller already downloads, so this costs no extra requests to Archipelago.
- **Configurable Finished Definition (Not Yet Exposed)**: Accounts and individual tracked slots can now carry a preference for what counts as finished — goal, all checks sent, both, or either — with a per-slot value overriding the account default. Every existing and new account is set to goal, which is the behavior the app has always had. No interface reads or writes this yet.

### Changed
- **One-Time Catch-Up for Existing Rooms**: Rooms tracked before this release have no check counts recorded. Each one fetches them once shortly after the update so the data is ready when the setting ships. Rooms that never get the chance — finished asyncs that are no longer polled — are treated as unknown rather than incomplete, so their slots keep reading as finished exactly as they do today.

---

## [1.8.2] - 2026-08-18

_Milestone Group Edits & Migration Hardening_

> **Discord Copy-Paste:**
> ```markdown
> **Archipelago Alerts Backend v1.8.2 Released!**
>
> **Fixes**
> • **Milestone Group Edits Now Save**: Editing a milestone group reported success and then showed the old items again — the change was never written. Your edits now stick.
> • **Steadier Startup Migrations**: Migration cleanup on startup is stricter about which records it prunes, and now reports problems instead of quietly skipping them.
>
> Server-side only — no app update needed.
> ```

> **GitHub Release Copy-Paste:**
> ```markdown
> ### Fixed
> - **Milestone group edits were silently discarded**: `PUT /rooms/<id>/slots/<slot_id>/threshold-groups/<group_id>` returned `200 {'message': 'Threshold group updated'}` without committing. The route relied on the implicit `session.commit()` in `handle_db_errors`, which cannot fire for it: `token_required` calls `Session.remove()` before the route body runs, so the decorator holds a different session than the one the route mutates, and its closing `Session.remove()` rolled the real transaction back. The route now commits explicitly, and flushes the `delete-orphan` cascade between `items.clear()` and the re-append so an item removed and re-added in one edit does not collide with its own outgoing row. Adds 9 regression tests in `backend/tests/test_threshold_group_crud.py` that re-read over HTTP rather than through the ORM session. See #258.
> - **Alembic head reconciliation hardening**: `_reconcile_overlapping_heads` no longer wraps the whole routine in one broad `except`. A missing `alembic_version` table (fresh database) is now distinguished from a real failure; revisions with no file left in the tree are left in place with a warning instead of being swallowed; ancestor walking passes `include_dependencies=False` so cross-branch dependency edges are not mistaken for ancestry and wrongly pruned; and each `DELETE` is isolated so one failure cannot abort the rest.
> ```

### Fixed
- **Milestone Group Edits Discarded**: Saving an edited milestone group returned success without writing the change, so the app re-read the old items. The update route relied on an implicit commit that could never fire for it, because the session it mutated was not the session being committed. It now commits explicitly, and removing and re-adding the same item in one edit no longer collides with its own outgoing row.
- **Migration Reconciliation Hardening**: Startup reconciliation of overlapping `alembic_version` entries no longer hides every failure behind one broad `except`. A missing version table on a fresh database is distinguished from a real error, revisions with no file left in the tree are kept in place with a warning rather than swallowed, ancestor walking ignores cross-branch dependency edges so unrelated revisions are not wrongly pruned, and each delete is isolated so one failure cannot abort the rest.

---

## [1.8.1] - 2026-08-17

_Automatic Alembic Head Reconciliation_

> **GitHub Release Copy-Paste:**
> ```markdown
> ### Fixed
> - **Self-healing Alembic startup migration**: `db_migrations.py` now detects and reconciles overlapping version entries in `alembic_version` prior to calling `alembic upgrade heads`. If historical branch heads were linearized or re-parented after being applied, redundant ancestor records are pruned automatically under the migration advisory lock.
> ```

### Fixed
- **Self-Healing Migration Startup**: Automatic migration on startup now reconciles overlapping version entries in `alembic_version` under the advisory lock. If branch heads were previously applied and then linearized or re-parented, redundant ancestor records are pruned before running `alembic upgrade heads`.

---

## [1.8.0] - 2026-08-17

_Milestone Progress API & Startup Migrations_

> **GitHub Release Copy-Paste:**
> ```markdown
> ### Added
> - **Per-requirement milestone progress**: `GET /rooms/<id>/slots/<slot_id>/threshold-groups` now returns an `acquired` count per requirement. Item groups are expanded against `item_name_groups_json` and summed over `SlotItemCount` — the same data the milestone trigger reads, so displayed progress matches what fires the notification. A requirement whose name or datapackage cannot be resolved is omitted rather than reported as `0`, and any failure yields `acquired: null` without breaking the definitions fetch.
>
> ### Changed
> - **Schema migrations run on startup**: `create_app` runs `alembic upgrade heads` for Postgres under a session-scoped advisory lock, so the API and poller cannot race. This replaces the manual `docker exec ... alembic upgrade heads` step — a container restart can now migrate.
> - **Dev containers mount the running package**: `docker-compose.dev.yml` mounts `./backend/app` at `/app/app` instead of `./backend` at `/app/backend` (an unused second copy), so backend edits no longer require an image rebuild.
> ```

### Added
- **Milestone Progress in the Threshold Groups API**: GET /rooms/<id>/slots/<slot_id>/threshold-groups returns an `acquired` count per requirement. Item groups are expanded against `item_name_groups_json` and summed over `SlotItemCount`, the same data the milestone trigger reads, so reported progress matches what fires the notification. A requirement whose name or datapackage cannot be resolved is omitted rather than reported as 0, and any failure yields a null count without breaking the definitions fetch.

### Changed
- **Automatic Schema Migration on Startup**: create_app runs `alembic upgrade heads` for Postgres under a session-scoped advisory lock, so the API and poller cannot race each other. This replaces the manual `docker exec ... alembic upgrade heads` step; a container restart can now migrate the database.
- **Dev Containers Mount the Running Package**: docker-compose.dev.yml mounts ./backend/app at /app/app instead of ./backend at /app/backend, which was an unused second copy that left the real code baked into the image. Backend edits no longer require an image rebuild.

---

## [1.7.1] - 2026-08-14

_FCM Android Channel Payload Metadata_

> **GitHub Release Copy-Paste:**
> ```markdown
> ### Added
> - **Backend FCM Channel Metadata**: The backend notification service now attaches `AndroidConfig.AndroidNotification.channel_id` and payload metadata to route notifications to the correct channel (`channel_progression`, `channel_non_progression`, `channel_hints`, `channel_general`) for both foreground and background delivery.
> ```

### Added
- **FCM Notification Channel Mapping**: Mapped event types (progression, non-progression, hints, milestones, player finishes) to Android Notification Channel IDs with AndroidConfig support.

---

## [1.7.0] - 2026-08-13

_Milestone Templates API & Database Migration_

> **GitHub Release Copy-Paste:**
> ```markdown
> ### Added
> - **Milestone Templates API**: New user-scoped CRUD endpoints (`GET /milestone-templates`, `POST /milestone-templates`, `PUT /milestone-templates/<id>`, `DELETE /milestone-templates/<id>`) for saving and managing milestone threshold group templates.
> - **Database Migration**: Added Alembic migration `a3f8c91d2e47_add_milestone_templates.py` introducing `milestone_templates` and `milestone_template_items` tables with cascade deletion and game/user indexes.
>
> ### Fixed
> - **What's New Route Alignment**: Explicitly registered `/api/whats_new` and `/api/whats_new/latest` routes and aligned highlight data models with client expectations.
> ```

### Added
- **Milestone Templates CRUD Endpoints**: New user-scoped routes (GET, POST, PUT, DELETE /milestone-templates) supporting game-specific templates with duplicate name validation and cascade deletion.
- **Milestone Template Database Models**: Added MilestoneTemplate and MilestoneTemplateItem models backed by Alembic migration a3f8c91d2e47.

### Fixed
- **What's New Endpoint Route Alignment**: Fixed /api/whats_new route prefixing and aligned release highlights data structures with the Android client.

---

## [1.6.23] - 2026-08-03

_Server-Side Ignore/Whitelist Filtering_

> **GitHub Release Copy-Paste:**
> ```markdown
> ### Fixed
> - **Server-Side Ignore/Whitelist Computation**: Extracted ignore/whitelist matching (including checksum-scoped item-group resolution) into a shared `backend/app/services/filtering_service.py`, used by both the poller and the history/hint endpoints. History and hint endpoints now return `isIgnored`/`isWhitelisted` per item and hint, fixing item-group rules having no client-visible effect and hint filtering ignoring the game-specific scope of rules.
> ```

### Fixed
- **Item Group Filtering Computed Server-Side**: Item-group ignore/whitelist rules are now evaluated on the server and sent to the app directly, fixing group rules that previously had no effect in History.
- **Per-Game Hint Filtering Fix**: Hint filtering now correctly respects each rule's game scope instead of applying it across all your games.

---

## [1.6.22] - 2026-08-03

_Cheese Tracker Notes & Statuses API_

> **Discord Copy-Paste:**
> ```markdown
> **Archipelago Alerts Backend v1.6.22 Released!**
>
> **New: Cheese Tracker Notes & Statuses**
> • **Per-Slot State API**: `GET /api/user/tracked_slots` now includes a `cheese` object per slot (notes, progression/completion status, ping, last checked, ownership).
> • **Slot Editing**: New `PUT /rooms/<room_db_id>/slots/<slot_id>/cheese` to edit notes/status/ping and refresh "Last Checked" ("Still BK"), with ownership checks and optimistic-conflict handling.
> • **Default Ping Preference**: `cheese_default_ping` is now applied at claim time, fixing the ping preference always defaulting to "Never".
> ```

### Added
- **Cheese Slot State (read)**: get_user_tracked_slots parses the room's cached Cheese Tracker data and attaches a per-slot cheese object (game_id, notes, progression_status, completion_status, discord_ping, last_checked, is_mine, global_ping_policy) for Cheese-connected users.
- **Cheese Slot State (write)**: New synchronous PUT /rooms/<room_db_id>/slots/<slot_id>/cheese endpoint. Validates enum values, re-fetches the tracker, enforces ownership, applies partial updates, stamps last_checked for BK/Soft BK and Still BK, sends x-if-owner-is as a conflict guard, and splices the authoritative response back into the room cache.
- **User.cheese_default_ping**: New nullable column (Alembic a1c7e9f4b2d0) exposed on the user profile and settable via PUT /users/me/preferences.

### Changed
- **Claim-Time Ping Default**: send_state in api_cheese.py now applies the user's cheese_default_ping when claiming a slot, and aligns unclaim behavior with Cheese Tracker's web UI (availability to open, ping to never).

### Fixed
- **Ping Preference Stuck on Never**: Newly claimed slots now honor the user's chosen default ping preference instead of always defaulting to Never.

---

## [1.6.21] - 2026-08-03

_Tracked Slot Item Count Aggregation_

> **Discord Copy-Paste:**
> ```markdown
> **Archipelago Alerts Backend v1.6.21 Released!**
>
> **Improvements & Fixes**
> • **Tracked Slot Item Count Payload**: Surfaced total item counts per slot in `GET /api/user/tracked_slots` to drive client-side progress calculation.
> • **Landing Page Version Syncing**: Fixed landing page version badges to resolve from `changelog.json` in production containers.
> ```

### Changed
- **Tracked Slot Item Count Aggregation**: Updated get_user_tracked_slots query in slots_routes.py to aggregate item_count per slot in the JSON response payload.
- **Website Version Display Alignment**: Updated get_android_version() in utils.py to check changelog.json so the landing page version badges stay aligned with release notes across all environments.

---

## [1.6.19] - 2026-07-31

_Poller CPU & Resource Throttling_

> **Discord Copy-Paste:**
> ```markdown
> **Archipelago Alerts Backend v1.6.19 Released!**
>
> **Improvements & Fixes**
> • **Poller CPU & Resource Throttling**: Throttled concurrent room processing cycles to smooth CPU spikes.
> • **Cycle Jitter & Staggering**: Added random jitter to poller sleep intervals to prevent wave synchronization.
> • **SQLAlchemy Pool Tuning**: Optimized PostgreSQL connection pool size and recycling for high concurrency.
> • **Datapackage Cache Locking**: Prevented concurrent autocomplete requests from redundant datapackage fetches.
> ```

### Changed
- **Poller CPU & Resource Throttling**: Introduced db_process_semaphore (limit=3) to throttle concurrent synchronous database processing during room poll cycles, smoothing CPU usage and eliminating high-load CPU spikes.
- **Cycle Jitter & Staggering**: Added per-cycle ±30s random jitter to the 5-minute poller sleep interval and expanded initial room stagger (1–60s) to prevent room polling tasks from re-synchronizing into waves over time.
- **SQLAlchemy Connection Pool Tuning**: Configured pool settings (pool_size=10, max_overflow=5, pool_recycle=1800, pool_pre_ping=True) for PostgreSQL in production to avoid connection pool exhaustion under load.
- **Docker Compose CPU & Memory Limits**: Defined resource limits and reservations for api and poller containers to guarantee API CPU availability (0.4 vCPU reserved for API, poller capped at 1.0 vCPU) on 2 vCPU VMs.
- **Per-Game Datapackage Cache Lock**: Added an in-memory per-game asyncio lock in game_routes.py to prevent concurrent autocomplete queries from redundantly fetching game datapackages.

### Fixed
- **Database Healthcheck Environment Escaping**: Escaped PostgreSQL env vars ($$POSTGRES_USER and $$POSTGRES_DB) in docker-compose.yml healthcheck so credentials resolve from the container's environment dynamically across dev, UAT, and prod.

---

## [1.6.18] - 2026-07-30

_GET /api/whats_new Endpoint & System Improvements_

### Added
- **GET /api/whats_new Endpoint**: Backend API to dynamically fetch release notes and patch highlights with target filtering (app, server, all).
- **Item & Group Whitelist Schema**: Introduced UserWhitelistItem backend model and database migrations.

### Changed
- **Native item_index Preservation**: Backend poller now logs and orders received items using Archipelago's native item_index sequence.
- **Database Performance**: Added composite performance indexes for history queries and room subscription polling.

---

## [1.6.14] - 2026-06-24

_Server Release v1.6.14_

### Fixed
- **Milestone Groups Optimizations**: Improved the backend process that supplies items and item_groups for the Milestone Group builder.
