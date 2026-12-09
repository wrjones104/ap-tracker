package com.jones.aptracker.ui

import android.app.Application
import android.content.Context
import android.util.Log
import androidx.compose.runtime.mutableStateOf
import androidx.core.content.edit
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.jones.aptracker.data.FinishedDefinition
import com.jones.aptracker.data.FinishedDefinitionStore
import com.jones.aptracker.data.FinishedResolver
import com.jones.aptracker.data.RosterCache
import com.jones.aptracker.data.SettingsManager
import com.jones.aptracker.data.ShowFinishedPreference
import com.jones.aptracker.database.AppDatabase
import com.jones.aptracker.diagnostics.CrashReporter
import com.jones.aptracker.network.HintEntity
import com.jones.aptracker.network.HistoryItem
import com.jones.aptracker.network.RetrofitClient
import com.jones.aptracker.network.RoomWithTrackedSlots
import com.jones.aptracker.network.readsAsWatched
import com.jones.aptracker.repository.HistoryRepository
import com.jones.aptracker.repository.HistorySyncManager
import com.jones.aptracker.repository.MilestonesRepository
import com.jones.aptracker.repository.MilestonesSnapshot
import com.jones.aptracker.repository.SyncProgressState
import com.jones.aptracker.repository.UserRepository
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.flatMapLatest
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.mapLatest
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import retrofit2.HttpException

/**
 * The completion facts for one slot, as known from live roster data or a cached row.
 *
 * [hasAllChecks] is tri-state: null means the server has no check counts for the room,
 * which degrades every definition to goal-only rather than reading as "still sending".
 */
data class SlotFinishState(
    val slotId: Int?,
    val isGoaled: Boolean,
    val hasAllChecks: Boolean?
)

// --- 1. FILTER INTERFACE ---
sealed interface HistoryFilter {
    object Active : HistoryFilter
    object Archived : HistoryFilter
    object All : HistoryFilter
    data class Specific(val roomId: Int) : HistoryFilter
}

class HistoryViewModel(application: Application) : AndroidViewModel(application) {

    private val repository: HistoryRepository
    private val userRepository: UserRepository

    // SharedPreferences for local UI settings
    private val prefs = application.getSharedPreferences("ap_tracker_prefs", Context.MODE_PRIVATE)

    // Whether to mark watched slots in the feed at all. Disconnecting from Cheese
    // leaves the stored modes in place, so without this the eyes outlive the
    // connection they describe.
    private val settingsManager = SettingsManager(application)

    init {
        ShowFinishedPreference.ensureLoaded(application)
        FinishedDefinitionStore.ensureLoaded(application)
    }

    private val _itemHistory = MutableStateFlow<List<HistoryItem>>(emptyList())
    val itemHistory: StateFlow<List<HistoryItem>> = _itemHistory

    val syncProgress: StateFlow<SyncProgressState> = HistorySyncManager.syncProgress

    private val _trackedPlayers = MutableStateFlow<List<TrackedPlayer>>(emptyList())

    private val _roomNames = MutableStateFlow<Map<Int, String>>(emptyMap())
    val roomNames: StateFlow<Map<Int, String>> = _roomNames

    // --- 2. STATE FLOWS ---
    private val _activeRoomIds = MutableStateFlow<Set<Int>>(emptySet())
    val activeRoomIds: StateFlow<Set<Int>> = _activeRoomIds

    private val _archivedRoomIds = MutableStateFlow<Set<Int>>(emptySet())
    val archivedRoomIds: StateFlow<Set<Int>> = _archivedRoomIds

    private val _roomIcons = MutableStateFlow<Map<Int, String>>(emptyMap())
    val roomIcons: StateFlow<Map<Int, String>> = _roomIcons

    // Default filter is now ACTIVE
    private val _historyFilter = MutableStateFlow<HistoryFilter>(HistoryFilter.Active)
    val historyFilter: StateFlow<HistoryFilter> = _historyFilter

    val availableRooms: StateFlow<List<Pair<Int, String>>> = combine(_roomNames, _activeRoomIds) { names, activeIds ->
        names.filterKeys { it in activeIds }
            .toList()
            .sortedBy { it.second }
    }.stateIn(viewModelScope, SharingStarted.WhileSubscribed(5000), emptyList())

    val searchQuery = mutableStateOf("")
    val isLoading = MutableStateFlow(true)
    val errorMessage = mutableStateOf<String?>(null)

    // --- Pagination ---
    private var currentPageOffset = 0
    private val PAGE_SIZE = 50
    private var isAllDataLoaded = false
    private val _isNextPageLoading = MutableStateFlow(false)
    val isNextPageLoading: StateFlow<Boolean> = _isNextPageLoading

    // --- Toggles (Initialized from SharedPreferences) ---
    private val _showFoundHints = MutableStateFlow(prefs.getBoolean("ui_show_found_hints", false))
    val showFoundHints: StateFlow<Boolean> = _showFoundHints

    /**
     * Shared with the slots list and the widgets. Backed by [ShowFinishedPreference] rather
     * than a local flow so toggling it on either screen is visible on the other immediately.
     */
    val showFinished: StateFlow<Boolean> = ShowFinishedPreference.value

    private val _showProgression = MutableStateFlow(prefs.getBoolean("ui_show_progression", true))
    val showProgression: StateFlow<Boolean> = _showProgression

    private val _showUseful = MutableStateFlow(prefs.getBoolean("ui_show_useful", true))
    val showUseful: StateFlow<Boolean> = _showUseful

    private val _showFiller = MutableStateFlow(prefs.getBoolean("ui_show_filler", false))
    val showFiller: StateFlow<Boolean> = _showFiller

    private val _showTrap = MutableStateFlow(prefs.getBoolean("ui_show_trap", false))
    val showTrap: StateFlow<Boolean> = _showTrap

    // Initialize from SharedPreferences (Default to false/OFF)
    private val _useCondensed = MutableStateFlow(prefs.getBoolean("ui_use_condensed", false))
    val useCondensed: StateFlow<Boolean> = _useCondensed

    // Add toggle for Ignored Items (Default to false/OFF)
    private val _showIgnoredItems = MutableStateFlow(prefs.getBoolean("ui_show_ignored_items", false))
    val showIgnoredItems: StateFlow<Boolean> = _showIgnoredItems

    private val _selectedItemGroups = MutableStateFlow<List<String>>(emptyList())
    val selectedItemGroups: StateFlow<List<String>> = _selectedItemGroups

    private val _isFetchingGroups = MutableStateFlow(false)
    val isFetchingGroups: StateFlow<Boolean> = _isFetchingGroups

    private val groupsCache = mutableMapOf<Triple<String, String, Int?>, List<String>>()

    private var fetchGroupsJob: kotlinx.coroutines.Job? = null
    private var latestGroupQuery: Triple<String, String, Int?>? = null

    private val _liveAliases = MutableStateFlow<Map<Pair<Int, Int>, String>>(emptyMap())
    /**
     * Live completion facts from the tracked-slot roster, keyed by (roomDbId, playerName).
     *
     * Two facts rather than one flag: what counts as "finished" is the user's choice, so
     * goaled and drained have to travel separately and be evaluated per slot. Cached
     * history rows supply the same facts when a slot is not in the live roster.
     */
    private val _liveFinishState = MutableStateFlow<Map<Pair<Int, String>, SlotFinishState>>(emptyMap())

    /**
     * Slots the user is watching rather than playing, keyed by (roomDbId, playerName).
     *
     * Live roster only, with no cached-row fallback like [_liveFinishState] has: track
     * mode is state on the Cheese side that can change between refreshes, and a stale
     * "watched" would mark a row the user has since claimed. Empty before the first
     * roster fetch, so nothing is marked until the facts are in -- the rooms list is
     * blank the same way, and for the same reason.
     */
    private val _watchedPlayerKeys = MutableStateFlow<Set<Pair<Int, String>>>(emptySet())

    /** Consumed by the activity feed to mark watched slots with the same eye as the rooms list. */
    val watchedPlayerKeys: StateFlow<Set<Pair<Int, String>>> = _watchedPlayerKeys

    /** Shared, so changing the setting anywhere re-filters this feed without a resync. */
    private val _finishedResolver = FinishedDefinitionStore.resolverFlow

    /**
     * Players whose slots read as finished *for this user*, under their own definition.
     *
     * Both history filter sites and the hints filter consume this, which is what keeps
     * them from having to know about definitions individually.
     */
    val finishedPlayerKeys: StateFlow<Set<Pair<Int, String>>> =
        combine(_itemHistory, _liveFinishState, _finishedResolver) { history, live, resolver ->
            // Start from what the cached rows know, then let live roster facts win --
            // a cached row can be arbitrarily old, the roster is from this fetch.
            val facts = mutableMapOf<Pair<Int, String>, SlotFinishState>()
            for (item in history) {
                val roomId = item.room_db_id ?: continue
                val key = roomId to item.playerName
                val existing = facts[key]
                facts[key] = SlotFinishState(
                    slotId = item.slot_id ?: existing?.slotId,
                    isGoaled = item.isPlayerFinished || existing?.isGoaled == true,
                    hasAllChecks = item.playerHasAllChecks ?: existing?.hasAllChecks
                )
            }
            facts.putAll(live)

            facts.filter { (key, state) ->
                resolver.isFinished(
                    roomDbId = key.first,
                    slotId = state.slotId,
                    isGoaled = state.isGoaled,
                    hasAllChecks = state.hasAllChecks
                )
            }.keys
        }.stateIn(viewModelScope, SharingStarted.WhileSubscribed(5000), emptySet())

    private var currentRoomId: Int? = null

    private val _selectedPlayerFilter = MutableStateFlow<PlayerKey?>(null)
    val selectedPlayerFilter: StateFlow<PlayerKey?> = _selectedPlayerFilter

    val availablePlayers: StateFlow<List<PlayerDisplayInfo>> = combine(
        _trackedPlayers,
        _historyFilter,
        _activeRoomIds,
        _archivedRoomIds,
        _roomNames
    ) { trackedPlayers, filter, activeIds, archivedIds, roomNames ->
        trackedPlayers
            .filter { player ->
                when (filter) {
                    is HistoryFilter.Active -> player.roomId in activeIds
                    is HistoryFilter.Archived -> player.roomId in archivedIds
                    is HistoryFilter.All -> true
                    is HistoryFilter.Specific -> player.roomId == filter.roomId
                }
            }
            // One chip per room and slot. Grouping by name alone merged two slots
            // that share a name in different rooms into one chip that showed the
            // items of both (#376).
            .groupBy { player -> player.roomId to player.playerName }
            .map { (key, players) ->
                val bestAlias = players.firstNotNullOfOrNull { it.playerAlias }
                val backfillNeeded = players.any { it.needsBackfill }
                PlayerDisplayInfo(key.second, bestAlias, backfillNeeded, roomId = key.first)
            }
            .withRoomLabelsOnSharedNames(roomNames)
            .sorted()
    }.stateIn(viewModelScope, SharingStarted.WhileSubscribed(5000), emptyList())

    // --- HINTS PIPELINE ---
    // Reactive valid slots flow instead of static variable
    private val _validTrackedSlots = MutableStateFlow<Set<Pair<Int, Int>>>(emptySet())
    val validTrackedSlots: StateFlow<Set<Pair<Int, Int>>> = _validTrackedSlots

    // Reactive Hint flows matching the toggle + DB flow. Both lists come from one split of the
    // scope's hints against the live tracked slots, not from the type stored with each hint (#411).
    @OptIn(ExperimentalCoroutinesApi::class)
    private val classifiedHints: StateFlow<ClassifiedHints> = combine(
        _historyFilter,
        _showFoundHints,
        _validTrackedSlots
    ) { filter, showFound, validSlots ->
        Triple(filter, showFound, validSlots)
    }.flatMapLatest { (filter, showFound, validSlots) ->
        val sourceFlow = when (filter) {
            is HistoryFilter.Specific -> repository.getHintsForRoom(filter.roomId)
            else -> repository.getGlobalHints()
        }

        sourceFlow.map { hintList ->
            classifyHints(hintList.filter { showFound || !it.isFound }, validSlots)
        }
    }.stateIn(
        scope = viewModelScope,
        started = SharingStarted.WhileSubscribed(5000),
        initialValue = ClassifiedHints(emptyList(), emptyList())
    )

    val hintsForYou: StateFlow<List<HintEntity>> = classifiedHints
        .map { it.forYou }
        .stateIn(
            scope = viewModelScope,
            started = SharingStarted.WhileSubscribed(5000),
            initialValue = emptyList()
        )

    val hintsByYou: StateFlow<List<HintEntity>> = classifiedHints
        .map { it.byYou }
        .stateIn(
            scope = viewModelScope,
            started = SharingStarted.WhileSubscribed(5000),
            initialValue = emptyList()
        )

    private val hintRoomScope = combine(_historyFilter, _activeRoomIds, _archivedRoomIds, _roomNames) {
            filter, activeIds, archivedIds, roomNames ->
        HintRoomScope(filter, activeIds, archivedIds, roomNames)
    }

    val availableHintPlayers: StateFlow<List<PlayerDisplayInfo>> = combine(
        hintsForYou,
        hintsByYou,
        hintRoomScope
    ) { forYou, byYou, scope ->
        val (filter, activeIds, archivedIds, roomNames) = scope

        fun shouldShow(roomId: Int?): Boolean {
            if (roomId == null) return true // Global items
            return when (filter) {
                is HistoryFilter.Active -> roomId in activeIds
                is HistoryFilter.Archived -> roomId in archivedIds
                is HistoryFilter.All -> true
                is HistoryFilter.Specific -> roomId == filter.roomId
            }
        }

        val relevantForYou = forYou.filter { shouldShow(it.roomDbId) }
        val relevantByYou = byYou.filter { shouldShow(it.roomDbId) }

        val allMentions = (relevantForYou.map { PlayerDisplayInfo(it.itemOwnerName, it.itemOwnerAlias, roomId = it.roomDbId) } +
                relevantByYou.map { PlayerDisplayInfo(it.locationOwnerName, it.locationOwnerAlias, roomId = it.roomDbId) })

        allMentions
            .groupBy { it.key }
            .map { (key, mentions) ->
                val bestAlias = mentions.firstNotNullOfOrNull { it.alias }
                PlayerDisplayInfo(key.name, bestAlias, roomId = key.roomId)
            }
            .withRoomLabelsOnSharedNames(roomNames)
            .sorted()
    }.stateIn(viewModelScope, SharingStarted.WhileSubscribed(5000), emptyList())

    // --- MILESTONES TAB ---
    /**
     * Every tracked slot's milestone progress, null until the first local read lands. Re-read on
     * every cache write, from any source, and whenever history reloads, since plain-item progress
     * is counted from local history. A failed read reports no cache, so the tab offers a retry
     * rather than telling the user they have no milestones. Filtering and sorting are left to
     * the tab, as the Items and Hints tabs do theirs.
     */
    @OptIn(ExperimentalCoroutinesApi::class)
    val milestoneSnapshot: StateFlow<MilestonesSnapshot?> =
        combine(_itemHistory, MilestonesRepository.cacheVersion) { _, version -> version }
            .mapLatest {
                try {
                    MilestonesRepository.loadAllGroups(getApplication())
                } catch (e: CancellationException) {
                    throw e
                } catch (e: Exception) {
                    Log.e("HistoryViewModel", "Failed to read milestone progress", e)
                    MilestonesSnapshot(hasCache = false)
                }
            }
            .stateIn(viewModelScope, SharingStarted.WhileSubscribed(5000), null)

    /** In-flight refreshes this ViewModel started; a count, since a visit and a pull can overlap. */
    private val milestoneRefreshes = MutableStateFlow(0)

    /** This screen's own refreshes, which the pull-to-refresh spinner follows. */
    val isRefreshingMilestones: StateFlow<Boolean> = milestoneRefreshes
        .map { it > 0 }
        .stateIn(viewModelScope, SharingStarted.WhileSubscribed(5000), false)

    /**
     * Any refresh, including one a sync or the widget started, which the tab's loading state
     * follows: losing the refresh lock to one of those must read as loading, not as a failure.
     */
    val isMilestoneCacheLoading: StateFlow<Boolean> =
        combine(milestoneRefreshes, MilestonesRepository.isRefreshing) { own, any -> own > 0 || any }
            .stateIn(viewModelScope, SharingStarted.WhileSubscribed(5000), false)

    private val _milestoneSort = MutableStateFlow(MilestoneSort.fromKey(prefs.getString("ui_milestone_sort", null)))
    val milestoneSort: StateFlow<MilestoneSort> = _milestoneSort

    fun setMilestoneSort(sort: MilestoneSort) {
        _milestoneSort.value = sort
        prefs.edit { putString("ui_milestone_sort", sort.key) }
    }

    /**
     * Refreshes the milestone cache from the server: always when [force] or when nothing has been
     * cached yet, else only once it is older than the repository's staleness window. The cache is
     * shared with the Milestones widget, whose sync-driven refresh is skipped when no widget is
     * placed, so this tab keeps it fresh itself.
     *
     * Pass [trackedRooms] when a fresh roster is in hand. Otherwise the one saved by the last
     * roster load is used to skip a large re-fetch, so a slot tracked since then shows up with
     * the next refresh that has a fresh roster.
     */
    fun refreshMilestones(force: Boolean, trackedRooms: List<RoomWithTrackedSlots>? = null) {
        // Counted before launching, so a cold tab's first frame shows loading, not the failure.
        milestoneRefreshes.update { it + 1 }
        viewModelScope.launch {
            try {
                val app = getApplication<Application>()
                val roster = trackedRooms ?: withContext(Dispatchers.IO) { RosterCache.load(app) }
                // With nothing cached, a recent failure must not hold the staleness gate shut:
                // this is someone looking at an empty tab, not a push storm.
                val hasCache = withContext(Dispatchers.IO) { MilestonesRepository.hasCompletedRefresh(app) }
                if (force || !hasCache) {
                    MilestonesRepository.refreshCache(app, roster)
                } else {
                    MilestonesRepository.refreshCacheIfStale(app, roster)
                }
            } finally {
                milestoneRefreshes.update { it - 1 }
            }
        }
    }

    private val _actionMessage = MutableStateFlow<String?>(null)
    val actionMessage: StateFlow<String?> = _actionMessage

    init {
        val apiService = RetrofitClient.instance
        repository = HistoryRepository.getInstance(application)
        userRepository = UserRepository(apiService)
        fetchUserPreferences()
        // Items are read once, not as a Flow, so a rule change's re-flag has to ask for a
        // reload: without it the list keeps showing what was ignored a moment ago (#464).
        // Only once this ViewModel has loaded history: a reload before Activity was ever opened
        // would fill the list, and HistoryContent then skips its first refreshAllHistory() because
        // the list is not empty. Room already holds the new flags for when that load runs.
        viewModelScope.launch {
            HistorySyncManager.filterFlagsChanged.collect {
                if (rosterApplied) reloadHistory(showSpinner = false)
            }
        }
    }

    fun loadHistoryFor(roomId: Int?, initialSearchQuery: String? = null, initialPlayerFilter: String? = null) {
        currentRoomId = roomId
        _selectedPlayerFilter.value = initialPlayerFilter?.let { PlayerKey(roomId, it) }
        searchQuery.value = initialSearchQuery ?: ""

        if (roomId != null) {
            _historyFilter.value = HistoryFilter.Specific(roomId)
        } else {
            _historyFilter.value = HistoryFilter.Active
        }

        Log.d("HistoryViewModel", "Loading history for Room ID: ${roomId ?: "Global"}")

        refreshAllHistory()
    }

    fun clearAllHistory() {
        viewModelScope.launch {
            isLoading.value = true
            try {
                repository.clearAllHistory()
                _itemHistory.value = emptyList()
                refreshAllHistory()
            } catch (e: Exception) {
                Log.e("HistoryViewModel", "Failed to clear local history", e)
            } finally {
                isLoading.value = false
            }
        }
    }

    fun setHistoryFilter(filter: HistoryFilter) {
        _historyFilter.value = filter
        _selectedPlayerFilter.value = null
        currentRoomId = when (filter) {
            is HistoryFilter.Specific -> filter.roomId
            else -> null
        }
        reloadHistory()
    }

    private var reloadJob: kotlinx.coroutines.Job? = null

    fun reloadHistory(showSpinner: Boolean = true) {
        reloadJob?.cancel()
        reloadJob = viewModelScope.launch { reloadHistoryInternal(showSpinner) }
    }

    /**
     * Reads the local history for the current filter and suspends until it is painted, so
     * [refreshAllHistory] can order its steps around it. Applies the saved roster first when this
     * ViewModel has none yet: the mapping drops every row of a slot it does not know, so a filter
     * change that lands before the roster (a widget or notification opening Activity cold) would
     * otherwise replace a painted list with an empty one (#468).
     */
    private suspend fun reloadHistoryInternal(showSpinner: Boolean) {
        ensureRoster()
        // No roster at all yet (first load ever, nothing saved): every tracked row would be
        // dropped, so leave the list and the spinner to refreshAllHistory instead of flashing
        // "no history".
        if (!rosterApplied) return
        if (showSpinner) {
            isLoading.value = true
        }
        errorMessage.value = null
        try {
            currentPageOffset = 0
            isAllDataLoaded = true // All local data loaded in one shot
            val rawItemEntities = when (val filter = _historyFilter.value) {
                is HistoryFilter.Specific -> {
                    repository.getHistoryForRoom(filter.roomId)
                }
                else -> {
                    repository.getGlobalHistory()
                }
            }
            
            // This path loads the whole table and then holds a second, mapped copy for the
            // lifetime of the ViewModel -- which spans backgrounding, where Play samples
            // dynamic memory. Recorded so a report from a device that died cached carries the
            // row count that produced it, and so the effect of paging this can be measured.
            // A key rather than a breadcrumb because reloadHistory() runs on every filter
            // change and would otherwise churn the fixed-size breadcrumb log.
            // TODO(#277): remove once this path is paged -- this is a probe, not permanent.
            CrashReporter.setKey("history_rows_loaded", rawItemEntities.size)

            _itemHistory.value = mapEntitiesToHistoryItems(rawItemEntities)
            currentPageOffset = rawItemEntities.size
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            errorMessage.value = "Failed to load history: ${e.message}"
            Log.e("HistoryViewModel", "Error reloading history", e)
        } finally {
            if (showSpinner) {
                isLoading.value = false
            }
        }
    }

    private fun fetchUserPreferences() {
        viewModelScope.launch {
            try {
                val profile = RetrofitClient.instance.getUserProfile()
                // Only initialize from API profile if not already set locally in SharedPreferences
                if (!prefs.contains("ui_show_finished")) {
                    ShowFinishedPreference.set(getApplication(), profile.ui_show_finished_default)
                }

                // The definition is server-owned, so unlike the view toggles above it is
                // mirrored on every fetch rather than only when absent locally.
                FinishedDefinitionStore.writeDefault(
                    getApplication(),
                    FinishedDefinition.fromWire(profile.finished_definition_default)
                )
                if (!prefs.contains("ui_show_found_hints")) {
                    _showFoundHints.value = profile.ui_show_found_hints_default
                    prefs.edit(commit = true) { putBoolean("ui_show_found_hints", profile.ui_show_found_hints_default) }
                }
                if (!prefs.contains("ui_show_progression")) {
                    _showProgression.value = profile.ui_show_progression_default
                    prefs.edit(commit = true) { putBoolean("ui_show_progression", profile.ui_show_progression_default) }
                }
                if (!prefs.contains("ui_show_useful")) {
                    _showUseful.value = profile.ui_show_useful_default
                    prefs.edit(commit = true) { putBoolean("ui_show_useful", profile.ui_show_useful_default) }
                }
                if (!prefs.contains("ui_show_filler")) {
                    _showFiller.value = profile.ui_show_filler_default
                    prefs.edit(commit = true) { putBoolean("ui_show_filler", profile.ui_show_filler_default) }
                }
                if (!prefs.contains("ui_show_trap")) {
                    _showTrap.value = profile.ui_show_trap_default
                    prefs.edit(commit = true) { putBoolean("ui_show_trap", profile.ui_show_trap_default) }
                }

                com.jones.aptracker.widget.RecentItemsWidgetUpdater.updateAsync(getApplication())
            } catch (e: Exception) {
                Log.e("HistoryViewModel", "Failed to load user profile for settings", e)
            }
        }
    }

    fun setShowIgnoredItems(show: Boolean) {
        if (_showIgnoredItems.value != show) {
            _showIgnoredItems.value = show
            prefs.edit(commit = true) {
                putBoolean("ui_show_ignored_items", show)
            }
            com.jones.aptracker.widget.RecentItemsWidgetUpdater.updateAsync(getApplication())
        }
    }

    // --- TOGGLE SETTERS ---

    fun setShowFinished(show: Boolean) {
        if (showFinished.value != show) {
            ShowFinishedPreference.set(getApplication(), show)
            saveViewPreferences(showFinished = show)
            com.jones.aptracker.widget.RecentItemsWidgetUpdater.updateAsync(getApplication())
            viewModelScope.launch {
                com.jones.aptracker.widget.MilestonesWidgetUpdater.update(getApplication())
            }
        }
    }

    fun setShowFoundHints(show: Boolean) {
        if (_showFoundHints.value != show) {
            _showFoundHints.value = show
            prefs.edit { putBoolean("ui_show_found_hints", show) }
            saveViewPreferences(showFoundHints = show)

            // The reactive combine flow above handles this locally. The database already holds
            // found hints, because the delta sync carries every hint and its found status, so
            // there is nothing to download (#411).
        }
    }

    fun setShowProgression(show: Boolean) {
        if (_showProgression.value != show) {
            _showProgression.value = show
            prefs.edit { putBoolean("ui_show_progression", show) }
            saveViewPreferences(showProgression = show)
            com.jones.aptracker.widget.RecentItemsWidgetUpdater.updateAsync(getApplication())
        }
    }

    fun setShowUseful(show: Boolean) {
        if (_showUseful.value != show) {
            _showUseful.value = show
            prefs.edit { putBoolean("ui_show_useful", show) }
            saveViewPreferences(showUseful = show)
            com.jones.aptracker.widget.RecentItemsWidgetUpdater.updateAsync(getApplication())
        }
    }
    
    fun setShowFiller(show: Boolean) {
        if (_showFiller.value != show) {
            _showFiller.value = show
            prefs.edit { putBoolean("ui_show_filler", show) }
            saveViewPreferences(showFiller = show)
            com.jones.aptracker.widget.RecentItemsWidgetUpdater.updateAsync(getApplication())
        }
    }

    fun setShowTrap(show: Boolean) {
        if (_showTrap.value != show) {
            _showTrap.value = show
            prefs.edit { putBoolean("ui_show_trap", show) }
            saveViewPreferences(showTrap = show)
            com.jones.aptracker.widget.RecentItemsWidgetUpdater.updateAsync(getApplication())
        }
    }

    fun setUseCondensed(use: Boolean) {
        if (_useCondensed.value != use) {
            _useCondensed.value = use
            // Save to SharedPreferences using KTX
            prefs.edit {
                putBoolean("ui_use_condensed", use)
            }
        }
    }

    private var refreshJob: kotlinx.coroutines.Job? = null

    /** Some roster, saved or from the network, has been applied: the mapping can trust it. */
    private var rosterApplied = false

    /** A roster from the network has been applied; a saved one must not replace it. */
    private var networkRosterApplied = false

    /**
     * Derives the screen's room and slot metadata from a tracked-slots roster: which rooms are
     * active or archived, aliases, finish state, watched slots. Used with the network answer, and
     * on a cold start with the roster [RosterCache] saved, so the screen can paint the phone's
     * history before the network answers (#468).
     *
     * @param fromNetwork False for a saved roster. A saved roster never replaces a network one
     * (the two can be applied concurrently on a cold start), and never writes the per-slot
     * finished definitions, which the Rooms screen may have updated since it was saved.
     */
    private suspend fun applyRoster(trackedRooms: List<RoomWithTrackedSlots>, fromNetwork: Boolean) {
        val isCheeseConnected = settingsManager.isCheeseConnected.first()

        val aliasMap = mutableMapOf<Pair<Int, Int>, String>()
        val liveIcons = mutableMapOf<Int, String>()
        val liveFinishState = mutableMapOf<Pair<Int, String>, SlotFinishState>()
        val watchedKeys = mutableSetOf<Pair<Int, String>>()
        val slotDefinitions = mutableMapOf<Pair<Int, Int>, String?>()
        val roomNameMap = mutableMapOf<Int, String>()
        val validSlotsSet = mutableSetOf<Pair<Int, Int>>()
        val trackedPlayersList = mutableListOf<TrackedPlayer>()

        val activeIds = mutableSetOf<Int>()
        val archivedIds = mutableSetOf<Int>()

        trackedRooms.forEach { room ->
            if (room.is_archived) {
                archivedIds.add(room.room_db_id)
            } else {
                activeIds.add(room.room_db_id)
            }

            liveIcons[room.room_db_id] = room.icon_name
            roomNameMap[room.room_db_id] = room.room_alias

            room.tracked_slots.forEach { slot ->
                validSlotsSet.add(room.room_db_id to slot.slot_id)

                trackedPlayersList.add(
                    TrackedPlayer(
                        roomId = room.room_db_id,
                        playerName = slot.player_name,
                        playerAlias = slot.player_alias,
                        needsBackfill = slot.needs_backfill
                    )
                )

                if (!slot.player_alias.isNullOrBlank()) {
                    aliasMap[room.room_db_id to slot.slot_id] = slot.player_alias
                }
                liveFinishState[room.room_db_id to slot.player_name] = SlotFinishState(
                    slotId = slot.slot_id,
                    isGoaled = slot.is_finished,
                    hasAllChecks = slot.has_all_checks
                )
                slotDefinitions[room.room_db_id to slot.slot_id] = slot.finished_definition
                if (slot.readsAsWatched(isCheeseConnected)) {
                    watchedKeys.add(room.room_db_id to slot.player_name)
                }
            }
        }

        // No suspension from here to the end, so this check and the assignments below are atomic
        // on the main thread with respect to a concurrent apply.
        if (!fromNetwork && networkRosterApplied) return

        _roomNames.value = roomNameMap
        _validTrackedSlots.value = validSlotsSet
        _liveAliases.value = aliasMap
        _liveFinishState.value = liveFinishState
        _watchedPlayerKeys.value = watchedKeys

        if (fromNetwork) {
            // Mirror the per-slot overrides so the widgets, which have no ViewModel
            // and no network call on their load path, resolve them the same way.
            FinishedDefinitionStore.writeOverrides(getApplication(), slotDefinitions)
        }
        _activeRoomIds.value = activeIds
        _archivedRoomIds.value = archivedIds
        _roomIcons.value = liveIcons
        _trackedPlayers.value = trackedPlayersList

        rosterApplied = true
        if (fromNetwork) networkRosterApplied = true
    }

    /**
     * Applies the roster [RosterCache] saved, if this ViewModel has none yet. Never touches the
     * network. A saved roster that cannot be applied is deleted rather than allowed to crash the
     * screen: the file is only rewritten after a network load, so a crash here would repeat on
     * every cold open.
     */
    private suspend fun ensureRoster() {
        if (rosterApplied) return
        val saved = withContext(Dispatchers.IO) { RosterCache.load(getApplication()) } ?: return
        try {
            applyRoster(saved, fromNetwork = false)
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            Log.w("HistoryViewModel", "Saved roster unusable; waiting on the server", e)
            withContext(Dispatchers.IO) { RosterCache.clear(getApplication()) }
        }
    }

    /**
     * @param userInitiated True only for the History screen's pull-to-refresh. It is the one
     * caller that also re-downloads every hint, as a repair path for local hints (#411).
     */
    /**
     * [refreshMilestones] refreshes the milestone cache with the roster this call fetches, rather
     * than racing it with the saved one, which would write the old slot list back into the cache.
     */
    fun refreshAllHistory(userInitiated: Boolean = false, refreshMilestones: Boolean = false) {
        Log.d("HistoryViewModel", "Triggering refresh for Room ID: ${currentRoomId ?: "Global"}")
        refreshJob?.cancel()
        reloadJob?.cancel()
        // Holds the pull spinner from the pull until the roster arrives and the milestone
        // refresh takes over, or until this refresh fails before getting that far.
        if (refreshMilestones) milestoneRefreshes.update { it + 1 }
        refreshJob = viewModelScope.launch {
            errorMessage.value = null

            // Paint the local history before the network round-trip below; STEP 1 reconciles
            // shortly after with the authoritative server response. A warm ViewModel already
            // has the roster from an earlier load. A cold one (first open, process restarted)
            // takes the roster saved by the last load instead of waiting on the server (#468).
            // Awaited, so the spinner below reflects what was actually painted.
            reloadHistoryInternal(showSpinner = false)
            isLoading.value = itemHistory.value.isEmpty()

            try {
                // --- STEP 1: Metadata & Room Setup (Fast) ---
                val trackedRooms = RetrofitClient.instance.getUserTrackedSlots()
                applyRoster(trackedRooms, fromNetwork = true)
                RosterCache.saveUnlessLoggingOut(getApplication(), trackedRooms)
                if (refreshMilestones) refreshMilestones(force = true, trackedRooms = trackedRooms)

                // --- STEP 1.5: Re-align currentRoomId if the room's server database ID changed ---
                var targetRoomId = currentRoomId
                if (targetRoomId != null) {
                    val syncPrefs = getApplication<Application>().getSharedPreferences("ap_tracker_sync_watermarks", Context.MODE_PRIVATE)
                    val migratedId = syncPrefs.getInt("room_id_migration_${targetRoomId}", -1)
                    if (migratedId != -1) {
                        Log.d("HistoryViewModel", "Updating currentRoomId from $targetRoomId to $migratedId due to shared migration record.")
                        currentRoomId = migratedId
                        if (_historyFilter.value is HistoryFilter.Specific) {
                            _historyFilter.value = HistoryFilter.Specific(migratedId)
                        }
                    } else {
                        val db = AppDatabase.getInstance(getApplication())
                        val currentRoomEntity = db.roomDao().getAllRoomsOneShot().find { it.id == targetRoomId }
                        if (currentRoomEntity != null) {
                            val matchingServerRoom = trackedRooms.find { it.room_id == currentRoomEntity.room_id }
                            if (matchingServerRoom != null && matchingServerRoom.room_db_id != targetRoomId) {
                                Log.d("HistoryViewModel", "Updating currentRoomId from $targetRoomId to ${matchingServerRoom.room_db_id} due to server re-alignment.")
                                currentRoomId = matchingServerRoom.room_db_id
                                if (_historyFilter.value is HistoryFilter.Specific) {
                                    _historyFilter.value = HistoryFilter.Specific(matchingServerRoom.room_db_id)
                                }
                            }
                        }
                    }
                }

                // --- STEP 2: Refresh with authoritative metadata ---
                // Awaited, so the spinner never clears over a list that is still loading.
                reloadHistoryInternal(showSpinner = false)
                isLoading.value = false

                // --- STEP 3: Delegate sync execution to HistorySyncManager (ApplicationScope & WorkManager) ---
                HistorySyncManager.triggerSync(getApplication(), currentRoomId, repairHints = userInitiated) {
                    reloadHistory(showSpinner = false)
                }

            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                errorMessage.value = "History Refresh failed: ${e.message}"
                Log.e("HistoryViewModel", "Error during full history refresh", e)
            } finally {
                isLoading.value = false
            }
        }
        if (refreshMilestones) {
            refreshJob?.invokeOnCompletion { milestoneRefreshes.update { it - 1 } }
        }
    }

    fun loadNextPage() {
        if (isAllDataLoaded || _isNextPageLoading.value) return

        viewModelScope.launch {
            _isNextPageLoading.value = true
            try {
                Log.d("HistoryViewModel", "Loading next page of history at offset $currentPageOffset for room: $currentRoomId")
                var nextEntities = if (currentRoomId != null) {
                    repository.getHistoryForRoomPaged(currentRoomId!!, PAGE_SIZE, currentPageOffset)
                } else {
                    repository.getGlobalHistoryPaged(PAGE_SIZE, currentPageOffset)
                }
                
                if (nextEntities.isEmpty()) {
                    // Fetch next page directly from server feed
                    nextEntities = repository.fetchItemHistoryFeed(currentRoomId, PAGE_SIZE, currentPageOffset)
                }

                if (nextEntities.isEmpty()) {
                    isAllDataLoaded = true
                } else {
                    val mappedNext = mapEntitiesToHistoryItems(nextEntities)
                    _itemHistory.value = (_itemHistory.value + mappedNext).distinctBy { it.id }
                    currentPageOffset += nextEntities.size
                    if (nextEntities.size < PAGE_SIZE) {
                        isAllDataLoaded = true
                    }
                }
            } catch (e: Exception) {
                Log.e("HistoryViewModel", "Failed to load next history page", e)
            } finally {
                _isNextPageLoading.value = false
            }
        }
    }

    private fun mapEntitiesToHistoryItems(entities: List<com.jones.aptracker.network.HistoryItemEntity>): List<HistoryItem> {
        val validSlotsSet = _validTrackedSlots.value
        val liveAliases = _liveAliases.value
        val liveIcons = _roomIcons.value
        val liveFinishState = _liveFinishState.value
        
        var filteredCount = 0
        val result = entities.mapNotNull { entity ->
            if (entity.roomId != null && entity.slot_id != null) {
                if (!validSlotsSet.contains(entity.roomId to entity.slot_id)) {
                    filteredCount++
                    return@mapNotNull null
                }
            }

            val liveAlias = if (entity.roomId != null && entity.slot_id != null) {
                liveAliases[entity.roomId to entity.slot_id]
            } else null

            val liveIcon = if (entity.roomId != null) {
                liveIcons[entity.roomId]
            } else null

            // Both facts stay separate here. isPlayerFinished keeps meaning goaled --
            // filtering goes through finishedPlayerKeys, and the row's status icon needs
            // to tell "goaled, still sending" apart from "fully done".
            val live = if (entity.roomId != null) liveFinishState[entity.roomId to entity.playerName] else null
            val isActuallyGoaled = entity.isPlayerFinished || live?.isGoaled == true
            val hasAllChecks = live?.hasAllChecks ?: entity.playerHasAllChecks

            HistoryItem(
                id = entity.id,
                playerName = entity.playerName,
                playerAlias = liveAlias ?: entity.playerAlias,
                itemName = entity.itemName,
                isPlayerFinished = isActuallyGoaled,
                playerHasAllChecks = hasAllChecks,
                itemFlags = entity.itemFlags,
                timestamp = entity.timestamp,
                tracker_id = entity.tracker_id,
                slot_id = entity.slot_id,
                icon_name = liveIcon ?: entity.icon_name,
                room_db_id = entity.roomId,
                host = entity.host,
                receivingGame = entity.receivingGame,
                senderName = entity.senderName,
                senderAlias = entity.senderAlias,
                senderGame = entity.senderGame,
                locationName = entity.locationName,
                receivedCount = entity.receivedCount,
                isIgnored = entity.isIgnored,
                isWhitelisted = entity.isWhitelisted
            )
        }
        return result
    }

    fun onSearchQueryChanged(query: String) { searchQuery.value = query }
    fun clearErrorMessage() { errorMessage.value = null }
    fun clearActionMessage() { _actionMessage.value = null }

    fun onPlayerFilterSelected(player: PlayerKey?) {
        if (_selectedPlayerFilter.value == player) {
            _selectedPlayerFilter.value = null
        } else {
            _selectedPlayerFilter.value = player
        }
    }

    fun ignoreItem(itemName: String, gameName: String?, onComplete: (() -> Unit)? = null) {
        viewModelScope.launch {
            try {
                userRepository.addIgnoreItem(itemName, gameName)
                _actionMessage.value = "Ignored '$itemName'"
                HistorySyncManager.requestFilterRepair(getApplication())
                onComplete?.invoke()
            } catch (e: HttpException) {
                if (e.code() == 409) {
                    errorMessage.value = "'$itemName' is already on your ignore list."
                } else {
                    Log.e("HistoryViewModel", "Failed to ignore item (HTTP ${e.code()})", e)
                    errorMessage.value = "Failed to ignore item."
                }
            } catch (e: Exception) {
                Log.e("HistoryViewModel", "Failed to ignore item", e)
                errorMessage.value = "Failed to ignore item. Check connection."
            }
        }
    }

    fun fetchGroupsForItem(gameName: String, itemName: String, roomDbId: Int?) {
        fetchGroupsJob?.cancel()
        val queryKey = Triple(gameName, itemName, roomDbId)
        latestGroupQuery = queryKey

        val cacheKey = Triple(gameName, itemName, roomDbId)
        val cached = groupsCache[cacheKey]
        if (cached != null) {
            _selectedItemGroups.value = cached
            _isFetchingGroups.value = false
            return
        }

        _selectedItemGroups.value = emptyList()
        _isFetchingGroups.value = true
        fetchGroupsJob = viewModelScope.launch {
            try {
                val groups = RetrofitClient.instance.getItemGroups(gameName, itemName, roomDbId)
                    .filter { !it.equals("Everything", ignoreCase = true) && !it.equals("Everywhere", ignoreCase = true) }
                if (latestGroupQuery == queryKey) {
                    groupsCache[cacheKey] = groups
                    _selectedItemGroups.value = groups
                }
            } catch (e: Exception) {
                Log.e("HistoryViewModel", "Failed to fetch groups for item $itemName in game $gameName", e)
            } finally {
                if (latestGroupQuery == queryKey) {
                    _isFetchingGroups.value = false
                }
            }
        }
    }

    fun clearSelectedGroups() {
        latestGroupQuery = null
        fetchGroupsJob?.cancel()
        _selectedItemGroups.value = emptyList()
        _isFetchingGroups.value = false
    }

    fun ignoreItemGroup(groupName: String, gameName: String, onComplete: (() -> Unit)? = null) {
        viewModelScope.launch {
            try {
                val request = com.jones.aptracker.network.AddIgnoreItemRequest(
                    itemName = groupName,
                    gameName = gameName,
                    isGroup = true
                )
                RetrofitClient.instance.addIgnoreItem(request)
                _actionMessage.value = "Ignored group '$groupName'"
                HistorySyncManager.requestFilterRepair(getApplication())
                onComplete?.invoke()
            } catch (e: HttpException) {
                if (e.code() == 409) {
                    errorMessage.value = "Group '$groupName' is already ignored for this game."
                } else {
                    Log.e("HistoryViewModel", "Failed to ignore item group (HTTP ${e.code()})", e)
                    errorMessage.value = "Failed to ignore item group."
                }
            } catch (e: Exception) {
                Log.e("HistoryViewModel", "Failed to ignore item group", e)
                errorMessage.value = "Failed to ignore item group. Check connection."
            }
        }
    }

    fun whitelistItem(itemName: String, gameName: String?, onComplete: (() -> Unit)? = null) {
        viewModelScope.launch {
            try {
                userRepository.addWhitelistItem(itemName, gameName)
                _actionMessage.value = "Whitelisted '$itemName'"
                HistorySyncManager.requestFilterRepair(getApplication())
                onComplete?.invoke()
            } catch (e: HttpException) {
                if (e.code() == 409) {
                    errorMessage.value = "'$itemName' is already on your whitelist."
                } else {
                    Log.e("HistoryViewModel", "Failed to whitelist item (HTTP ${e.code()})", e)
                    errorMessage.value = "Failed to whitelist item."
                }
            } catch (e: Exception) {
                Log.e("HistoryViewModel", "Failed to whitelist item", e)
                errorMessage.value = "Failed to whitelist item. Check connection."
            }
        }
    }

    fun whitelistItemGroup(groupName: String, gameName: String, onComplete: (() -> Unit)? = null) {
        viewModelScope.launch {
            try {
                val request = com.jones.aptracker.network.AddWhitelistItemRequest(
                    itemName = groupName,
                    gameName = gameName,
                    isGroup = true
                )
                RetrofitClient.instance.addWhitelistItem(request)
                _actionMessage.value = "Whitelisted group '$groupName'"
                HistorySyncManager.requestFilterRepair(getApplication())
                onComplete?.invoke()
            } catch (e: HttpException) {
                if (e.code() == 409) {
                    errorMessage.value = "Group '$groupName' is already whitelisted for this game."
                } else {
                    Log.e("HistoryViewModel", "Failed to whitelist item group (HTTP ${e.code()})", e)
                    errorMessage.value = "Failed to whitelist item group."
                }
            } catch (e: Exception) {
                Log.e("HistoryViewModel", "Failed to whitelist item group", e)
                errorMessage.value = "Failed to whitelist item group. Check connection."
            }
        }
    }

    private fun saveViewPreferences(
        showFinished: Boolean? = null,
        showFoundHints: Boolean? = null,
        showProgression: Boolean? = null,
        showUseful: Boolean? = null,
        showFiller: Boolean? = null,
        showTrap: Boolean? = null
    ) {
        viewModelScope.launch {
            try {
                val params = mutableMapOf<String, Boolean>()
                showFinished?.let { params["ui_show_finished"] = it }
                showFoundHints?.let { params["ui_show_found_hints"] = it }
                showProgression?.let { params["ui_show_progression"] = it }
                showUseful?.let { params["ui_show_useful"] = it }
                showFiller?.let { params["ui_show_filler"] = it }
                showTrap?.let { params["ui_show_trap"] = it }
                // No longer sending use_condensed_messages to API

                if (params.isNotEmpty()) {
                    RetrofitClient.instance.updateUserPreferences(params)
                }
            } catch (e: Exception) {
                Log.e("HistoryViewModel", "Failed to save view preferences", e)
            }
        }
    }
}

private data class HintRoomScope(
    val filter: HistoryFilter,
    val activeIds: Set<Int>,
    val archivedIds: Set<Int>,
    val roomNames: Map<Int, String>
)

/**
 * One slot in the Activity filter: a slot name within a room. A null [roomId]
 * matches the name in any room.
 */
data class PlayerKey(val roomId: Int?, val name: String) {
    fun matches(roomDbId: Int?, playerName: String): Boolean =
        playerName == name && (roomId == null || roomDbId == roomId)
}

data class PlayerDisplayInfo(
    val originalName: String,
    val alias: String?,
    val needsBackfill: Boolean = false,
    val roomId: Int? = null,
    // Set only when another chip shows the same name, so the two can be told apart.
    val roomLabel: String? = null
) : Comparable<PlayerDisplayInfo> {
    val key: PlayerKey get() = PlayerKey(roomId, originalName)

    override fun compareTo(other: PlayerDisplayInfo): Int {
        val byName = this.originalName.compareTo(other.originalName)
        if (byName != 0) return byName
        return (this.roomLabel ?: "").compareTo(other.roomLabel ?: "")
    }
}

internal fun List<PlayerDisplayInfo>.withRoomLabelsOnSharedNames(
    roomNames: Map<Int, String>
): List<PlayerDisplayInfo> {
    val shared = groupingBy { it.originalName }.eachCount().filterValues { it > 1 }.keys
    return map { info ->
        if (info.originalName in shared && info.roomId != null) {
            info.copy(roomLabel = roomNames[info.roomId] ?: "Room ${info.roomId}")
        } else {
            info
        }
    }
}

data class TrackedPlayer(
    val roomId: Int,
    val playerName: String,
    val playerAlias: String?,
    val needsBackfill: Boolean = false
)