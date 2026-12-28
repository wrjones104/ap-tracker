<!-- GENERATED FILE — do not edit by hand.
     Source of truth: backend/app/data/changelog.json
     Regenerate with: python scripts/generate_changelog.py -->

# Android App Changelog

All notable changes to the **Android App** are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

> This file is generated from `backend/app/data/changelog.json`.

## [1.16.2] - 2026-12-28

_Text Client Fixes_

> **Discord Copy-Paste:**
> ```markdown
> # **Archipelago Alerts 1.16.2**
>
> • **The Text Client connects to more games.** Slots in some games, like Terraria Beta, could never connect. Now they can.
> • **Error messages tell you what's really wrong.** The Text Client used to say "Check your password" every time a room turned it away, even if the room had no password.
> • **Trouble at archipelago.gg won't hold up your other rooms.** Rooms hosted somewhere else keep updating on time.
>
> GitHub: <https://github.com/wrjones104/ap-tracker/releases/latest>
> Play Store: <https://play.google.com/store/apps/details?id=com.jones.aptracker>
> ```

> **Play Console — What's New Copy-Paste:**
> ```markdown
> • The Text Client now connects to slots in games that need a newer Archipelago version, such as Terraria Beta.
> • When a room turns the Text Client away, you see the real reason instead of "Check your password" every time.
> ```

> **GitHub Release Copy-Paste:**
> ```markdown
> ### Fixed
> - Text Client: `Connect` sends a blank `game`, so a world's `required_client_version` no longer refuses the app. Only the server's general minimum applies. PR #548.
> - Text Client: `ConnectionRefused` reasons are read and shown. Every refusal used to say "Check your password". PR #548.
> - Text Client: a refused connection is closed, so a later network drop can't replace the message and a retry isn't interrupted. PR #548.
>
> ### Internal
> - Android Gradle Plugin 9.5.3.
>
> ### Notes
> - No server changes needed; released alongside server 1.19.2.
> ```

### Fixed
- **Text Client Connects to More Games**: The Text Client connects to slots in games that need a newer Archipelago version, such as Terraria Beta. PR #548.
- **Clearer Connection Errors**: A refused connection shows the room's real reason, and the message stays put when you retry or switch apps. PR #548.

---

## [1.16.1] - 2026-12-26

_Hints Come Back_

> **Discord Copy-Paste:**
> ```markdown
> # **Archipelago Alerts 1.16.1**
>
> • **Your hints come back when you sign in again.** Older hints could go missing after logging out and back in.
> • **See why an ignored item still notifies you.** The Ignore List now points out when something on your Whitelist cancels a rule or makes an exception to it.
> • **Better Cheese Tracker times.** A slot's Cheese card now shows its latest activity, the same as the Cheese Tracker website.
>
> GitHub: <https://github.com/wrjones104/ap-tracker/releases/latest>
> Play Store: <https://play.google.com/store/apps/details?id=com.jones.aptracker>
> ```

> **Play Console — What's New Copy-Paste:**
> ```markdown
> • Older hints no longer go missing after you log out and sign back in.
> • The Ignore List shows when a Whitelist rule cancels an ignore rule or makes an exception to it.
> • The Cheese Tracker card shows a slot's latest activity, matching the website.
> ```

> **GitHub Release Copy-Paste:**
> ```markdown
> ### Fixed
> - Logout clears the hint sync cursors, and a sync or push in flight can no longer restore them, so signing back in downloads older hints again. PR #542.
> - Cheese card: "Last Activity" shows the newer of Cheese Tracker's last-checked and last-activity times. PR #542.
>
> ### Added
> - Ignore List and rule sheet: a notice when a Whitelist rule overrides an ignore rule or is an exception to it. The item sheet warns when the item is whitelisted. PR #542.
>
> ### Changed
> - Slot Details: "Last Activity" is now "Last Item Received". PR #542.
>
> ### Notes
> - App-only; works with server 1.19.1 (live).
> ```

### Changed
- **Whitelist Conflicts**: The Ignore List and its rule sheet show when a Whitelist rule cancels an ignore rule or makes an exception to it. PR #542.

### Fixed
- **Hints Come Back**: Older hints no longer go missing after logging out and signing back in. PR #542.
- **Cheese Tracker Times**: The Cheese Tracker card shows a slot's latest activity, matching the website. PR #542.

---

## [1.16.0] - 2026-12-09

_Milestone Progress_

> **Discord Copy-Paste:**
> ```markdown
> # **Archipelago Alerts 1.16.0**
>
> • **See how close your milestones are.** Activity has a new Milestones tab with every milestone group for the slots you're viewing. Finished ones drop to the bottom, you can sort by closest to done or by room, and tapping one opens that slot.
> • **Progress on each slot.** On a slot's screen, every milestone group now has a progress bar. Tap it to see how many of each item you have.
> • **Long room names fit.** They cut off neatly instead of squashing the Suspended label on the Rooms tab.
>
> GitHub: <https://github.com/wrjones104/ap-tracker/releases/latest>
> Play Store: <https://play.google.com/store/apps/details?id=com.jones.aptracker>
> ```

> **Play Console — What's New Copy-Paste:**
> ```markdown
> • New Milestones tab in Activity: see how close every milestone group is, sort by closest to done or by room, and tap one to open its slot.
> • Milestone groups on a slot's screen show a progress bar. Tap one to see each item's count.
> • Long room names no longer squash the Suspended label.
> ```

> **GitHub Release Copy-Paste:**
> ```markdown
> ### Added
> - Activity → Milestones tab: every milestone group for the current filters, read from the Milestones widget's cache. Sort by closest to done or by room & slot; completed groups last; tap opens the slot. PR #540.
> - Slot Details: each milestone group shows a progress bar and count, and expands to per-item progress. PR #540.
>
> ### Fixed
> - Rooms: a long room name ellipsizes instead of squashing the Suspended pill. PR #540.
> - Milestones widget: a group containing an item group the server can't resolve no longer shows Complete. PR #540.
>
> ### Internal
> - Android Gradle Plugin updated.
>
> ### Notes
> - App-only. Uses the existing threshold-group endpoints; works with server 1.19.1 (live).
> ```

### Added
- **Milestones Tab**: A third Activity tab lists every milestone group for your filters. Sort by closest to done or by room; tap one to open its slot. PR #540.
- **Progress on Slot Details**: Milestone groups on a slot's screen show a progress bar; tap one for each item's count. PR #540.

### Fixed
- **Long Room Names Fit**: Long room names cut off with "…" instead of squashing the Suspended label. PR #540.
- **No Early "Complete" on the Widget**: A group with an item group the server can't count no longer shows as complete on the widget. PR #540.

---

## [1.15.2] - 2026-11-02

_Full Notification Text_

> **Discord Copy-Paste:**
> ```markdown
> # **Archipelago Alerts 1.15.2**
>
> • **Notifications show the whole message.** Pull one down and you see all of it — the longer ones were getting cut off after the first line.
>
> GitHub: <https://github.com/wrjones104/ap-tracker/releases/latest>
> Play Store: <https://play.google.com/store/apps/details?id=com.jones.aptracker>
> ```

> **Play Console — What's New Copy-Paste:**
> ```markdown
> • Pull down a notification and you see the whole message. The longer ones were getting cut off after the first line.
> ```

> **GitHub Release Copy-Paste:**
> ```markdown
> ### Fixed
> - Long notification bodies expand in the shade again. Since 1.14.0 the app draws every notification itself and set no style, so the standard template held the body to one line even when expanded; Cheese demotion, single hint and combined item pushes were all clipped (#515, PR #525).
>
> ### Notes
> - App-only; works with server 1.18.0 (live).
> ```

### Fixed
- **Full Notification Text**: Long notification text expands in full again instead of staying cut off after one line. PR #525.

---

## [1.15.1] - 2026-10-31

_Notification Icon_

> **Discord Copy-Paste:**
> ```markdown
> # **Archipelago Alerts 1.15.1**
>
> • **The Archipelago icon is back.** Notifications show the Archipelago logo again instead of the plain Android robot.
>
> GitHub: <https://github.com/wrjones104/ap-tracker/releases/latest>
> Play Store: <https://play.google.com/store/apps/details?id=com.jones.aptracker>
> ```

> **Play Console — What's New Copy-Paste:**
> ```markdown
> • Notifications show the Archipelago icon again instead of the default Android one.
> ```

> **GitHub Release Copy-Paste:**
> ```markdown
> ### Fixed
> - Notifications show the Archipelago status-bar icon and colour again. Since 1.14.0 the app draws every notification itself, and it was using the stock launcher drawable (#513, PR #514).
>
> ### Notes
> - App-only; works with server 1.18.0 (live).
> - Build tooling: Android Gradle Plugin 9.4.0 → 9.5.0.
> ```

### Fixed
- **Notification Icon**: Notifications show the Archipelago icon again instead of the default Android one. PR #514.

---

## [1.15.0] - 2026-10-30

_Inventory_

> **Discord Copy-Paste:**
> ```markdown
> # **Archipelago Alerts 1.15.0**
>
> • **Inventory.** Open a slot and tap Inventory to see everything it has received, one line per item with how many: "Clamshell ×30" instead of 30 separate lines. Sort by most recent, by count, or A–Z, or search for an item by name.
>
> GitHub: <https://github.com/wrjones104/ap-tracker/releases/latest>
> Play Store: <https://play.google.com/store/apps/details?id=com.jones.aptracker>
> ```

> **Play Console — What's New Copy-Paste:**
> ```markdown
> • New Inventory screen: open a slot to see each item it has received once, with how many. Sort by most recent, by count, or A–Z, or search by name.
> ```

> **GitHub Release Copy-Paste:**
> ```markdown
> ### Added
> - Slot Details → Inventory: each item a tracked slot has received, once, with its count. Sorts by Recent, Count or A–Z, searches by item name, uses the Activity colours, and updates live (#465, PRs #509, #512).
>
> ### Changed
> - The View History card now reads "Every item as it arrived, newest first", so the two cards are told apart.
>
> ### Notes
> - Counts use the server's per-item total, so they survive the 90-day history purge for any item with a copy still in the window. Items wholly past it are missing on a rebuilt cache (#510).
> - App-only; works with server 1.18.0 (live).
> ```

### Added
- **Inventory**: Slot Details has an Inventory screen: each item a slot has received, once, with its count, sortable by recent, count or A–Z, and searchable. PRs #509, #512.

---

## [1.14.0] - 2026-10-28

_Snooze From Anywhere_

> **Discord Copy-Paste:**
> ```markdown
> # **Archipelago Alerts 1.14.0**
>
> • **Snooze from any notification.** The Snooze buttons now show up even when the app is closed, not just while it's open.
> • **Widgets keep up.** The Recent Items widget and History update as soon as a notification arrives.
>
> GitHub: <https://github.com/wrjones104/ap-tracker/releases/latest>
> Play Store: <https://play.google.com/store/apps/details?id=com.jones.aptracker>
> ```

> **Play Console — What's New Copy-Paste:**
> ```markdown
> • Snooze buttons now show on every notification, even when the app is closed.
> • The Recent Items widget and History update as soon as a notification arrives.
> ```

> **GitHub Release Copy-Paste:**
> ```markdown
> ### Added
> - The app asks for data-only pushes and draws every notification itself, so Snooze actions show in the background too (#501, PR #505).
> - A push that carries its items and hint changes is stored directly when it follows on from local history; otherwise the app syncs as before (#416, PR #505).
>
> ### Changed
> - The Recent Items widget redraws after every stored push.
> - A logged-out device stays silent instead of showing pushes meant for its old account.
>
> ### Compatibility
> - Needs server 1.18.0 (live) for pushes to carry their items; with no payload the app syncs as 1.13.4 does. `DATA_ONLY_PUSH=0` on the server turns data-only pushes off.
> ```

### Added
- **Snooze From Any Notification**: The app draws every notification itself, so Snooze buttons show in the background too. PR #505.

### Changed
- **Widgets Keep Up**: A notification brings its new items and hints, and the app stores them at once when nothing is missing. PR #505.

---

## [1.13.4] - 2026-10-22

_Slots Right Away, Safer Saves_

> **Discord Copy-Paste:**
> ```markdown
> # **Archipelago Alerts 1.13.4**
>
> • **Your slots show up right away.** Open the app and the Rooms tab lists your slots at once, instead of saying "No slots tracked" for a moment.
> • **Manage Slots plays nice with your other devices.** Saving it no longer undoes slots you tracked or dropped on another phone while it was open.
> • **No accidental wipe.** Tapping Save before the slot list finished loading could untrack every slot in the room. It can't anymore.
>
> GitHub: <https://github.com/wrjones104/ap-tracker/releases/latest>
> Play Store: <https://play.google.com/store/apps/details?id=com.jones.aptracker>
> ```

> **Play Console — What's New Copy-Paste:**
> ```markdown
> • Rooms shows your slots right away when the app opens.
> • Manage Slots no longer undoes slot changes made on another device.
> • Tapping Save before the slot list loads no longer untracks every slot.
> • A failed slot save now tells you, instead of saying it saved.
> ```

> **GitHub Release Copy-Paste:**
> ```markdown
> ### Changed
> - Rooms paints tracked slots from the saved roster on a cold start; the empty-room message waits for a real list (#483, PR #492).
> - Full slot-settings saves wait for the server's roster, so a saved copy cannot write back stale settings (PR #492).
>
> ### Fixed
> - Manage Slots applies its edits to the current tracked set instead of replacing it with its snapshot; modes go only for slots added or changed (#477, PR #497).
> - Manage Slots refuses to save before its list has loaded. On 1.13.3 that sent an empty set and untracked every slot in the room (PR #497).
> - A rejected Manage Slots save shows an error, and local history is pruned only after the server accepts the save (PR #497).
> - A malformed saved roster is deleted instead of read, so it cannot crash every cold start (PR #492).
> - The paged item feed holds the sync lock, so a rule change cannot leave stale ignore flags on its rows (#481, PR #495). The pager is dormant today.
>
> ### Compatibility
> - App-only. No server change; works with server 1.16.0 and later.
> ```

### Changed
- **Your Slots Right Away**: Rooms paints your slots from the last list the phone saved, so they appear at once on a cold start. PR #492.

### Fixed
- **Manage Slots Respects Your Other Devices**: Manage Slots saves only the changes made on screen, so slots changed on another device stay as they are. PR #497.
- **No Accidental Untracking**: Save waits for the slot list to load, and a save the server rejects shows an error instead of a confirmation. PR #497.

---

## [1.13.3] - 2026-10-20

_Faster Activity, Smarter Ignore Rules_

> **Discord Copy-Paste:**
> ```markdown
> # **Archipelago Alerts 1.13.3**
>
> • **Activity opens right away.** Your recent items are there the moment you open the app, with no spinner to wait through.
> • **Ignoring an item now hides the ones you already got.** Add an ignore rule and older copies of that item disappear from Activity and the widget too, not just new ones.
> • **Uses less data.** The app's background check-ins are smaller, so it's easier on your data plan.
> • **Fixed:** long game names no longer hide how long ago a slot got its last item, and the app no longer freezes if you close the Cheese Tracker list while it's adding rooms.
>
> GitHub: <https://github.com/wrjones104/ap-tracker/releases/latest>
> Play Store: <https://play.google.com/store/apps/details?id=com.jones.aptracker>
> ```

> **Play Console — What's New Copy-Paste:**
> ```markdown
> Activity now opens instantly with your saved history.
>
> Ignore and whitelist rules now also apply to items you already received.
>
> Uses less data: the Milestones widget refreshes in one request, and room checks skip the download when nothing changed.
>
> Also fixed: long game names no longer hide the time since the last item, and the Cheese rooms sheet can no longer freeze the app mid-import.
> ```

> **GitHub Release Copy-Paste:**
> ```markdown
> ### Changed
> - The Milestones widget fetches every slot's groups in one `GET /users/me/threshold-groups` call (server 1.15.0+), falling back per slot on a 404; a failed refresh backs off. Closes #418, PRs #461/#462.
> - A 5 MB OkHttp cache revalidates `users/me/tracked-slots` with ETag/304 (server 1.15.1+) and is cleared on logout. Closes #417, PR #467.
> - Activity paints from a saved roster on a cold start, then refreshes. Closes #468, PR #471.
>
> ### Fixed
> - Cached items are re-flagged from `GET /history/filter-flags` (server 1.16.0+) after an ignore or whitelist change, once after this update, and on pull-to-refresh. Closes #464, PRs #472/#473.
> - Rooms & Slots: the game name shortens and the last-item time always shows. Closes #469, PR #476.
> - Cheese rooms sheet: during an import, swiping it away is blocked and Back shows it again, so no invisible dialog blocks taps. Closes #456, PR #478.
>
> ### Removed
> - The unused `HistoryRepository.refreshItemHistory()`. Closes #474, PR #479.
>
> ### Compatibility
> Needs server 1.16.0 (live) for the #464 repair. On older servers the batch and 304 paths fall back, and the repair retries later.
> ```

### Changed
- **Activity Opens Instantly**: Activity shows your saved history at once on open, then refreshes. Closes #468.
- **Uses Less Data**: The Milestones widget refreshes in one request, and room checks skip the download when nothing changed. Closes #418, closes #417.

### Fixed
- **Ignore Rules Cover Old Items**: Ignore and whitelist rules now also apply to items already on your phone. Closes #464.
- **Game Names Keep the Time Visible**: A long game name on Rooms & Slots no longer hides when the slot last got an item. Closes #469.
- **Cheese Import Can't Freeze the App**: Closing the Rooms on Cheese Tracker list while it adds rooms no longer leaves the app unresponsive. Closes #456.

---

## [1.13.2] - 2026-10-08

_My Slots and Steadier Widgets_

> **Discord Copy-Paste:**
> ```markdown
> # **Archipelago Alerts 1.13.2**
>
> • **My slots.** Manage Slots has a My slots filter, and each slot's page has a Stop tracking button at the bottom. No more scrolling a 2,000-slot async to untick yours.
> • **Widget taps** bring up the app you already have open, on the right tab, instead of stacking another copy.
> • **Uses less battery:** the background check for missed notifications runs every 3 hours instead of every 15 minutes. Notifications are still instant.
> • **Fixed:** the Rooms on Cheese Tracker list scrolls so its buttons stay reachable, and the app no longer closes on launch on some phones.
>
> GitHub: <https://github.com/wrjones104/ap-tracker/releases/latest>
> Play Store: <https://play.google.com/store/apps/details?id=com.jones.aptracker>
> ```

> **Play Console — What's New Copy-Paste:**
> ```markdown
> New: a My slots filter in Manage Slots, and a Stop tracking button on each slot's page.
>
> Widget taps now bring up the app you already have open, on the right tab.
>
> Uses less battery: the background check for missed notifications runs every 3 hours instead of every 15 minutes.
>
> Also fixed: the Rooms on Cheese Tracker list now scrolls, and the app no longer closes on launch on some phones.
> ```

> **GitHub Release Copy-Paste:**
> ```markdown
> ### Added
> - "My slots" chip in Manage Slots lists only tracked slots, plus any ticked but not yet saved. Refs #438.
> - "Stop tracking this slot" at the bottom of slot details, behind a confirmation that says when it releases a Cheese claim. It reads the tracked set from `users/me/tracked-slots`. Closes #438.
>
> ### Changed
> - The periodic `HistorySyncWorker` runs every 3 h (30 min flex, 5 min exponential backoff) instead of 15 min. A network-free `WidgetRedrawWorker` keeps the Recent Items "Xm ago" labels current every 15 min while that widget is placed. Closes #415.
> - `MainActivity` is `singleTop`, and widget and notification targets unwind the nav stack to home first. Closes #428.
>
> ### Fixed
> - The Rooms on Cheese Tracker sheet opens fully, its list scrolls, and its buttons stay pinned. Closes #449.
> - Material You colours fall back to the app's own scheme on `Resources.NotFoundException`. Closes #442.
>
> ### Note
> App-only release; no server change needed (prod runs 1.14.5). The widget trampoline crash (#441) is not in this release.
> ```

### Added
- **My Slots**: A My slots filter in Manage Slots and a Stop tracking button on each slot's page. Closes #438.

### Changed
- **Widget Taps Open the Right Place**: A widget tap reuses the open app and lands on the right tab from any screen, instead of stacking a new copy. Closes #428.
- **Uses Less Battery**: The background check for missed notifications runs every 3 hours instead of every 15 minutes. Closes #415.

### Fixed
- **Rooms on Cheese Tracker Scrolls**: The list of rooms waiting on Cheese Tracker scrolls, so Add and Not these stay reachable. Closes #449.
- **Launch Crash on Some Phones**: The app no longer closes on launch on phones that are missing some system colours. Closes #442.

---

## [1.13.1] - 2026-10-05

_Lighter and Quieter_

> **Discord Copy-Paste:**
> ```markdown
> **App 1.13.1 is out**
>
> • **Uses far less data.** Notifications no longer re-download your whole hint history.
> • **No surprise sync messages.** Opening the app only mentions Cheese when a slot was moved to Watching.
> • **The Milestones widget won't freeze** the app when you tap refresh on a slow connection.
> • **Fixed:** failed room deletes and archives now show an error, saving room passwords works again after a backup restore, and push token changes reach the server even with the app closed.
>
> GitHub: <https://github.com/wrjones104/ap-tracker/releases/latest>
> Play Store: <https://play.google.com/store/apps/details?id=com.jones.aptracker>
> ```

> **Play Console — What's New Copy-Paste:**
> ```markdown
> Uses much less data: notifications no longer re-download your whole hint history.
>
> Opening the app no longer shows a Cheese sync message unless a slot was moved to Watching.
>
> Refreshing the Milestones widget can no longer freeze the app.
>
> Also fixed: failed room actions now show an error, saving room passwords works again after a backup restore, and push token changes reach the server even with the app closed.
> ```

> **GitHub Release Copy-Paste:**
> ```markdown
> ### Changed
> - Pushes and the background sync no longer download the full hint history; the delta sync carries new hints and found-status changes. The full download runs only on pull-to-refresh and after ignore/whitelist changes. Closes #411.
> - The automatic Cheese sync on open is silent unless slots were demoted or rooms unlisted, waits up to 3 min for the server, and runs at most once per 10 min per process. The manual sync button is unchanged. Refs #400.
>
> ### Fixed
> - The Milestones widget refresh runs in `MilestonesRefreshWorker` instead of inside the 10 s widget broadcast, so it cannot ANR. Closes #397.
> - Room delete, edit, archive and restore check the response, show an error on a 4xx/5xx, and still refresh the list. Closes #391.
> - `ap_passwords.xml` is excluded from backup, and an unreadable password store is recreated instead of failing silently. Closes #396.
> - A rotated FCM token is registered by `DeviceRegistrationWorker`, which retries on network errors, 5xx, 408 and 429. Closes #392.
> - Android lint passes again (`NewApi` false positives in `AppExitReporter`). Closes #393.
>
> ### Note
> App-only release. Works with server 1.13.0 or later; dead-token recovery needs server 1.14.1, and prod runs 1.14.3.
> ```

### Changed
- **Less Background Data**: A notification fetches only what changed instead of downloading every hint again. Closes #411.
- **Quieter Cheese Sync on Open**: The automatic sync on open stays silent unless it moved a slot or a room left your Cheese dashboard. Refs #400.

### Fixed
- **Milestones Widget Refresh**: Refreshing the Milestones widget no longer freezes the app on a slow connection. Closes #397.
- **Errors on Room Actions**: A failed delete, rename, archive or restore now shows an error instead of looking ignored. Closes #391.
- **Room Passwords After a Restore**: Saving room passwords works again on a phone restored from a backup. Closes #396.
- **Push Token Changes**: A new push token Firebase issues in the background reaches the server even with the app closed. Closes #392.

---

## [1.13.0] - 2026-10-01

_Notifications That Follow You_

> **Discord Copy-Paste:**
> ```markdown
> **App 1.13.0 is out**
>
> • **Notifications after a phone switch.** If your new phone stopped getting notifications, this fixes it the next time you open the app.
> • **Sheets fit the screen.** The item, filter and hint sheets scroll, and the ignore-rule search stays above the keyboard.
> • **Rotation keeps your place.** Open dialogs and sheets stay open when you turn the phone.
> • **Fixed:** long game names squashing the Group label, same-named slots in different rooms sharing one Activity chip, and "Added 0 rooms" when an import linked a room you already had.
>
> GitHub: <https://github.com/wrjones104/ap-tracker/releases/latest>
> Play Store: <https://play.google.com/store/apps/details?id=com.jones.aptracker>
> ```

> **Play Console — What's New Copy-Paste:**
> ```markdown
> Notifications keep working after you move to a new phone or restore from a backup.
>
> Sheets scroll and fit the screen, and the ignore-rule search stays above the keyboard.
>
> Open dialogs stay open when you rotate the phone.
>
> Also fixed: long game names squashing labels, same-named slots in different rooms sharing one Activity filter, and import messages that said "Added 0 rooms".
> ```

> **GitHub Release Copy-Paste:**
> ```markdown
> ### Changed
> - The Cheese suggestions banner shows on an empty room list, and the first "Not these" says hidden rooms are under Me > Integrations. Refs #378.
> - Import messages count rooms the import linked (`relinked`) and name rooms another tracker owns (`linked_elsewhere`). Closes #359; app half of #332.
> - A token Firebase rotates is registered straight away instead of at the next launch. #392 tracks making that survive the app being stopped.
>
> ### Fixed
> - On `410 fcm_token_unregistered` from `POST /devices`, the app deletes its FCM token, fetches a fresh one and registers again, once per launch. Backups and device transfers no longer carry Firebase's cached token. Closes #364.
> - `MainActivity` handles rotation and size changes itself, so open dialogs and sheets survive. Closes #344.
> - The item, filter and hint sheets scroll. Closes #368.
> - The ignore and whitelist rule sheets scroll as one list with Cancel and Add pinned, keeping the search field above the keyboard. Closes #371.
> - A long game name wraps in its own chip beside the Group label. Closes #377.
> - Activity filter chips are per room and slot, with the room name added when names collide. Closes #376.
> - A failed Cheese hide shows an error instead of silently doing nothing.
> - Release builds no longer log HTTP traffic: `HttpLoggingInterceptor` is `BODY` only when `BuildConfig.DEBUG`, and `Authorization` is redacted. Closes #398.
>
> ### Note
> Works with server 1.13.0 or later. Dead-token recovery and the linked-room count need server 1.14.1, which is live.
> ```

### Changed
- **Cheese Rooms on an Empty List**: Untracked Cheese rooms are offered even with no rooms yet, and the first hide says where hidden ones go. Part of #378.
- **Clearer Import Messages**: An import says "Linked 1 room" for a room you already had, and names rooms another tracker covers. Closes #359.

### Fixed
- **Notifications After a Phone Switch**: A phone restored from a backup or transfer gets a fresh push token instead of silently missing notifications. Closes #364.
- **Sheets Fit the Screen**: The item, filter and hint sheets scroll, so long names no longer push buttons off-screen. Closes #368.
- **Search Above the Keyboard**: Adding an ignore or whitelist rule keeps the search field visible with the keyboard up. Closes #371.
- **Rotation Keeps Your Place**: Rotating the phone keeps open dialogs and sheets, and what you typed in them. Closes #344.
- **Long Game Names Fit**: A long game name in Ignored Items or Whitelist wraps instead of squashing the Group label. Closes #377.
- **One Chip Per Room**: Same-named slots in different rooms each get their own Activity filter chip. Closes #376.
- **Quieter Network Logging**: Release builds no longer write network traffic, including your sign-in token, to the device log. Closes #398.

---

## [1.12.0] - 2026-09-11

_Cheese Rooms Ask First_

> **Discord Copy-Paste:**
> ```markdown
> **App 1.12.0 is out**
>
> • **Cheese rooms are invitations now.** Rooms you claim on Cheese show up as suggestions, and you pick which ones to add. Tap the Cheese button on the Rooms screen to see what is waiting.
> • **Per-room sharing.** Choose which of your rooms mirror to Cheese Tracker, instead of all or nothing.
> • **Fixed:** signing in with Discord after using the app as a guest no longer loses the rooms you added.
>
> If new Cheese rooms stopped appearing for you today, this is the update that fixes it.
> ```

> **Play Console — What's New Copy-Paste:**
> ```markdown
> Cheese Tracker rooms are invitations now. Rooms you claim on Cheese are offered as suggestions, and you pick which ones join your library instead of them appearing on their own.
>
> You can also choose per room whether it mirrors to Cheese Tracker, rather than all or nothing.
>
> Fixed: signing in with Discord after using the app as a guest no longer loses the rooms you added.
> ```

> **GitHub Release Copy-Paste:**
> ```markdown
> ### Added
> - Cheese Tracker suggestions. Trackers on your Cheese dashboard that are not yet rooms are offered through a sheet on the Rooms screen rather than being imported by the sync. Backed by `GET /integrations/cheese/available`, with import and dismiss beside it. A dismissal is remembered and can be undone by reopening the sheet with dismissed entries included.
> - Per-room Cheese linking. Each room decides for itself whether it mirrors to Cheese, through `PUT /rooms/<id>/cheese_link`, instead of the account-wide behaviour it replaces. The add-room dialog carries the matching choice, seeded from a stored default.
>
> ### Changed
> - Cheese no longer adds or removes rooms on its own. The app owns the room library; Cheese offers and the user accepts. See #323.
> - Cheese controls leave the interface when the account is disconnected, rather than lingering with nothing behind them.
> - Connect and manual sync say when they are running instead of appearing to do nothing.
>
> ### Fixed
> - A guest upgrading to Discord lost the rooms they had already added.
> - The stashed guest session expired in a way that caused the loss it existed to prevent.
> - The suggestions sheet opened on whichever tab happened to be showing rather than the one the user asked from, and could be dismissed mid-import leaving the work half done.
>
> ### Note
> Requires server 1.13.0 or later. The suggestions endpoints do not exist on earlier servers, and on 1.13.0 without this app update newly claimed Cheese rooms have no way to reach your library.
> ```

### Added
- **Cheese Tracker Suggestions**: A sheet on the Rooms screen offering dashboard trackers that are not yet rooms. Import or dismiss in bulk; a dismissal is remembered and reversible.
- **Per-Room Cheese Linking**: `PUT /rooms/<id>/cheese_link` per room, plus the matching choice in the add-room dialog seeded from a stored default.

### Changed
- **Cheese Leaves The Interface When Disconnected**: Controls for an account that is not connected no longer linger with nothing behind them.
- **Connect And Sync Say When They Are Running**: Both report progress rather than appearing to do nothing until they finish.

### Fixed
- **Guest Upgrade Lost The User's Rooms**: Signing in with Discord after using the app as a guest discarded the rooms already added.
- **The Stash Expiry Caused The Loss It Guarded Against**: The stashed guest session could expire in exactly the window it existed to cover.
- **The Suggestions Sheet Opened On The Wrong Tab**: It followed whichever tab was showing rather than the one the user asked from, and could be dismissed mid-import.

---

## [1.11.0] - 2026-09-08

_Templates Do The Repetitive Part_

> **Discord Copy-Paste:**
> ```markdown
> **App v1.11.0 and Server v1.12.0 are out.**
>
> 📌 **Apply a pile of templates at once** — tick as many saved templates as you want on a slot and they all become milestone groups in one go.
>
> 🤖 **Or let them apply themselves** — switch a template to automatic and it lands on every new slot you play for that game.
>
> 🎮 **Templates for any game** — you don't have to be playing it, and there's a + button on Me > Milestone Templates now.
>
> 👁️ **Playing or Watching right away** — brand new rooms offer the choice immediately instead of after the first Cheese sync.
>
> 🔇 **Server-side:** hints whose location was already found no longer set off an alert.
>
> Plus sign-in fixes: logging in no longer clears your local data.
>
> Grab it: <https://play.google.com/store/apps/details?id=com.jones.aptracker>
> ```

> **Play Console — What's New Copy-Paste:**
> ```markdown
> New: apply several milestone templates to a slot at once, or set one to apply automatically to new slots.
>
> New: build a template for any game, straight from Me > Milestone Templates.
>
> New: brand new rooms offer Playing or Watching right away.
>
> Fixed: signing in no longer clears your local data.
>
> Fixed: no more login loop when secure storage fails.
>
> Fixed: the template editor now loads items for a game you have not played.
> ```

> **GitHub Release Copy-Paste:**
> ```markdown
> ### Added
> - Apply Templates sheet on the Milestones card and its empty state: tick any number of saved templates and each becomes its own milestone group, posted through `POST /rooms/<id>/slots/<slot_id>/threshold-groups/bulk` in one transaction. Rows state what they will add and cannot be ticked when they would add nothing usable.
> - Auto-apply: a template can be switched to "apply automatically" and is then added server-side to new slots the user plays for that game. Forward-only by construction.
> - Milestone templates can be created from Me > Milestone Templates via a + action and an empty-state button, instead of only by bookmarking an existing group on a slot. Fixes #270.
> - The template game picker lists the user's tracked games first, then every game with a server datapackage, with a search box over both. Uses the existing `GET /games`.
>
> ### Changed
> - The Add button on the Milestones card is a two-item menu ("New milestone group" / "Apply templates"); the bookmark icon that was the only door to multi-apply is gone.
> - Manage Templates explains "Apply automatically" once in the tips banner rather than under every card.
> - The Playing/Watching picker is offered on a room that has not linked to Cheese Tracker yet, and its captions describe what saving will do instead of asserting a claim. Fixes #314.
> - The watched-slot eye is gated on track mode alone, so a slot set to Watching before a room links carries it.
> - `GET /games` results are held for the session; three screens were refetching on every entry.
>
> ### Fixed
> - Deleted `UnauthorizedAuthenticator`, which called `SessionManager.logout()` on any 401 from below the application interceptors, making the `hasCredential` guard unreachable and wiping the local database during the sign-in window. Fixes #311.
> - `SnoozeReceiver` fired `setGlobalSnooze` with no credential check; it now returns before `goAsync()` when there is no token.
> - Push-triggered sync called `/users/me/tracked-slots` while logged out, and a forced logout never unregistered the FCM token. FCM registration is ordered after invalidation. Fixes #308.
> - `TokenManager` was not a singleton, so its in-memory fallback was per-instance and a failed `EncryptedSharedPreferences` produced a login loop. Fixes #306.
> - `fetchGameAvailableItems` exposes a loading flag and raises an error when a remote fetch leaves the item list empty, so the template editor for an unplayed game no longer opens silently empty.
>
> ```

### Added
- **Apply Templates Sheet**: Tick several templates and each becomes its own milestone group. Every row says up front what it will add, or why it cannot.
- **Auto-Apply Templates**: A template switched to automatic is added to new slots you play for that game. Existing slots are left alone.
- **Create Templates From The Templates Screen**: A + action and a matching empty-state button on Me > Milestone Templates. Pick the game, then the usual editor opens.
- **Any Game In The Template Picker**: Your own games first, then every game the server has data for, with a search box over both.

### Changed
- **The Slot Picker Says What Saving Will Do**: Captions no longer report a claim that has not been made, or assert ownership on a room with no Cheese data behind it.
- **The Watched Eye Appears Before A Room Links**: Setting a slot to Watching pre-link is what stops the catch-up claiming it, so the row now carries the eye that explains it.
- **The Game List Is Fetched Once Per Session**: Three screens were refetching it on every entry. The picker also shows a spinner instead of flashing an empty state.

### Fixed
- **Signing In Could Clear The Local Database**: A 401 during the sign-in window ran a full logout. The authenticator that bypassed the guard against that is gone.
- **Push-Triggered Sync Ran While Logged Out**: It called the API with no credential, and a forced logout never unregistered the push token.
- **Login Loop When Secure Storage Failed**: TokenManager was not a singleton, so its in-memory fallback was per-instance and the token never stuck.
- **Empty Item List For A Game You Have Not Played**: The template editor opened with nothing to search and no sign it was loading. It shows progress now, and reports a failed fetch.

---

## [1.10.0] - 2026-08-31

_Rooms And Slots Are One Place Now_

> **Discord Copy-Paste:**
> ```markdown
> **App v1.10.0 is out.**
>
> 📂 **Rooms and Slots are one tab** — tap a room to expand it to its slots. Manage Slots is right there, and Room Activity moved to the overflow menu.
>
> 👀 **Playing or Watching, per slot** — follow a slot you don't own without claiming it on Cheese Tracker, and never take one out from under someone by accident.
>
> 📐 **Comfortable or Compact** — a new density setting, and slot rows down from four lines to two.
>
> 🐛 **Crash reporting** — on by default, off in Settings > Privacy.
>
> Also fixed: the widget refresh buttons (dead in every release build until now), shared milestone templates that would not import into a different build, and the Triggered badge collapsing into a vertical strip.
>
> GitHub: <https://github.com/wrjones104/ap-tracker/releases/latest>
> Play Store: <https://play.google.com/store/apps/details?id=com.jones.aptracker>
> ```

> **Play Console — What's New Copy-Paste:**
> ```markdown
> New: Rooms and Slots are one tab. Tap a room to expand it to its slots.
>
> New: Playing or Watching per slot, so you can follow a slot without claiming it on Cheese Tracker.
>
> New: Comfortable or Compact layout density, and shorter slot rows.
>
> New: crash reporting, with an off switch in Settings > Privacy.
>
> Fixed: widget refresh buttons, the Triggered badge wrapping vertically, cramped Slot Details columns, and back arrows in right-to-left languages.
> ```

> **GitHub Release Copy-Paste:**
> ```markdown
> ### Added
> - Per-slot `Playing` / `Watching` control in Cheese-linked rooms. Watching is alerts-only: never written to Cheese, never unclaimed by the sync. A slot held by someone else starts on Watching with Playing disabled and the holder named.
> - Layout density setting (Comfortable / Compact), stored per device and applied through the app's layout metrics. Honoured by the rooms screen today.
> - Firebase Crashlytics, plus reporting of process terminations Crashlytics cannot see — a process killed while cached throws nothing, so the reason is read back on the next launch. Reports carry the device's RAM class. `Settings > Privacy > Send crash reports` gates all of it and clears unsent reports when switched off.
>
> ### Changed
> - The Slots tab is gone; a room card expands to its slots in place. Three tabs instead of four. The old slots destination is still accepted and routed to Rooms.
> - Slot rows are two lines instead of four. Only the word 'checks' left the visible text, and it is restored for screen readers.
> - A suspended room expands like any other, with the revive prompt at the top instead of a dialog.
> - Connect and manual sync wait for the sync to finish before reporting.
> - The `minified` build type is no longer `isDebuggable`. AGP ran R8 in debug mode for it, which skipped obfuscation entirely, so the variant could catch classes being removed but nothing caused by renaming — most of what it exists for.
>
> ### Fixed
> - Both Glance widget refresh buttons were dead in every minified build. `glance-appwidget` ships a member-less `-keep public class * extends ...ActionCallback`, so R8 kept the class name and stripped the constructor `Class.forName(...).getDeclaredConstructor()` needs. Third occurrence of this pattern after `InputMerger` and `ComponentRegistrar`; see #296.
> - Milestone template share strings were built from obfuscated field names, and the format-version field was deleted outright — R8 constant-folded it from the single construction site. The DTOs are private, so the blanket keep over `network.**` (public classes only) never covered them. Fixed with `@SerializedName` plus a keep rule for annotated fields; gson 2.8.5 arrives transitively via `converter-gson:2.9.0` and ships no consumer rules of its own.
> - `ThresholdGroupRow` measured the milestone name unweighted, so it claimed the row and wrapped the Triggered badge one character per line.
> - The Slot Details hero columns had no `horizontalArrangement`.
> - `Icons.Filled.ArrowBack` → `Icons.AutoMirrored.Filled.ArrowBack` across 7 call sites in 6 files, plus OpenInNew, ViewList, KeyboardArrowRight, Help and Send. `LocalLifecycleOwner` moved to `androidx.lifecycle.compose`; `lifecycle-runtime-compose` added at 2.8.7.
> - Reordering is disabled while a search is active — reorder writes back by position into the unfiltered list.
> - The rooms hero banner is pinned above the list rather than being its first item, which also removed an off-by-one from the reorder maths.
> - The datapackage fallback for a backend without per-game name tables was effectively unreachable, so the app retried for ~14s and then showed raw IDs for the session.
> ```

### Added
- **Playing And Watching, Per Slot**: Watching means alerts only: the slot is never written to Cheese and the sync never unclaims it. A slot someone else holds starts on Watching.
- **Layout Density**: Comfortable or Compact, under Settings, stored per device. The rooms screen honours it today, the rest to follow.
- **Crash And Memory Reporting, With An Opt-Out**: Crash reports plus the process kills Crashlytics cannot see, tagged with the device's RAM class. One switch in Settings > Privacy gates all of it.

### Changed
- **Rooms Absorbs Slots**: Three tabs instead of four. A room card expands to its slots rather than linking away, and the rename dialog is rename and icon only.
- **Two-Line Slot Rows**: Game and last activity share a line; check progress moved to a column you can scan straight down.
- **A Suspended Room Opens Instead Of Interrupting**: It expands like any other room now, with the revive prompt at the top rather than in a dialog that hijacks the tap.
- **Connect And Sync Report Only When They Are Done**: Both wait for the sync to finish before reporting, instead of reading the profile while the counts are still moving.

### Fixed
- **Widget Refresh Buttons Did Nothing**: Both widgets' refresh buttons were dead in every released build and the tap was silently dropped. Debug builds were fine, which is why it went unseen.
- **Shared Milestone Templates Were Not Portable**: A template share string only imported into the exact build that wrote it. The format is stable now and survives an app update.
- **Triggered Badge Collapsed Into A Vertical Line**: A long milestone name claimed the whole row and squeezed the badge to one character per line. The name now ellipsizes instead.
- **Slot Details Columns Ran Together**: The GAME/ROOM and STATUS/LAST ACTIVITY pairs had no gap, so a value filling its half ran straight into the next column.
- **Back Arrows Pointed The Wrong Way In RTL Layouts**: Six screens used the non-mirrored arrow. Swept those and every other icon with the same problem.
- **Reordering While Searching Moved The Wrong Rooms**: Reorder writes back by position into the unfiltered list, so on a filtered list it moved the wrong rooms. Disabled while a search is active.
- **The Hero Banner Scrolled Away And Vanished On No Results**: It was the first list item rather than pinned above the list, so it scrolled off and disappeared when a search matched nothing.
- **Raw IDs After A Backend Rollback Or Staged Rollout**: The fallback for a backend without per-game name tables was unreachable, so item names stayed raw ID numbers for the rest of the session.

---

## [1.9.1] - 2026-08-28

_The Console Shows Names, Not Numbers_

> **Discord Copy-Paste:**
> ```markdown
> **Archipelago Alerts v1.9.1 is out!**
>
> 🔤 **The console shows names again** — items, locations and players were printing as raw ID numbers. They resolve properly now, and player names appear the moment you connect.
>
> ⚡ **Faster, and it works offline** — each game's name list is stored on your device now. Reopening a room you have visited before needs no download at all, so the console is readable even on a bad connection.
>
> 🔧 **Show Finished stays put** — upgrading to 1.9.0 could quietly flip My Slots over to showing finished slots. Your choice now carries across properly and follows your account, not just one device.
>
> Grab it on Google Play: <https://play.google.com/store/apps/details?id=com.jones.aptracker>
> ```

> **Play Console — What's New Copy-Paste:**
> ```markdown
> Fixed: the console was showing raw ID numbers instead of item, location and player names. Names now appear as soon as you connect.
>
> Improved: each game's name list is stored on your device, so reopening a room you have visited before loads instantly and works without a connection.
>
> Fixed: upgrading could silently switch My Slots to showing finished slots. Your Show Finished choice now carries over correctly and follows your account.
> ```

> **GitHub Release Copy-Paste:**
> ```markdown
> ### Added
> - On-device datapackage cache (`cached_game_datapackages`, Room migration 24 → 25), keyed by Archipelago's per-game checksum. Because a checksum is a content hash, rows never expire and two rooms running the same game share one entry.
>
> ### Changed
> - Player names and slot → game mapping are now built from the Archipelago handshake (`RoomInfo.datapackage_checksums`, `Connected.players`, `Connected.slot_info`) instead of a separate API call, so player names render before any ID table loads. `Connected.players` is filtered to the connecting client's own team, since slot numbers restart at 1 per team.
> - ID tables are fetched from the new `GET /datapackage/checksum/<checksum>` endpoint, cache first. Transient failures retry with backoff and partial results are published rather than discarded; the map is never reset to null. A 404 is not retried -- it means the backend does not hold that package -- and anything still unresolved after that falls back to `GET /rooms/<id>/datapackage`, which covers a backend older than this build.
> - The connecting slot's own game and the generic `Archipelago` package are fetched in the first batch, so in a large async the lines about your own slot become readable before the rest of the room lands.
> - Autocomplete no longer carries the console's ID tables as a passenger.
>
> ### Fixed
> - Console rendered raw IDs for items, locations and players. `_datapackage` was only populated by `fetchAutocompleteData`, whose call sites are all milestone/hint dialog `LaunchedEffect`s; `e8f56c5` (1.6.19) removed the eager load from `SlotDetailScreen`, leaving no path that ran on connect.
> - IDs from the generic `Archipelago` world (location -1 Cheat Console, -2 Server) now resolve via a fallback lookup against that package.
> - `migrateLegacyValue` was gated on `prefs.contains("ui_show_finished")`, which `HistoryViewModel` seeds from the server default on first profile fetch, making the migration unreachable for the existing install base and silently flipping My Slots on upgrade. The legacy value now wins, and `UserViewModel` syncs the carried-over value to the server.
> - `setFinishedDefinition` now rolls back the local store on a failed save, matching `updateSlotFinishedDefinition`.
>
> - A cached datapackage row that will not parse is treated as absent rather than as resolved, so it is refetched and overwritten. Counting it as done would have left that game showing raw IDs on that device permanently, since nothing expires these rows.
>
> ### Internal
> - Kotlin unit tests run in CI; new `DatapackageLookupTest` covers per-team slot scoping, per-game ID uniqueness, and generic-world fallback.
> - Removed the dead `UpdateGlobalPrefsRequest` model.
> ```

### Changed
- **On-Device Game Data Cache**: Item and location name tables are stored on the device, keyed by the checksum Archipelago assigns each game. Because that checksum is a content hash, a stored table can never go out of date, and two rooms running the same game share one copy. The console no longer waits on the network to become readable.
- **Names Resolve From The Room Connection**: Player names and each slot's game now come from the Archipelago handshake itself rather than a separate request, so they are current and appear with no delay. Multi-team rooms are handled correctly: slot numbers restart at 1 for each team, and only your own team's players are used.

### Fixed
- **Console Printed IDs Instead Of Names**: Nothing loaded the ID-to-name tables when the console connected. They were only fetched as a side effect of opening a milestone or hint dialog, so anyone who never opened one saw raw numbers for the entire session. Connecting now loads them directly, and a failed load is retried instead of leaving the console unreadable.
- **Show Finished Flipped On Upgrade**: The migration that carries your old slots-only “show finished” choice into the unified setting could not run, because the new key was already being filled in from the server before the migration looked for it. Since the old flag defaulted to hiding finished slots and the new one defaults to showing them, upgrading silently reversed the setting for anyone who had not touched it.
- **Finished Setting Could Drift From Your Account**: Changing the account-wide “Finished means” setting kept the new value on the device even when the save failed, so every screen filtered on a definition the server did not have. A failed save now rolls back.
- **Generic Archipelago Locations Showed As Numbers**: Locations belonging to Archipelago itself rather than to a game -- Cheat Console and Server -- were never resolvable, because they live in their own data package. The console now falls back to it.

---

## [1.9.0] - 2026-08-20

_You Decide What “Finished” Means_

> **Discord Copy-Paste:**
> ```markdown
> **Archipelago Alerts Android App v1.9.0 Released!**
>
> **New**
> • **You decide what "finished" means**: goaled, all checks, both, or either. Set it once in Settings, or override it for a single slot. Everyone starts on goaled, so nothing changes unless you want it to.
> • **Built for release-off rooms**: a slot that goaled but still has items to send no longer has to disappear from your lists.
> • **Check counts on slot cards**: see "215/375 checks" right in the list.
>
> **Improved**
> • Room headers now show how many slots are active vs finished, so you can tell when the filter is hiding something.
> • One "Show Finished" toggle now covers the slots list, history, and both widgets — including the Milestones widget, which used to ignore it.
>
> **Fixed**
> • A room no longer vanishes from My Slots the moment its last slot finishes.
> • "Copy settings to all slots" no longer wipes your per-slot "Suppress if I'm connected" overrides.
>
> GitHub: <https://github.com/wrjones104/ap-tracker/releases/latest>
> Play Store: <https://play.google.com/store/apps/details?id=com.jones.aptracker>
> ```

> **Play Console — What's New Copy-Paste:**
> ```markdown
> New: You choose what "finished" means - goaled, all checks, both, or either. Set it globally or per slot. Everyone starts on goaled, so nothing changes unless you want it to.
>
> New: Slot cards show check counts, and room headers show active vs finished slots.
>
> Fixed: A room no longer disappears from My Slots when its last slot finishes.
>
> Fixed: "Copy settings to all slots" no longer clears your per-slot connected-suppression overrides.
> ```

> **GitHub Release Copy-Paste:**
> ```markdown
> ### Added
> - User-defined "finished" definition: `goal`, `all_checks`, `both`, or `either`, as an account default with an optional per-slot override. Defaults to `goal`, so behavior is unchanged until a user opts in.
> - Slot cards show `checks_done / total_locations`, and room headers carry a persistent active/finished progress indicator.
> - Room DB migration 23 -> 24, storing both completion facts on history rows and the milestone cache so widgets can filter without a network call.
>
> ### Changed
> - The slots list and history feed now share one server-synced "show finished" toggle. The former slots-only local flag is migrated once, and only when it was explicitly set.
> - Status flags are Material vector icons rather than hardcoded emoji, and distinguish "goaled, still sending" from "fully done" (#262).
> - The Milestones widget honors the show-finished toggle (#268).
>
> ### Fixed
> - `applySlotSettingsToAll` cleared `suppress_connected` on every target slot. Both slot-preference write paths now build from a single `toPrefsRequest()` builder, since `serializeNulls()` means an omitted field arrives as an explicit null and clears the override (#261).
> - The slots list dropped a room entirely once every slot was filtered out, so a room vanished when its last slot finished. Search emptying a room still removes it; the finished filter no longer does.
> ```

### Added
- **Finished Definition Setting**: A new “Finished means” setting offers Goaled, All checks, Goaled + all checks, and Goaled or all checks. It lives in Settings under the finished-slot notification toggle, and every tracked slot can override it from that slot's settings sheet. It governs which slots are hidden by “Show Finished” across the slots list, history, hints, and both widgets.
- **Check Counts And Room Progress**: Slot cards show completed locations against the slot's total. Room headers carry a progress bar and an active-versus-finished count that is always present, whatever the finished filter is doing, so hidden slots are never a surprise.

### Changed
- **One “Show Finished” Toggle**: The slots list used to keep its own separate switch that lived only on that device, while history and the widgets used the account-wide one. They are now a single setting that follows you between devices. If you had set the old slots-only switch, its value carries over.
- **Status Icons Instead Of Emoji**: The finished flag on slots, players, and history rows is now a drawn icon rather than an emoji character. It renders the same on every device, screen readers can describe it, and it can tell “goaled, still sending” apart from “fully done” at a glance.
- **Milestones Widget Respects Show Finished**: The Milestones widget kept showing progress for slots the rest of the app had already hidden. It now follows the same toggle and the same definition as everything else.

### Fixed
- **Finished Rooms No Longer Disappear**: With finished slots hidden, a room vanished from My Slots entirely once every one of its slots was finished. The room now stays in the list with a note about what is hidden and a one-tap way to show it. Searching still removes rooms that do not match, which is what searching is for.
- **Copy Settings To All Slots Kept Your Overrides**: Using “copy settings to all slots” silently cleared the “Suppress if I'm connected” setting on every other slot in the room, with no sign anything had happened. All thirteen of the other preferences copied correctly; that one was left out of the list the copy was built from. The copy is now built from one place, so a preference cannot go missing from it again.

---

## [1.8.2] - 2026-08-17

_Milestone Group Progress_

> **Discord Copy-Paste:**
> ```markdown
> **Archipelago Alerts Android App v1.8.2 Released!**
>
> **Fixes**
> • **Item Group Milestones Show Progress**: Milestones built from item groups (Essences, Medals, and the like) sat at "Tracked on server" with an empty bar. They now show a real count and fill in like every other milestone.
> • **More Accurate Counts**: Progress no longer undercounts items that aged out of your history or were hidden by your ignore list.
>
> Pinned widgets pick this up on their own - no need to remove and re-add them.
>
> GitHub: <https://github.com/wrjones104/ap-tracker/releases/latest>
> Play Store: <https://play.google.com/store/apps/details?id=com.jones.aptracker>
> ```

> **Play Console — What's New Copy-Paste:**
> ```markdown
> Fixed: Milestones built from item groups now show real progress in the Milestones widget. They previously showed "Tracked on server" with an empty bar.
>
> Fixed: Milestone progress no longer undercounts items that aged out of your history or were hidden by your ignore list.
>
> Pinned widgets pick this up automatically.
> ```

> **GitHub Release Copy-Paste:**
> ```markdown
> ### Fixed
> - **Item-group milestone progress**: The Milestones widget left any requirement backed by a datapackage item group indeterminate and excluded it from the totals, so a milestone made entirely of groups rendered as "Tracked on server" with an empty bar. Group requirements now display real progress from the server's `acquired` count. Requires server 1.8.0.
> - **Undercounted progress on plain items**: counts now take `max(local history, server acquired)`. Local history is live but lossy — pruned by the retention window, and missing anything excluded by an ignore rule.
> ```

### Fixed
- **Item Group Milestone Progress**: The Milestones widget could not count requirements built from an item group, because it counts items by name on your device and an item group is not an item name. Those milestones sat at "Tracked on server" with an empty bar, and mixed milestones quietly left their groups out of the total. Progress for them now comes from the server.
- **Undercounted Progress**: Milestone progress is now the higher of what your device has in history and what the server counts. History is pruned after 90 days and leaves out anything an ignore rule hid, so it could report less progress than the milestone was actually credited with.

---

## [1.8.1] - 2026-08-16

_Widget Loading Fix_

> **Discord Copy-Paste:**
> ```markdown
> **Archipelago Alerts Android App v1.8.1 Released!**
>
> **Fixes**
> • **Widgets Load Again**: The home screen widgets added in 1.8.0 came up empty on the Play Store build and never filled in. They now load and refresh the way they were meant to.
> • **Manual Refresh Works Again**: Refreshing by hand now fetches new data straight away instead of leaving you to wait for the next background sync.
>
> If you pinned a widget on 1.8.0 and gave up on it, this is the update that makes it work - no need to remove and re-add it.
>
> GitHub: <https://github.com/wrjones104/ap-tracker/releases/latest>
> Play Store: <https://play.google.com/store/apps/details?id=com.jones.aptracker>
> ```

> **Play Console — What's New Copy-Paste:**
> ```markdown
> New: Recent Items home screen widget - see the latest items in your multiworld at a glance.
>
> New: Milestones home screen widget - track progress toward your goals with a bar for every tracked slot.
>
> New: Categorized notifications - give progression items, hints, and general alerts their own sounds and Do Not Disturb rules in Android settings.
>
> Widgets can be pinned to one room or all of them, renamed, resized, and simplified to taste.
> ```

> **GitHub Release Copy-Paste:**
> ```markdown
> ### Fixed
> - **Widgets never loaded in minified builds**: WorkManager failed with `NoSuchMethodException: androidx.work.OverwritingInputMerger.<init> []` before any worker ran. R8 full mode (the default since AGP 8) does not implicitly retain default constructors for `-keep` rules that carry no member spec, so it stripped the constructor WorkManager instantiates reflectively. `work-runtime` ships `-keep class * extends androidx.work.InputMerger`, but that rule is written for ProGuard-compat semantics. Added an explicit `<init>();` member spec to `proguard-rules.pro`.
> - **Every one-time WorkRequest failed before `doWork()`**: `WorkerWrapper.runWorker` skips input merging for periodic work, so the fault was scoped to `OneTimeWorkRequest` - the widget refresh in `RecentItemsWidget` and the foreground sync in `HistorySyncManager`. The 15-minute periodic sync in `MyApplication` still ran, so data arrived eventually but never on demand. `prodDebug` was unaffected because the debug build type never minifies, which is what hid this until it reached production.
>
> ### Changed
> - **New `minified` build type** (`./gradlew :app:assembleProdMinified`): `initWith(release)`, so it inherits the same R8 pipeline, resource shrinking, and proguard files, but is debuggable and debug-signed. Verified it reproduces the stripped constructor when the keep rule is removed, so this class of fault surfaces during testing rather than in the store build. It reuses the `.debug` application id because `google-services.json` only declares Firebase clients for `com.jones.aptracker` and `com.jones.aptracker.debug`, so it installs over `prodDebug`, and it borrows the debug manifest so `devMinified` can still reach `10.0.2.2` over cleartext.
> ```

### Fixed
- **Home Screen Widgets Not Loading**: Both widgets stayed empty on the Play Store build because the background job that fills them failed before it could start. Widgets pinned on 1.8.0 will start working on this update without needing to be removed and re-added.
- **On-Demand Sync**: Refreshing from the app or from a widget now pulls new data immediately. Previously these requests were dropped and only the automatic sync every 15 minutes brought anything in.

---

## [1.8.0] - 2026-08-16

_Home Screen Widgets & Notification Channels_

> **Discord Copy-Paste:**
> ```markdown
> **Archipelago Alerts Android App v1.8.0 Released!**
>
> **New Features & Improvements**
> • **Recent Items Widget**: See the latest items flowing through your multiworld right on your home screen.
> • **Milestones Widget**: Track progress toward your milestone goals at a glance, with a progress bar for every tracked slot.
> • **Categorized Notifications**: Alerts are now split into **Progression Items**, **Non-Progression Items**, **Hints**, and **General & System**, so you can give each its own sound, vibration, and Do Not Disturb rules in Android settings.
> • **Widget Customization**: Pin a widget to one room or all of them, give it a custom title, choose Standard or Compact text, and hide the milestone flags or item colour dots if you prefer a plainer look.
> • **Stays Current**: Widgets refresh in the background as new items arrive, and tapping one opens the app right where you were looking.
>
> GitHub: <https://github.com/wrjones104/ap-tracker/releases/latest>
> Play Store: <https://play.google.com/store/apps/details?id=com.jones.aptracker>
> ```

> **Play Console — What's New Copy-Paste:**
> ```markdown
> New: Recent Items home screen widget - see the latest items in your multiworld at a glance.
>
> New: Milestones home screen widget - track progress toward your goals with a bar for every tracked slot.
>
> New: Categorized notifications - give progression items, hints, and general alerts their own sounds and Do Not Disturb rules in Android settings.
>
> Widgets can be pinned to one room or all of them, renamed, resized, and simplified to taste.
> ```

> **GitHub Release Copy-Paste:**
> ```markdown
> ### Added
> - **Recent Items Home Screen Widget**: Glance-based widget with responsive small/medium/large layouts, item classification colours (Progression, Useful, Filler, Trap), and on-demand refresh.
> - **Milestones Home Screen Widget**: Shows milestone group progress per tracked slot - progress bar, acquired/required counts, and per-item breakdown - scoped to a single room or all active rooms.
> - **Android Notification Channels**: Push notifications are categorized into dedicated system channels under the "Game & Room Alerts" group (`channel_progression`, `channel_non_progression`, `channel_hints`, `channel_general`), enabling per-category sound, vibration, heads-up, and DND control.
> - **Widget Configuration**: Per-room scoping with a searchable room picker, optional custom widget titles on both widgets, Standard/Compact density presets, and toggles for the milestone flag emoji and the item colour dots.
> - **Deep Linking**: Tapping a widget opens the relevant Activity Feed or room screen, filtered to that room where applicable.
>
> ### Changed
> - **Milestone data moved out of the widget composition**: `MilestonesRepository` caches the tracked-slot roster and threshold-group definitions into Room (`cached_tracked_slots`, `cached_milestone_groups`, schema v23), refreshed by the sync layer. The widget reads local data only, so it renders immediately instead of blocking on a ~750 KB roster fetch plus one `threshold-groups` request per slot from inside `provideGlance`. Per-slot fetches now run in parallel, are coalesced across concurrent callers, and are skipped entirely when no Milestones widget is placed.
> - **Aggregated history tallies**: Added `HistoryDao.getItemCountsForRoom()` so milestone progress is computed from a grouped SQL count rather than loading every history row for a room.
> - **FCM channel routing**: `MyFirebaseMessagingService` routes incoming notifications to the resolved category channel and cleans up legacy channel registrations on startup.
> - **Room-specific widget queries**: Widgets pinned to a room query that room's history directly from SQLite rather than scanning a global window.
> - **Widget title and room-alias display decoupled**: Per-item room aliases now key off the widget's room scope rather than the header text, so setting a custom title no longer changes which aliases are shown.
> ```

### Added
- **Recent Items Home Screen Widget**: See the latest items flowing through your multiworld right on your Android home screen, in a compact single-item or scrollable multi-item layout.
- **Milestones Home Screen Widget**: Track progress toward your milestone goals at a glance, with a progress bar and item breakdown for every tracked slot.
- **Categorized Notifications**: Alerts are now sorted into their own Android categories - Progression Items, Non-Progression Items, Hints, and General & System - each with its own sound, vibration, heads-up popup, and Do Not Disturb behaviour in your system settings.
- **Room Scope & Widget Setup**: Choose whether a widget follows all your active rooms or just one, with a searchable room picker during setup.
- **Tap Straight Through**: Tapping a widget opens the app on the matching Activity Feed or room, already filtered to what you were looking at.

### Changed
- **Widget Personalization**: Give any widget a custom title, and turn off the milestone flags or the item colour dots if you would rather keep things plain.
- **Display Density Presets**: Pick Standard for larger, comfortable text or Compact to fit more rows into the same space.
- **Faster Widgets, Less Data**: Widgets now draw from data already stored on your phone, so they appear instantly after setup and use far less mobile data.
- **Activity Feed Filter Mirroring**: The Recent Items widget respects the same item type and ignore filters you have set in the in-app Activity Feed.

---

## [1.7.0] - 2026-08-13

_Milestone Templates & Android 15 Edge-to-Edge_

> **Discord Copy-Paste:**
> ```markdown
> **Archipelago Alerts Android App v1.7.0 Released!**
>
> **New Features**
> • **Milestone Templates**: Save your favorite milestone threshold groups as reusable templates! Pick templates when setting up new slots, or export/import templates as JSON to share with others.
>
> **Improvements**
> • **Collapsible Cheese Tracker Card**: The Cheese Tracker section on the Slot Details screen is now collapsible and starts collapsed by default for a cleaner view.
> • **Android 15 Edge-to-Edge**: Updated system bar insets and dependencies for full Android 15 (SDK 35+) edge-to-edge display compatibility.
>
> GitHub: <https://github.com/wrjones104/ap-tracker/releases/latest>
> Play Store: <https://play.google.com/store/apps/details?id=com.jones.aptracker>
> ```

> **Play Console — What's New Copy-Paste:**
> ```markdown
> New: Milestone Templates — save your threshold groups as reusable templates, create groups from templates, and export/import templates as JSON.
>
> Improved: Collapsible Cheese Tracker card on the Slot Details screen, collapsed by default.
>
> Improved: Android 15 edge-to-edge display support and insets modernization.
> ```

> **GitHub Release Copy-Paste:**
> ```markdown
> ### Added
> - **Milestone Templates**: Save threshold groups as reusable templates from slot details, choose templates when creating new milestone groups, and manage/export/import templates via JSON on the Milestone Templates screen.
>
> ### Changed
> - **Collapsible Cheese Tracker Card**: Made the Cheese Tracker card on `SlotDetailScreen` collapsible (starts collapsed by default) with an interactive header and status badge.
> - **Android 15 Edge-to-Edge Support**: Upgraded `androidx.activity` to 1.10.1 and `androidx.core:core-ktx` to 1.15.0 to migrate away from deprecated `Window` color APIs; corrected `WindowInsets` handling on `SettingsScreen`, `SlotOverridesScreen`, `ActivityFeedScreen`, and `ProfileScreen`.
> ```

### Added
- **Milestone Templates**: Save milestone threshold groups as reusable templates from slot details, pick templates when creating new groups, and manage/export/import them via JSON.

### Changed
- **Collapsible Cheese Tracker Card**: The Cheese Tracker card on the Slot Details screen is now collapsible with an interactive header and status badge, collapsed by default.
- **Android 15 Edge-to-Edge & Window Insets**: Updated system bar insets across screens and upgraded AndroidX dependencies to eliminate deprecated window management APIs.

---

## [1.6.23] - 2026-08-04

_Item Group Filtering Fixes & Cleaner Ignore Menu_

> **Discord Copy-Paste:**
> ```markdown
> **Archipelago Alerts Android App v1.6.23 Released!**
>
> **Fixes**
> • **Item Group Filtering**: Ignoring or whitelisting an item *group* now actually hides/shows those items in your History — previously these rules were silently ignored there.
> • **Hint Filtering**: Hints now correctly respect per-game ignore/whitelist rules instead of applying them across every game.
> • **Faster Activity Feed**: The Activity feed now loads instantly from your synced history instead of waiting on a network call first.
>
> **Improvements**
> • **Cleaner Ignore/Whitelist Menu**: The item detail sheet now uses two simple "Whitelist..." / "Ignore..." buttons that expand into the full options, instead of a wall of buttons.
>
> GitHub: <https://github.com/wrjones104/ap-tracker/releases/latest>
> Play Store: <https://play.google.com/store/apps/details?id=com.jones.aptracker>
> ```

> **Play Console — What's New Copy-Paste:**
> ```markdown
> Fixed: ignoring or whitelisting an item group now actually hides/shows those items in History and hints (previously had no effect there). Hint filtering also now respects per-game rules instead of applying across every game.
>
> Improved: the whitelist/ignore menu on item details is now two simple buttons instead of a long list.
>
> Fixed: the Activity feed now loads your synced history instantly instead of waiting on a network call first.
> ```

> **GitHub Release Copy-Paste:**
> ```markdown
> ### Fixed
> - **Item Group Ignore/Whitelist Filtering**: Item-group ignore/whitelist rules are now computed server-side (`filtering_service.py`) and returned per item/hint via `isIgnored`/`isWhitelisted` fields, fixing group rules having no effect in the History "Show ignored items" filter.
> - **Hint Filtering Game Scope**: Hint filtering now correctly respects the game-specific scope of ignore/whitelist rules instead of applying them across all games.
> - **Activity Feed Warm-Load Stall**: `HistoryViewModel.refreshAllHistory()` now paints from the local DB immediately when tracked-slot metadata from a prior load is already in memory, instead of blocking on `getUserTrackedSlots()` first — removing a 1-2s stall on every tab/room transition. First load in a session is unaffected since there's no warm metadata yet.
>
> ### Changed
> - **Consolidated Ignore/Whitelist Menu**: The History item detail sheet's 6+ whitelist/ignore action buttons are now collapsed into two entry buttons that expand in-place to the scoped options.
> ```

### Changed
- **Cleaner Whitelist & Ignore Menu**: The whitelist and ignore options on an item's detail screen are now two simple buttons that expand into the full set of choices, instead of a long wall of buttons.

### Fixed
- **Item Group Ignore/Whitelist Now Applies in History**: Ignoring or whitelisting an item group now correctly hides or shows those items in your History; previously group-based rules had no effect there.
- **Hint Filtering Respects Per-Game Rules**: Hints now correctly honor game-specific ignore/whitelist rules instead of applying them across all your games.
- **Faster Activity Feed Loads**: The Activity feed now shows your synced history right away instead of waiting on a network call first, so switching to it feels instant.

---

## [1.6.22] - 2026-08-03

_Cheese Tracker Notes, Statuses & Ping Preferences_

> **Discord Copy-Paste:**
> ```markdown
> **Archipelago Alerts v1.6.22 — Cheese Tracker Notes & Statuses**
>
> • View & edit Cheese Tracker notes and status (Unknown / Unblocked / BK / Soft BK / Go Mode) per slot
> • "Still BK" button to refresh your Last Checked time
> • Per-slot ping preference + a default ping for newly claimed slots
> • Default ping no longer stuck on "Never" when you claim a slot
> ```

### Added
- **Cheese Tracker Notes & Status**: View and edit your Cheese Tracker notes, progression status (Unknown, Unblocked, BK, Soft BK, Go Mode) and completion status right from a slot's detail screen.
- **"Still BK" Button**: Keep your BK/Soft BK status while refreshing your Last Checked time, matching the popular Cheese Tracker web feature.
- **Ping Preferences**: Edit per-slot ping preference on the slot detail screen and choose a default ping preference for newly claimed slots in the Cheese Tracker integration card.

### Changed
- **Forfeit Safeguard**: Marking a slot as Forfeit now shows a confirmation, since Forfeit is permanent on Cheese Tracker and cannot be reversed.
- **Conflict Handling**: Edits that collide with concurrent changes on Cheese Tracker now surface a clear "please refresh" message instead of silently overwriting.

### Fixed
- **Ping Default No Longer Stuck on "Never"**: Claiming a slot now applies your chosen default ping preference instead of always defaulting to "Never".

---

## [1.6.21] - 2026-08-03

_Real-Time History Sync Progress & System Improvements_

> **Discord Copy-Paste:**
> ```markdown
> **Archipelago Alerts Android App v1.6.21 Released!**
>
> **New Features & Enhancements**
> • **Real-Time History Progress**: Track history sync status live with a dynamic percentage bar (`X% / 100%`) and clear progress indicators.
> • **Background History Syncing**: History syncing now continues seamlessly via WorkManager and ApplicationScope when screen is locked or app is minimized.
> • **Instant Ignore & Whitelist Updates**: Mute rules and whitelists update instantly when returning to the history screen without needing an app restart.
>
> Update now on Google Play or download the latest APK from GitHub Releases!
> ```

### Added
- **Real-Time History Sync Progress**: Added percentage calculation and LinearProgressIndicator banner showing exact item counts (Syncing history... 45% (1,200 / 2,668 items)).
- **WorkManager & ApplicationScope Execution**: Delegated sync execution to HistorySyncManager and Android WorkManager so sync jobs complete cleanly even when phone screen locks or app is backgrounded.

### Changed
- **Pure Delta Synchronization**: Removed full-feed re-downloads on pull-to-refresh; sync relies strictly on slot watermarks for fast ~100ms updates.
- **Shared Ignore/Whitelist State**: Shared UserViewModel across IgnoreListScreen and WhitelistScreen navigation routes to update rules instantly on history screen re-entry.

---

## [1.6.19] - 2026-07-31

_Instant Slot Detail Navigation_

> **Discord Copy-Paste:**
> ```markdown
> **Archipelago Alerts Android App v1.6.19 Released!**
>
> **Improvements & Fixes**
> • **Instant Slot Detail Navigation**: Zero-latency screen transitions when opening slot details with dynamic player alias support.
> • **On-Demand Autocomplete**: Lazy loading for item and location autocomplete options to accelerate screen loads.
> • **Preferences UI Cleanup**: Streamlined notification preference screens.
>
> Update now on Google Play or download the latest APK from GitHub Releases!
> ```

### Changed
- **Instant Slot Detail Navigation**: Shared UserViewModel across navigation routes for immediate transition into slot details and player alias rendering.
- **On-Demand Autocomplete Loading**: Deferred item/location autocomplete fetching until user interacts with dropdowns to eliminate initial screen load lag.
- **Preferences UI Cleanup**: Removed duplicate help section from notification preferences screen.

---

## [1.6.18] - 2026-07-30

_Push Notification Whitelist & System Improvements_

> **Discord Copy-Paste:**
> ```markdown
> **Archipelago Alerts Android App v1.6.18 Released!**
>
> **New Features**
> • **Push Notification Whitelist**: Want notifications for specific items (e.g. Progressive Swords, Bombs) even if filler/category mutes are enabled? You can now whitelist individual items or item groups per-game or globally!
>
> **Improvements & Fixes**
> • **Instant History Sync**: Refactored item history synchronization using cursor watermarks for faster load times and zero missing items.
> • **Item Index Tracking**: Received item ordering now tracks Archipelago's native item index for 100% item fidelity.
> • **Cheese Tracker Sync**: Improved slot claim validation and conflict resolution.
>
> Update now on Google Play or download the latest APK from GitHub Releases!
> ```

### Added
- **Push Notification Whitelist**: Added WhitelistScreen UI allowing users to whitelist specific items or item groups to always receive notifications regardless of mute settings.
- **What's New Dialog**: Interactive bottom sheet displaying release highlights upon app update.

### Changed
- **Cursor-Based History Sync**: Replaced timestamp-based history watermarks with integer cursors for faster sync and robust retry handling.

### Fixed
- **History Job Cancellation**: In-flight refresh coroutines in HistoryViewModel are properly cancelled on repeated pull-to-refresh.
- **Database Migration 20->21**: Automatically cleans up legacy timestamp watermarks upon Android app upgrade.

---

## [1.6.14] - 2026-06-24

_App Release v1.6.14_

### Fixed
- **Cheese Tracker Slot Claim**: Fixed slot claim UI state syncing for unauthenticated slots.
