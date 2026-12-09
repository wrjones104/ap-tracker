package com.jones.aptracker.repository

import android.content.Context
import android.util.Log
import com.google.gson.Gson
import com.google.gson.reflect.TypeToken
import com.jones.aptracker.database.AppDatabase
import com.jones.aptracker.database.CachedMilestoneGroupEntity
import com.jones.aptracker.data.FinishedDefinitionStore
import com.jones.aptracker.data.ShowFinishedPreference
import com.jones.aptracker.database.CachedTrackedSlotEntity
import com.jones.aptracker.network.RetrofitClient
import com.jones.aptracker.network.RoomItemCount
import com.jones.aptracker.network.RoomWithTrackedSlots
import com.jones.aptracker.network.SessionManager
import com.jones.aptracker.network.SlotThresholdGroups
import com.jones.aptracker.network.ThresholdGroup
import com.jones.aptracker.network.ThresholdGroupItem
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.async
import kotlinx.coroutines.awaitAll
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.Semaphore
import kotlinx.coroutines.sync.withPermit
import kotlinx.coroutines.withContext
import retrofit2.HttpException

data class MilestoneItemProgress(
    val itemName: String,
    /** Count held, or [UNKNOWN_QUANTITY] when it cannot be determined on-device. */
    val quantityAcquired: Int,
    val quantityRequired: Int,
    val isGroup: Boolean = false
) {
    /** True when local progress is unknowable, i.e. an unexpanded server-side item group. */
    val isIndeterminate: Boolean = quantityAcquired == UNKNOWN_QUANTITY

    val isComplete: Boolean = !isIndeterminate && quantityAcquired >= quantityRequired

    /** "2/3", or an em dash when indeterminate rather than a confident and wrong 0. */
    val progressLabel: String
        get() = if (isIndeterminate) "—" else "$quantityAcquired/$quantityRequired"

    companion object {
        const val UNKNOWN_QUANTITY = -1
    }
}

data class MilestoneGroupDisplay(
    val id: Int,
    val roomDbId: Int,
    val roomAlias: String,
    val slotId: Int,
    /** The slot's Archipelago name, which the Activity filters key on. */
    val playerName: String,
    /** Alias when the user set one, else [playerName]. */
    val slotName: String,
    val name: String,
    val isTriggered: Boolean,
    val items: List<MilestoneItemProgress>,
    val totalAcquired: Int,
    val totalRequired: Int,
    val progressRatio: Float
) {
    /**
     * An indeterminate requirement is left out of the totals, so without the last check a group
     * whose countable items are all held would read as complete while its item group may not be.
     */
    val isComplete: Boolean = isTriggered ||
        (totalRequired > 0 && totalAcquired >= totalRequired && items.none { it.isIndeterminate })

    /**
     * True when every requirement is a server-resolved item group, so there is no local number to
     * show at all. Rendered as "Tracked on server" rather than a misleading 0/0.
     */
    val isServerTracked: Boolean = !isTriggered && totalRequired == 0 && items.isNotEmpty()
}

/**
 * Result of a local-only milestone read.
 *
 * [hasCache] is false only until the first successful cache refresh. It lets a caller distinguish
 * "nothing has been fetched yet" from "this scope really has no milestones defined", which would
 * otherwise look identical -- both produce an empty [groups].
 */
data class MilestonesSnapshot(
    val groups: List<MilestoneGroupDisplay> = emptyList(),
    val slotCount: Int = 0,
    val hasCache: Boolean = false
)

/**
 * Owns milestone data for the home screen widget and the in-app progress views.
 *
 * The split here is deliberate and load-bearing:
 *
 *  - [refreshCache] / [refreshSlot] do the network work. They are called from the sync layer and
 *    from user-initiated actions, never from a widget composition.
 *  - [loadSnapshot] is local-only (Room and nothing else) and is the single call the widget makes.
 *
 * Before this split the widget fetched `/users/me/tracked-slots` (~750 KB, ~2.7s) plus one
 * `threshold-groups` request per tracked slot, sequentially, from inside `provideGlance` and its
 * reload effect. Glance renders whatever state it has while that runs, so a freshly configured
 * widget displayed the "Setup needed" placeholder for the whole round trip.
 */
object MilestonesRepository {

    private const val TAG = "MilestonesRepository"

    /** Cap on concurrent per-slot fetches, so a user with many slots does not open a socket per slot. */
    private const val MAX_PARALLEL_SLOT_FETCHES = 6

    private const val DEFAULT_MAX_CACHE_AGE_MS = 5 * 60 * 1000L

    private const val REFRESH_PREFS = "milestone_cache_prefs"
    private const val KEY_LAST_REFRESH = "last_refresh_at"
    private const val KEY_LAST_FAILURE = "last_failed_refresh_at"

    private val gson = Gson()
    private val itemListType = object : TypeToken<List<ThresholdGroupItem>>() {}.type

    /** Coalesces concurrent refreshes; see [refreshCache]. */
    private val refreshLock = Mutex()

    private val _cacheVersion = MutableStateFlow(0)

    /**
     * Bumped after every write to the cache, whoever made it: a sync, the widget, a milestone
     * edit, the Activity tab. In-app screens re-read on it, which a caller that lost the
     * [refreshLock] race, or returned before an edit's refresh landed, could not do otherwise.
     */
    val cacheVersion: StateFlow<Int> = _cacheVersion.asStateFlow()

    private val _isRefreshing = MutableStateFlow(false)

    /** True while a full refresh holds [refreshLock], whoever started it. */
    val isRefreshing: StateFlow<Boolean> = _isRefreshing.asStateFlow()

    /** True once a full refresh has ever completed for this account. */
    fun hasCompletedRefresh(context: Context): Boolean = readLastRefresh(context) != null

    /**
     * Forgets when the cache was last refreshed. Called on logout, which wipes the tables: left
     * in place, the next account would read an empty cache as fresh for up to five minutes.
     */
    fun clearCacheState(context: Context) {
        refreshPrefs(context).edit().clear().apply()
        _cacheVersion.value++
    }

    /**
     * Fetches the tracked-slot roster and every slot's milestone definitions, then writes them to
     * Room. Pass [trackedRooms] when the caller already has the roster in hand (all three sync
     * paths do) to skip the large re-fetch.
     *
     * Refreshes are coalesced, not queued: if one is already running this returns false
     * immediately rather than piling a second full fan-out on top of it. Returns true when the
     * cache was actually rewritten.
     */
    suspend fun refreshCache(
        context: Context,
        trackedRooms: List<RoomWithTrackedSlots>? = null
    ): Boolean {
        if (!refreshLock.tryLock()) {
            Log.d(TAG, "Milestone cache refresh already in progress; skipping duplicate request.")
            return false
        }
        _isRefreshing.value = true
        return try {
            withContext(Dispatchers.IO) { performRefresh(context.applicationContext, trackedRooms) }
        } finally {
            _isRefreshing.value = false
            refreshLock.unlock()
        }
    }

    /**
     * [refreshCache], but a no-op when the cache was refreshed within [maxAgeMs].
     *
     * This is the default path for sync-driven refreshes. Milestone *definitions* only change when
     * the user edits them (covered by [refreshSlot]) or when the server flips `is_triggered`;
     * progress on plain items is recomputed locally from history on every read. Without this gate,
     * every incoming push would pay a full per-slot fan-out for data that almost never changed.
     *
     * Item-group progress is the one thing that can only arrive with a refresh, since the server
     * counts it (see `acquired` on `ThresholdGroupItem`). It therefore lags by at most this window
     * -- in practice much less, because a push-driven sync refreshes on the way through.
     *
     * A failed refresh holds the gate for the same window, so a struggling server is not retried
     * on every push until it recovers. The widget's own refresh button bypasses the gate.
     */
    suspend fun refreshCacheIfStale(
        context: Context,
        trackedRooms: List<RoomWithTrackedSlots>? = null,
        maxAgeMs: Long = DEFAULT_MAX_CACHE_AGE_MS
    ): Boolean {
        val lastAttempt = try {
            withContext(Dispatchers.IO) {
                listOfNotNull(readLastRefresh(context), readLastFailure(context)).maxOrNull()
            }
        } catch (e: Exception) {
            Log.w(TAG, "Failed to read milestone cache age; refreshing anyway", e)
            null
        }

        val isFresh = lastAttempt != null && System.currentTimeMillis() - lastAttempt < maxAgeMs
        return if (isFresh) false else refreshCache(context, trackedRooms)
    }

    /**
     * Refreshes a single slot's milestone definitions. Used after the user creates, edits, or
     * deletes a milestone group, where re-fetching the whole roster would be wasteful.
     *
     * Skipped while no full refresh has ever run, as nothing reads the cache then; the first
     * one fetches this slot anyway. A slot the cache does not list yet, tracked since the last
     * full refresh, takes a full refresh instead: its groups would be invisible otherwise, since
     * readers walk the cached slot list.
     */
    suspend fun refreshSlot(context: Context, roomDbId: Int, slotId: Int): Boolean =
        withContext(Dispatchers.IO) {
            if (!hasCompletedRefresh(context)) return@withContext false
            val dao = AppDatabase.getInstance(context).milestoneCacheDao()
            if (dao.getTrackedSlotsForRoom(roomDbId).none { it.slotId == slotId }) {
                return@withContext refreshCache(context)
            }
            try {
                val groups = RetrofitClient.instance.getThresholdGroups(roomDbId, slotId)
                if (SessionManager.logoutInProgress()) return@withContext false
                dao.replaceMilestoneGroupsForSlot(
                        roomDbId,
                        slotId,
                        groups.map { group ->
                            CachedMilestoneGroupEntity(
                                roomDbId = roomDbId,
                                slotId = slotId,
                                groupId = group.id,
                                name = group.name,
                                isTriggered = group.is_triggered,
                                itemsJson = gson.toJson(group.items)
                            )
                        }
                    )
                _cacheVersion.value++
                true
            } catch (e: Exception) {
                Log.e(TAG, "Failed to refresh milestones for room $roomDbId slot $slotId", e)
                false
            }
        }

    private suspend fun performRefresh(
        context: Context,
        trackedRooms: List<RoomWithTrackedSlots>?
    ): Boolean {
        return try {
            val api = RetrofitClient.instance
            val rooms = trackedRooms ?: api.getUserTrackedSlots()
            val dao = AppDatabase.getInstance(context).milestoneCacheDao()
            val now = System.currentTimeMillis()

            val slotRows = rooms.flatMap { room ->
                room.tracked_slots.map { slot ->
                    CachedTrackedSlotEntity(
                        roomDbId = room.room_db_id,
                        slotId = slot.slot_id,
                        roomAlias = room.room_alias,
                        playerName = slot.player_name,
                        playerAlias = slot.player_alias,
                        isArchived = room.is_archived,
                        isFinished = slot.is_finished,
                        hasAllChecks = slot.has_all_checks,
                        updatedAt = now
                    )
                }
            }

            // Fetch before writing anything, so a failed batch call leaves the whole cache as it was.
            val fetched = fetchAllGroups(slotRows) ?: fetchGroupsPerSlot(slotRows)
            // Logout wipes the tables while this runs; writing now would leave this account's
            // milestones for the next one to see.
            if (SessionManager.logoutInProgress()) return false

            dao.replaceTrackedSlots(slotRows)
            for ((slot, groups) in fetched) {
                dao.replaceMilestoneGroupsForSlot(
                    slot.roomDbId,
                    slot.slotId,
                    groups.map { group ->
                        CachedMilestoneGroupEntity(
                            roomDbId = slot.roomDbId,
                            slotId = slot.slotId,
                            groupId = group.id,
                            name = group.name,
                            isTriggered = group.is_triggered,
                            itemsJson = gson.toJson(group.items),
                            updatedAt = now
                        )
                    }
                )
            }

            // Drop groups belonging to rooms the user no longer tracks. Guarded against an empty
            // list, which in SQL would match nothing and leave every row behind.
            val knownRoomIds = rooms.map { it.room_db_id }
            dao.deleteMilestoneGroupsForRoomsNotIn(knownRoomIds.ifEmpty { listOf(Int.MIN_VALUE) })

            // Recorded separately from the tables themselves: MAX(updatedAt) over
            // cached_tracked_slots is null for an account with no tracked slots, which would leave
            // the widget stuck on "loading" forever instead of showing the empty state.
            writeLastRefresh(context, now)
            _cacheVersion.value++

            Log.d(TAG, "Milestone cache refreshed: ${slotRows.size} slots, ${fetched.size} fetched.")
            true
        } catch (e: Exception) {
            Log.e(TAG, "Milestone cache refresh failed", e)
            writeLastFailure(context, System.currentTimeMillis())
            false
        }
    }

    /**
     * Every slot's groups from the one batch call (#418), or null when the server predates it
     * (404), in which case the caller falls back to [fetchGroupsPerSlot]. Any other failure
     * propagates and fails the refresh, leaving the whole cache as it was. Falling back on a 5xx
     * would send one request per slot to a server that is already struggling.
     */
    internal suspend fun fetchAllGroups(
        slotRows: List<CachedTrackedSlotEntity>,
        fetch: suspend () -> List<SlotThresholdGroups> = { RetrofitClient.instance.getAllThresholdGroups() }
    ): List<Pair<CachedTrackedSlotEntity, List<ThresholdGroup>>>? {
        if (slotRows.isEmpty()) return emptyList()
        val response = try {
            fetch()
        } catch (e: HttpException) {
            if (e.code() == 404) return null
            throw e
        }
        return matchGroupsToSlots(slotRows, response)
    }

    /** The pre-#418 path: one request per slot, a few at a time. */
    private suspend fun fetchGroupsPerSlot(
        slotRows: List<CachedTrackedSlotEntity>
    ): List<Pair<CachedTrackedSlotEntity, List<ThresholdGroup>>> {
        val api = RetrofitClient.instance
        val semaphore = Semaphore(MAX_PARALLEL_SLOT_FETCHES)
        return coroutineScope {
            slotRows.map { slot ->
                async {
                    semaphore.withPermit {
                        try {
                            slot to api.getThresholdGroups(slot.roomDbId, slot.slotId)
                        } catch (e: Exception) {
                            // Leave this slot's previously cached groups in place.
                            Log.w(
                                TAG,
                                "Failed to fetch milestones for room ${slot.roomDbId} slot ${slot.slotId}",
                                e
                            )
                            null
                        }
                    }
                }
            }.awaitAll().filterNotNull()
        }
    }

    /**
     * Pairs each cached slot with its groups from the batch response. A slot the response does
     * not list is skipped, so its previously cached groups stay, as when a per-slot fetch fails.
     * Slots in the response that the roster does not have are ignored.
     */
    internal fun matchGroupsToSlots(
        slotRows: List<CachedTrackedSlotEntity>,
        response: List<SlotThresholdGroups>
    ): List<Pair<CachedTrackedSlotEntity, List<ThresholdGroup>>> {
        val bySlot = response.associateBy { it.room_db_id to it.slot_id }
        return slotRows.mapNotNull { slot ->
            bySlot[slot.roomDbId to slot.slotId]?.let { slot to it.groups.orEmpty() }
        }
    }

    /**
     * Reads milestone progress for a widget scope. Local only: Room and nothing else, so it is
     * safe to call from a Glance composition.
     *
     * [targetRoomId] of -1 means "all active rooms". A widget pinned to a specific room keeps
     * showing that room even if it is later archived, matching what the user picked at setup.
     */
    suspend fun loadSnapshot(context: Context, targetRoomId: Int): MilestonesSnapshot =
        withContext(Dispatchers.IO) {
            val db = AppDatabase.getInstance(context)
            val dao = db.milestoneCacheDao()
            val isAllRooms = targetRoomId == -1

            val hasCache = try {
                readLastRefresh(context) != null
            } catch (e: Exception) {
                Log.e(TAG, "Failed to read milestone cache state", e)
                return@withContext MilestonesSnapshot()
            }

            val activeRooms = try {
                db.roomDao().getAllRoomsOneShot().filter { !it.is_archived }
            } catch (e: Exception) {
                emptyList()
            }
            val activeRoomIds = activeRooms.map { it.id }.toSet()
            val roomNameMap = activeRooms.associate { it.id to it.alias }

            val cachedSlots = try {
                if (isAllRooms) dao.getAllTrackedSlots() else dao.getTrackedSlotsForRoom(targetRoomId)
            } catch (e: Exception) {
                Log.e(TAG, "Failed to read cached tracked slots", e)
                emptyList()
            }

            val roomScoped = if (isAllRooms) {
                cachedSlots.filter { it.roomDbId in activeRoomIds }
            } else {
                cachedSlots
            }

            // Hide finished slots when the user has that toggle off (issue #268). The
            // milestone widget used to ignore it entirely and kept showing progress for
            // slots the rest of the app had already hidden.
            //
            // Evaluated against the user's own definition, same as every other surface,
            // so a user on "Both" keeps seeing a goaled slot that still has items to send
            // rather than having its milestones disappear out from under them.
            val showFinished = ShowFinishedPreference.get(context)
            val targetSlots = if (showFinished) {
                roomScoped
            } else {
                val resolver = FinishedDefinitionStore.resolver(context)
                roomScoped.filterNot { slot ->
                    resolver.isFinished(
                        roomDbId = slot.roomDbId,
                        slotId = slot.slotId,
                        isGoaled = slot.isFinished,
                        hasAllChecks = slot.hasAllChecks
                    )
                }
            }

            if (targetSlots.isEmpty()) {
                return@withContext MilestonesSnapshot(hasCache = hasCache)
            }

            val cachedGroups = try {
                if (isAllRooms) dao.getAllMilestoneGroups() else dao.getMilestoneGroupsForRoom(targetRoomId)
            } catch (e: Exception) {
                Log.e(TAG, "Failed to read cached milestone groups", e)
                emptyList()
            }
            val evaluatedGroups = evaluateCachedSlots(db, targetSlots, cachedGroups, roomNameMap)

            // Incomplete groups first, highest progress first, completed groups last.
            val sortedGroups = evaluatedGroups.sortedWith(
                compareBy<MilestoneGroupDisplay> { it.isComplete }
                    .thenByDescending { it.progressRatio }
            )

            MilestonesSnapshot(
                groups = sortedGroups,
                slotCount = targetSlots.size,
                hasCache = hasCache
            )
        }

    /**
     * Every cached group across every tracked slot, archived rooms included, for the Activity
     * Milestones tab. Unfiltered and unsorted: that tab applies the same room, slot and finished
     * filters as its Items and Hints tabs. Local only, like [loadSnapshot].
     */
    suspend fun loadAllGroups(context: Context): MilestonesSnapshot =
        withContext(Dispatchers.IO) {
            val db = AppDatabase.getInstance(context)
            val dao = db.milestoneCacheDao()
            val slots = dao.getAllTrackedSlots()
            val roomNameMap = db.roomDao().getAllRoomsOneShot().associate { it.id to it.alias }
            MilestonesSnapshot(
                groups = evaluateCachedSlots(db, slots, dao.getAllMilestoneGroups(), roomNameMap),
                slotCount = slots.size,
                hasCache = readLastRefresh(context) != null
            )
        }

    /**
     * Progress for one slot's groups as just fetched from the server, for the slot detail screen.
     * Takes the groups rather than reading the cache, which only refreshes on a schedule.
     */
    suspend fun evaluateSlotGroups(
        context: Context,
        roomDbId: Int,
        roomAlias: String,
        slotId: Int,
        playerName: String,
        slotName: String,
        groups: List<ThresholdGroup>
    ): List<MilestoneGroupDisplay> = withContext(Dispatchers.IO) {
        if (groups.isEmpty()) return@withContext emptyList()
        val itemCounts = loadItemCounts(AppDatabase.getInstance(context), roomDbId)
        val countsByItem = tallyForSlot(itemCounts, slotId, playerName, slotName)
        groups.map { group ->
            evaluateGroup(
                groupId = group.id,
                slotId = slotId,
                groupName = group.name,
                isTriggered = group.is_triggered,
                requirements = group.items,
                roomDbId = roomDbId,
                roomAlias = roomAlias,
                playerName = playerName,
                slotName = slotName,
                countsByItem = countsByItem
            )
        }
    }

    private suspend fun evaluateCachedSlots(
        db: AppDatabase,
        slots: List<CachedTrackedSlotEntity>,
        cachedGroups: List<CachedMilestoneGroupEntity>,
        roomNameMap: Map<Int, String>
    ): List<MilestoneGroupDisplay> {
        val groupsBySlot = cachedGroups.groupBy { it.roomDbId to it.slotId }
        val evaluatedGroups = mutableListOf<MilestoneGroupDisplay>()

        for ((roomDbId, roomSlots) in slots.groupBy { it.roomDbId }) {
            // Skip the per-room history tally entirely when no slot in it has milestones.
            if (roomSlots.none { groupsBySlot.containsKey(it.roomDbId to it.slotId) }) continue

            val itemCounts = loadItemCounts(db, roomDbId)

            for (slot in roomSlots) {
                val groups = groupsBySlot[slot.roomDbId to slot.slotId].orEmpty()
                if (groups.isEmpty()) continue

                val roomAlias = roomNameMap[roomDbId] ?: slot.roomAlias
                val slotName = slot.playerAlias?.takeIf { it.isNotBlank() } ?: slot.playerName
                val countsByItem = tallyForSlot(itemCounts, slot.slotId, slot.playerName, slotName)

                for (group in groups) {
                    evaluatedGroups += evaluateGroup(
                        groupId = group.groupId,
                        slotId = group.slotId,
                        groupName = group.name,
                        isTriggered = group.isTriggered,
                        requirements = parseRequirements(group),
                        roomDbId = roomDbId,
                        roomAlias = roomAlias,
                        playerName = slot.playerName,
                        slotName = slotName,
                        countsByItem = countsByItem
                    )
                }
            }
        }
        return evaluatedGroups
    }

    /** Empty on a failed read, so progress falls back to the server's counts alone. */
    private suspend fun loadItemCounts(db: AppDatabase, roomDbId: Int): List<RoomItemCount> =
        try {
            db.historyDao().getItemCountsForRoom(roomDbId)
        } catch (e: Exception) {
            Log.e(TAG, "Failed to load item counts for room $roomDbId", e)
            emptyList()
        }

    private fun parseRequirements(group: CachedMilestoneGroupEntity): List<ThresholdGroupItem> =
        try {
            gson.fromJson(group.itemsJson, itemListType) ?: emptyList()
        } catch (e: Exception) {
            Log.e(TAG, "Failed to parse cached milestone items for group ${group.groupId}", e)
            emptyList()
        }

    private fun refreshPrefs(context: Context) =
        context.applicationContext.getSharedPreferences(REFRESH_PREFS, Context.MODE_PRIVATE)

    /** Epoch millis of the last completed refresh, or null if one has never completed. */
    private fun readLastRefresh(context: Context): Long? =
        refreshPrefs(context).getLong(KEY_LAST_REFRESH, 0L).takeIf { it > 0L }

    private fun writeLastRefresh(context: Context, at: Long) {
        refreshPrefs(context).edit().putLong(KEY_LAST_REFRESH, at).apply()
    }

    /**
     * Epoch millis of the last failed refresh, or null. Kept apart from [readLastRefresh], which
     * also tells the widget whether it has ever loaded.
     */
    private fun readLastFailure(context: Context): Long? =
        refreshPrefs(context).getLong(KEY_LAST_FAILURE, 0L).takeIf { it > 0L }

    private fun writeLastFailure(context: Context, at: Long) {
        try {
            refreshPrefs(context).edit().putLong(KEY_LAST_FAILURE, at).apply()
        } catch (e: Exception) {
            Log.w(TAG, "Failed to record milestone refresh failure", e)
        }
    }

    /**
     * Folds a room's aggregated history tallies down to the items belonging to one slot.
     *
     * Rows synced before slot ids were recorded carry a null or -1 slot id, so those fall back to
     * matching on player name or alias, as the in-app milestone view does.
     */
    private fun tallyForSlot(
        roomCounts: List<RoomItemCount>,
        slotId: Int,
        playerName: String,
        slotName: String
    ): Map<String, Int> {
        val counts = mutableMapOf<String, Int>()
        for (row in roomCounts) {
            val matchesSlot = if (row.slotId != null && row.slotId != -1) {
                row.slotId == slotId
            } else {
                row.playerName.equals(playerName, ignoreCase = true) ||
                    row.playerAlias?.equals(slotName, ignoreCase = true) == true
            }
            if (!matchesSlot) continue

            val nameKey = row.itemName.lowercase().trim()
            counts[nameKey] = (counts[nameKey] ?: 0) + row.itemCount
        }
        return counts
    }

    internal fun evaluateGroup(
        groupId: Int,
        slotId: Int,
        groupName: String?,
        isTriggered: Boolean,
        requirements: List<ThresholdGroupItem>,
        roomDbId: Int,
        roomAlias: String,
        playerName: String,
        slotName: String,
        countsByItem: Map<String, Int>
    ): MilestoneGroupDisplay {
        var totalAcquired = 0
        var totalRequired = 0

        val itemProgressList = requirements.map { itemReq ->
            val reqQty = maxOf(itemReq.quantity, 1)

            // Item-group requirements are expanded against the datapackage server-side (see
            // threshold_service.compute_requirement_progress) and summed across every member item.
            // The client has no membership data -- /games/<game>/items exposes only an is_group
            // flag -- so the server's `acquired` count is the only source of progress for them.
            // Without it (older server, or a datapackage it could not resolve) they stay
            // indeterminate and out of the totals, resolved only by the is_triggered flag.
            if (itemReq.is_group && !isTriggered && itemReq.acquired == null) {
                return@map MilestoneItemProgress(
                    itemName = itemReq.item_name,
                    quantityAcquired = MilestoneItemProgress.UNKNOWN_QUANTITY,
                    quantityRequired = reqQty,
                    isGroup = true
                )
            }

            totalRequired += reqQty

            // Plain items take the higher of the two counts. Local history is live but lossy -- it
            // is pruned by the retention window and excludes items the user filtered out -- while
            // the server count is the one the milestone actually triggers on.
            val acquiredQty = if (isTriggered) {
                reqQty
            } else {
                val localCount = if (itemReq.is_group) {
                    0
                } else {
                    countsByItem[itemReq.item_name.lowercase().trim()] ?: 0
                }
                minOf(maxOf(localCount, itemReq.acquired ?: 0), reqQty)
            }

            if (!isTriggered) {
                totalAcquired += acquiredQty
            }

            MilestoneItemProgress(
                itemName = itemReq.item_name,
                quantityAcquired = acquiredQty,
                quantityRequired = reqQty,
                isGroup = itemReq.is_group
            )
        }

        if (isTriggered) {
            totalAcquired = totalRequired
        }

        val ratio = if (totalRequired > 0) {
            (totalAcquired.toFloat() / totalRequired.toFloat()).coerceIn(0f, 1f)
        } else 0f

        val displayName = groupName?.takeIf { it.isNotBlank() }
            ?: requirements.firstOrNull()?.let { "${it.quantity}× ${it.item_name}" }
            ?: "Milestone"

        return MilestoneGroupDisplay(
            id = groupId,
            roomDbId = roomDbId,
            roomAlias = roomAlias,
            slotId = slotId,
            playerName = playerName,
            slotName = slotName,
            name = displayName,
            isTriggered = isTriggered,
            items = itemProgressList,
            totalAcquired = totalAcquired,
            totalRequired = totalRequired,
            progressRatio = ratio
        )
    }
}
