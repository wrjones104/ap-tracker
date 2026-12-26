package com.jones.aptracker.ui

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.util.Log
import android.widget.Toast
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.expandVertically
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.shrinkVertically
import androidx.compose.animation.slideInHorizontally
import androidx.compose.animation.slideOutHorizontally
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.Surface
import com.jones.aptracker.repository.SyncProgressState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.foundation.pager.rememberPagerState
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.filled.ContentCopy
import androidx.compose.material.icons.filled.Flag
import androidx.compose.material.icons.filled.Info
import androidx.compose.material.icons.filled.KeyboardArrowDown
import androidx.compose.material.icons.filled.KeyboardArrowUp
import androidx.compose.material.icons.automirrored.filled.OpenInNew
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.filled.Tune
import androidx.compose.material.icons.filled.VisibilityOff
import androidx.compose.material.icons.filled.Warning
import androidx.compose.material.icons.filled.NotificationsPaused
import androidx.compose.material.icons.automirrored.filled.ViewList
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilledTonalIconButton
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LocalContentColor
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarDuration
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Switch
import androidx.compose.material3.Tab
import androidx.compose.material3.TabRow
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TextField
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.foundation.text.InlineTextContent
import androidx.compose.foundation.text.appendInlineContent
import androidx.compose.ui.text.Placeholder
import androidx.compose.ui.text.PlaceholderVerticalAlign
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.em
import androidx.lifecycle.viewmodel.compose.viewModel
import androidx.compose.material.icons.filled.Visibility
import com.google.accompanist.swiperefresh.SwipeRefresh
import com.google.accompanist.swiperefresh.rememberSwipeRefreshState
import com.jones.aptracker.network.HintEntity
import com.jones.aptracker.network.HistoryItem
import com.jones.aptracker.ui.theme.APTheme
import kotlinx.coroutines.launch
import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.time.format.FormatStyle

/** Inline-content key for the finished-status icon in a history row's main text. */
private const val STATUS_ICON_ID = "finishedStatusIcon"

/** Inline-content key for the watched-slot eye in a history row's main text. */
private const val WATCH_ICON_ID = "watchedSlotIcon"

private const val MILESTONES_PAGE = 2

/** The room chip and slot chips shared by every Activity tab. */
@Composable
internal fun ActivityFilterRow(
    historyViewModel: HistoryViewModel,
    showRoomFilter: Boolean,
    players: List<PlayerDisplayInfo>,
    allLabel: String
) {
    val historyFilter by historyViewModel.historyFilter.collectAsState()
    val availableRooms by historyViewModel.availableRooms.collectAsState()
    val selectedPlayer by historyViewModel.selectedPlayerFilter.collectAsState()
    val useCondensed by historyViewModel.useCondensed.collectAsState()

    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 16.dp, vertical = 8.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        // 1. Room Filter
        if (showRoomFilter) {
            RoomFilterChip(
                currentFilter = historyFilter,
                availableRooms = availableRooms,
                onFilterSelected = { historyViewModel.setHistoryFilter(it) }
            )
            Spacer(modifier = Modifier.width(8.dp))

            Box(
                modifier = Modifier
                    .height(32.dp)
                    .width(1.dp)
                    .padding(vertical = 4.dp)
                    .background(MaterialTheme.colorScheme.outlineVariant)
            )
            Spacer(modifier = Modifier.width(8.dp))
        }

        // 2. Slot chips
        if (players.isNotEmpty()) {
            LazyRow(
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                modifier = Modifier.weight(1f)
            ) {
                item {
                    FilterChip(
                        selected = selectedPlayer == null,
                        onClick = { historyViewModel.onPlayerFilterSelected(null) },
                        label = { Text(allLabel) },
                        colors = FilterChipDefaults.filterChipColors(
                            selectedContainerColor = MaterialTheme.colorScheme.primaryContainer,
                            selectedLabelColor = MaterialTheme.colorScheme.onPrimaryContainer
                        )
                    )
                }
                items(players) { playerInfo ->
                    FilterChip(
                        selected = playerInfo.key == selectedPlayer,
                        onClick = { historyViewModel.onPlayerFilterSelected(playerInfo.key) },
                        label = {
                            val name = getDisplayName(playerInfo.originalName, playerInfo.alias, useCondensed)
                            Text(playerInfo.roomLabel?.let { "$name · $it" } ?: name)
                        },
                        colors = FilterChipDefaults.filterChipColors(
                            selectedContainerColor = MaterialTheme.colorScheme.primaryContainer,
                            selectedLabelColor = MaterialTheme.colorScheme.onPrimaryContainer
                        )
                    )
                }
            }
        }
    }
}

// --- 1. THE REUSABLE CONTENT ---
@OptIn(ExperimentalMaterial3Api::class, ExperimentalFoundationApi::class)
@Composable
fun HistoryContent(
    historyViewModel: HistoryViewModel,
    userViewModel: UserViewModel,
    modifier: Modifier = Modifier,
    onNavigateToSlotDetail: ((Int, Int) -> Unit)? = null
) {

    val isLoading by historyViewModel.isLoading.collectAsState()
    val errorMessage by historyViewModel.errorMessage
    val actionMessage by historyViewModel.actionMessage.collectAsState()
    val searchQuery by historyViewModel.searchQuery

    // Filter States
    val showFoundHints by historyViewModel.showFoundHints.collectAsState()
    val showFinished by historyViewModel.showFinished.collectAsState()
    val useCondensed by historyViewModel.useCondensed.collectAsState()

    // New Type Filter States (Traps Removed)
    val showProgression by historyViewModel.showProgression.collectAsState()
    val showUseful by historyViewModel.showUseful.collectAsState()
    val showFiller by historyViewModel.showFiller.collectAsState()
    val showTrap by historyViewModel.showTrap.collectAsState()

    // Ignored Items filter (isIgnored/isWhitelisted are computed server-side per item)
    val showIgnoredItems by historyViewModel.showIgnoredItems.collectAsState()

    val roomNames by historyViewModel.roomNames.collectAsState()
    val selectedItemGroups by historyViewModel.selectedItemGroups.collectAsState()
    val isFetchingGroups by historyViewModel.isFetchingGroups.collectAsState()

    val dateFormatPresetKey by userViewModel.dateFormatPreset.collectAsState()
    val dateFormatPreset = remember(dateFormatPresetKey) { DateFormatPreset.fromKey(dateFormatPresetKey) }

    var selectedItem by remember { mutableStateOf<HistoryItem?>(null) }
    var selectedHint by remember { mutableStateOf<HintEntity?>(null) }
    var showFilterSheet by remember { mutableStateOf(false) }
    var showSnoozeDialogForSlot by remember { mutableStateOf<Pair<Int, Int>?>(null) }

    val context = LocalContext.current
    val sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)
    val pagerState = rememberPagerState(pageCount = { 3 })
    val coroutineScope = rememberCoroutineScope()
    val snackbarHostState = remember { SnackbarHostState() }

    // Error Handling
    LaunchedEffect(actionMessage) {
        actionMessage?.let {
            snackbarHostState.showSnackbar(it)
            historyViewModel.clearActionMessage()
        }
    }
    LaunchedEffect(errorMessage) {
        errorMessage?.let {
            snackbarHostState.showSnackbar(it, duration = SnackbarDuration.Short)
            historyViewModel.clearErrorMessage()
        }
    }

    // Automatically trigger history refresh on first composition if empty
    LaunchedEffect(Unit) {
        if (historyViewModel.itemHistory.value.isEmpty()) {
            historyViewModel.refreshAllHistory()
        }
    }

    // Refreshes a stale cache on each visit. Edits made elsewhere need no help: every cache
    // write already reaches the tab through MilestonesRepository.cacheVersion.
    LaunchedEffect(pagerState.currentPage) {
        if (pagerState.currentPage == MILESTONES_PAGE) {
            historyViewModel.refreshMilestones(force = false)
        }
    }

    LaunchedEffect(selectedItem) {
        val item = selectedItem
        val game = item?.receivingGame
        if (item != null && !game.isNullOrBlank()) {
            historyViewModel.fetchGroupsForItem(game, item.itemName, item.room_db_id)
        } else {
            historyViewModel.clearSelectedGroups()
        }
    }

    Box(modifier = modifier.fillMaxSize()) {
        val isRefreshingMilestones by historyViewModel.isRefreshingMilestones.collectAsState()
        val swipeRefreshState = rememberSwipeRefreshState(
            isRefreshing = isLoading || (pagerState.currentPage == MILESTONES_PAGE && isRefreshingMilestones)
        )

        SwipeRefresh(
            state = swipeRefreshState,
            onRefresh = {
                historyViewModel.refreshAllHistory(
                    userInitiated = true,
                    refreshMilestones = pagerState.currentPage == MILESTONES_PAGE
                )
            },
            modifier = Modifier.fillMaxSize()
        ) {
            Column(modifier = Modifier.fillMaxSize()) {

                // --- SEARCH & FILTER ROW ---
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(horizontal = 16.dp, vertical = 8.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    TextField(
                        value = searchQuery,
                        onValueChange = { historyViewModel.onSearchQueryChanged(it) },
                        label = { Text("Search") },
                        leadingIcon = { Icon(Icons.Default.Search, contentDescription = null) },
                        modifier = Modifier
                            .weight(1f)
                            .padding(end = 8.dp),
                        singleLine = true
                    )
                    // The Filter Button
                    FilledTonalIconButton(onClick = { showFilterSheet = true }) {
                        Icon(Icons.Default.Tune, contentDescription = "View Options")
                    }
                }

                // --- SYNC PROGRESS BANNER ---
                val syncProgress by historyViewModel.syncProgress.collectAsState(initial = SyncProgressState())
                SyncProgressBanner(syncProgress = syncProgress)

                // --- TABS ---
                TabRow(selectedTabIndex = pagerState.currentPage) {
                    listOf("Items", "Hints", "Milestones").forEachIndexed { index, title ->
                        Tab(
                            selected = pagerState.currentPage == index,
                            onClick = { coroutineScope.launch { pagerState.animateScrollToPage(index) } },
                            text = { Text(title) }
                        )
                    }
                }

                // --- PAGER CONTENT ---
                HorizontalPager(
                    state = pagerState,
                    modifier = Modifier.weight(1f)
                ) { page ->
                    // Always show the room filter chip to allow the user to dynamically clear or change filters
                    val showRoomFilter = true

                    when (page) {
                        0 -> ItemHistoryTab(
                            historyViewModel = historyViewModel,
                            syncProgress = syncProgress,
                            searchQuery = searchQuery,
                            dateFormatPreset = dateFormatPreset,
                            onItemClick = { selectedItem = it },
                            showRoomFilter = showRoomFilter,
                            showIgnoredItems = showIgnoredItems
                        )
                        1 -> HintHistoryTab(
                            historyViewModel = historyViewModel,
                            syncProgress = syncProgress,
                            searchQuery = searchQuery,
                            dateFormatPreset = dateFormatPreset,
                            onHintClick = { selectedHint = it },
                            showRoomFilter = showRoomFilter,
                            showIgnoredItems = showIgnoredItems
                        )
                        MILESTONES_PAGE -> MilestonesTab(
                            historyViewModel = historyViewModel,
                            searchQuery = searchQuery,
                            showRoomFilter = showRoomFilter,
                            onGroupClick = { roomDbId, slotId -> onNavigateToSlotDetail?.invoke(roomDbId, slotId) }
                        )
                    }
                }
            }
        }

        SnackbarHost(
            hostState = snackbarHostState,
            modifier = Modifier.align(Alignment.BottomCenter)
        )
    }

    if (showFilterSheet) {
        ModalBottomSheet(
            onDismissRequest = { showFilterSheet = false },
            sheetState = sheetState
        ) {
            HistoryFilterSheet(
                showFinished = showFinished,
                onShowFinishedChange = { historyViewModel.setShowFinished(it) },
                showFoundHints = showFoundHints,
                onShowFoundHintsChange = { historyViewModel.setShowFoundHints(it) },
                useCondensed = useCondensed,
                onUseCondensedChange = { historyViewModel.setUseCondensed(it) },
                showProgression = showProgression,
                onShowProgressionChange = { historyViewModel.setShowProgression(it) },
                showUseful = showUseful,
                onShowUsefulChange = { historyViewModel.setShowUseful(it) },
                showFiller = showFiller,
                onShowFillerChange = { historyViewModel.setShowFiller(it) },
                showTrap = showTrap,
                onShowTrapChange = { historyViewModel.setShowTrap(it) },
                showIgnoredItems = showIgnoredItems,
                onShowIgnoredItemsChange = { historyViewModel.setShowIgnoredItems(it) },
                isHintTabSelected = pagerState.currentPage == 1,
                isMilestonesTabSelected = pagerState.currentPage == MILESTONES_PAGE,
                onDismiss = { showFilterSheet = false }
            )
        }
    }

    showSnoozeDialogForSlot?.let { (snoozeRoomId, snoozeSlotId) ->
        SnoozeDialog(
            title = "Snooze Player",
            currentSnoozeUntil = null,
            activeSnoozeDetails = emptyList(), // Pass empty list if not using details here
            dateFormatPreset = dateFormatPreset,
            onDismiss = { showSnoozeDialogForSlot = null },
            onSnoozeSelected = { minutes ->
                userViewModel.setSlotSnooze(snoozeRoomId, snoozeSlotId, minutes)
                showSnoozeDialogForSlot = null
            }
        )
    }

    // --- DETAIL SHEETS ---
    if (selectedItem != null) {
        val itemRoomName = selectedItem!!.room_db_id?.let { roomNames[it] } ?: "Unknown Room"

        ModalBottomSheet(onDismissRequest = { selectedItem = null }, sheetState = sheetState) {
            HistoryDetailSheet(
                item = selectedItem!!,
                roomName = itemRoomName,
                dateFormatPreset = dateFormatPreset,
                onOpenTracker = {
                    val cleanHost = (selectedItem!!.host?.takeIf { it.isNotBlank() } ?: "archipelago.gg")
                        .removePrefix("https://").removePrefix("http://")
                    val url = "https://${cleanHost}/tracker/${selectedItem!!.tracker_id}/0/${selectedItem!!.slot_id}"
                    context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)))
                    selectedItem = null
                },
                onIgnoreItem = { game ->
                    historyViewModel.ignoreItem(selectedItem!!.itemName, game) { userViewModel.fetchIgnoreList() }
                    selectedItem = null
                },
                onWhitelistItem = { game ->
                    historyViewModel.whitelistItem(selectedItem!!.itemName, game) { userViewModel.fetchWhitelist() }
                    selectedItem = null
                },
                onSnoozePlayer = {
                    // Only trigger if we have valid IDs
                    selectedItem?.let { item ->
                        val dbId = item.room_db_id
                        val slotId = item.slot_id
                        if (dbId != null && slotId != null) {
                            showSnoozeDialogForSlot = dbId to slotId
                            selectedItem = null // Close sheet
                        }
                    }
                },
                onViewSlot = if (onNavigateToSlotDetail != null && selectedItem?.room_db_id != null && selectedItem?.slot_id != null) {
                    {
                        onNavigateToSlotDetail(selectedItem!!.room_db_id!!, selectedItem!!.slot_id!!)
                        selectedItem = null
                    }
                } else null,
                itemGroups = selectedItemGroups,
                isFetchingGroups = isFetchingGroups,
                onIgnoreGroup = { groupName ->
                    val game = selectedItem?.receivingGame
                    if (!game.isNullOrBlank()) {
                        historyViewModel.ignoreItemGroup(groupName, game) { userViewModel.fetchIgnoreList() }
                    }
                    selectedItem = null
                },
                onWhitelistGroup = { groupName ->
                    val game = selectedItem?.receivingGame
                    if (!game.isNullOrBlank()) {
                        historyViewModel.whitelistItemGroup(groupName, game) { userViewModel.fetchWhitelist() }
                    }
                    selectedItem = null
                }
            )
        }
    }

    if (selectedHint != null) {
        ModalBottomSheet(onDismissRequest = { selectedHint = null }, sheetState = sheetState) {
            HintDetailSheet(hint = selectedHint!!, onDismiss = { selectedHint = null })
        }
    }
}

@Composable
fun HistoryFilterSheet(
    showFinished: Boolean,
    onShowFinishedChange: (Boolean) -> Unit,
    showFoundHints: Boolean,
    onShowFoundHintsChange: (Boolean) -> Unit,
    useCondensed: Boolean,
    onUseCondensedChange: (Boolean) -> Unit,
    showProgression: Boolean,
    onShowProgressionChange: (Boolean) -> Unit,
    showUseful: Boolean,
    onShowUsefulChange: (Boolean) -> Unit,
    showFiller: Boolean,
    onShowFillerChange: (Boolean) -> Unit,
    showTrap: Boolean,
    onShowTrapChange: (Boolean) -> Unit,
    showIgnoredItems: Boolean,
    onShowIgnoredItemsChange: (Boolean) -> Unit,

    isHintTabSelected: Boolean,
    /** Hides the item-only controls, which nothing on the Milestones tab responds to. */
    isMilestonesTabSelected: Boolean,
    onDismiss: () -> Unit
) {
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .verticalScroll(rememberScrollState())
            .padding(16.dp)
            .navigationBarsPadding()
    ) {
        Text(
            text = "View Options",
            style = MaterialTheme.typography.titleLarge,
            modifier = Modifier.padding(bottom = 16.dp)
        )

        if (!isMilestonesTabSelected) {
            Text(
                text = "Item Types",
                style = MaterialTheme.typography.titleMedium,
                modifier = Modifier.padding(bottom = 8.dp),
                color = MaterialTheme.colorScheme.primary
            )
            @OptIn(androidx.compose.foundation.layout.ExperimentalLayoutApi::class)
            androidx.compose.foundation.layout.FlowRow(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                FilterChip(
                    selected = showProgression,
                    onClick = { onShowProgressionChange(!showProgression) },
                    label = { Text("Progression") },
                    leadingIcon = if (showProgression) {
                        { Icon(Icons.Default.Check, null) }
                    } else null
                )
                FilterChip(
                    selected = showUseful,
                    onClick = { onShowUsefulChange(!showUseful) },
                    label = { Text("Useful") },
                    leadingIcon = if (showUseful) {
                        { Icon(Icons.Default.Check, null) }
                    } else null
                )
                FilterChip(
                    selected = showFiller,
                    onClick = { onShowFillerChange(!showFiller) },
                    label = { Text("Filler") },
                    leadingIcon = if (showFiller) {
                        { Icon(Icons.Default.Check, null) }
                    } else null
                )
                FilterChip(
                    selected = showTrap,
                    onClick = { onShowTrapChange(!showTrap) },
                    label = { Text("Trap") },
                    leadingIcon = if (showTrap) {
                        { Icon(Icons.Default.Check, null) }
                    } else null
                )
            }

            HorizontalDivider(modifier = Modifier.padding(vertical = 16.dp))
        }

        // Toggle 1: Show Original Slot Name
        val showOriginalNames = !useCondensed

        Row(
            modifier = Modifier
                .fillMaxWidth()
                .clickable { onUseCondensedChange(!useCondensed) }
                .padding(vertical = 12.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween
        ) {
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    text = "Show Original Slot Name",
                    style = MaterialTheme.typography.bodyLarge
                )
                Text(
                    text = if (showOriginalNames) "Showing 'Alias (Original Slot Name)'" else "Showing Alias only",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
            }
            Switch(
                checked = showOriginalNames,
                onCheckedChange = { isChecked -> onUseCondensedChange(!isChecked) },
                modifier = Modifier.padding(start = 16.dp)
            )
        }

        HorizontalDivider()

        // Toggle 2: Finished Slots
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .clickable { onShowFinishedChange(!showFinished) }
                .padding(vertical = 12.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween
        ) {
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    text = "Show Finished Slots",
                    style = MaterialTheme.typography.bodyLarge
                )
                Text(
                    text = "Include items, hints and milestones for players who have already completed their goal.",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
            }
            Switch(
                checked = showFinished,
                onCheckedChange = onShowFinishedChange,
                modifier = Modifier.padding(start = 16.dp)
            )
        }

        // Toggle 3: Found Hints (Conditional)
        AnimatedVisibility(visible = isHintTabSelected) {
            Column {
                HorizontalDivider()
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .clickable { onShowFoundHintsChange(!showFoundHints) }
                        .padding(vertical = 12.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.SpaceBetween
                ) {
                    Column(modifier = Modifier.weight(1f)) {
                        Text(
                            text = "Show Found Hints",
                            style = MaterialTheme.typography.bodyLarge
                        )
                        Text(
                            text = "Include hints for items that have already been found.",
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant
                        )
                    }
                    Switch(
                        checked = showFoundHints,
                        onCheckedChange = onShowFoundHintsChange,
                        modifier = Modifier.padding(start = 16.dp)
                    )
                }
            }
        }

        if (!isMilestonesTabSelected) {
            HorizontalDivider()

            // Toggle 4: Ignored Items
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .clickable { onShowIgnoredItemsChange(!showIgnoredItems) }
                    .padding(vertical = 12.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween
            ) {
                Column(modifier = Modifier.weight(1f)) {
                    Text(
                        text = "Show Ignored Items",
                        style = MaterialTheme.typography.bodyLarge
                    )
                    Text(
                        text = "Include items/hints that match your ignore list.",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
                Switch(
                    checked = showIgnoredItems,
                    onCheckedChange = onShowIgnoredItemsChange,
                    modifier = Modifier.padding(start = 16.dp)
                )
            }
        }

        Spacer(Modifier.height(24.dp))

        Button(
            onClick = onDismiss,
            modifier = Modifier.fillMaxWidth()
        ) {
            Text("Done")
        }
    }
}

private enum class ItemActionMode { MENU, WHITELIST, IGNORE }

@Composable
fun HistoryDetailSheet(
    item: HistoryItem,
    roomName: String,
    dateFormatPreset: DateFormatPreset,
    onOpenTracker: () -> Unit,
    onIgnoreItem: (String?) -> Unit,
    onWhitelistItem: (String?) -> Unit,
    onSnoozePlayer: () -> Unit,
    onViewSlot: (() -> Unit)? = null,
    itemGroups: List<String> = emptyList(),
    isFetchingGroups: Boolean = false,
    onIgnoreGroup: (String) -> Unit = {},
    onWhitelistGroup: (String) -> Unit = {}
) {
    val formatter = remember(dateFormatPreset) {
        dateFormatPreset.getFormatter(isDetail = true)
    }

    fun formatName(name: String, alias: String?): String {
        return if (alias.isNullOrBlank()) name else "$alias ($name)"
    }

    Column(
        modifier = Modifier
            .fillMaxWidth()
            // Long group and game names wrap each ignore/whitelist button onto several
            // lines, which can push the last buttons below the screen (#368).
            .verticalScroll(rememberScrollState())
            .padding(start = 24.dp, end = 24.dp, top = 24.dp, bottom = 48.dp)
            .navigationBarsPadding()
    ) {
        // --- Header ---
        Row(verticalAlignment = Alignment.CenterVertically) {
            Icon(
                imageVector = getIconByName(item.icon_name),
                contentDescription = null,
                tint = MaterialTheme.colorScheme.primary,
                modifier = Modifier.size(40.dp)
            )
            Spacer(Modifier.width(16.dp))
            Column {
                Text(
                    text = item.itemName,
                    style = MaterialTheme.typography.headlineSmall,
                    fontWeight = FontWeight.Bold
                )
                if ((item.receivedCount ?: 0) > 1) {
                    Text(
                        text = "Total Collected: ${item.receivedCount}",
                        style = MaterialTheme.typography.labelLarge,
                        color = MaterialTheme.colorScheme.primary,
                        fontWeight = FontWeight.Bold,
                        modifier = Modifier.padding(top = 4.dp)
                    )
                }
                Text(
                    text = formatTimestamp(item.timestamp, formatter),
                    style = MaterialTheme.typography.labelMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    modifier = Modifier.padding(top = 2.dp)
                )
            }
        }

        HorizontalDivider(modifier = Modifier.padding(vertical = 16.dp))

        // --- Compact Data Grid (2 Columns) ---
        Row(modifier = Modifier.fillMaxWidth()) {
            // LEFT COLUMN
            Column(modifier = Modifier.weight(1f)) {
                CompactDetailItem(
                    label = "Room",
                    value = roomName
                )
                Spacer(Modifier.height(12.dp))
                CompactDetailItem(
                    label = "Sender",
                    value = if (item.senderName != null && item.senderName != item.playerName) {
                        formatName(item.senderName, item.senderAlias)
                    } else {
                        "Server / Self"
                    }
                )
            }

            Spacer(Modifier.width(16.dp))

            // RIGHT COLUMN
            Column(modifier = Modifier.weight(1f)) {
                if (!item.receivingGame.isNullOrBlank()) {
                    CompactDetailItem(
                        label = "Game",
                        value = item.receivingGame
                    )
                    Spacer(Modifier.height(12.dp))
                }
                CompactDetailItem(
                    label = "Receiver",
                    value = formatName(item.playerName, item.playerAlias)
                )
            }
        }

        Spacer(Modifier.height(24.dp))

        // --- Actions ---
        Button(
            onClick = onOpenTracker,
            modifier = Modifier.fillMaxWidth()
        ) {
            Icon(Icons.AutoMirrored.Filled.OpenInNew, contentDescription = null, modifier = Modifier.size(18.dp))
            Spacer(Modifier.width(8.dp))
            Text("Open in Web Tracker")
        }

        Spacer(Modifier.height(8.dp))

        if (item.slot_id != null && item.room_db_id != null) {
            OutlinedButton(
                onClick = onSnoozePlayer,
                modifier = Modifier.fillMaxWidth(),
                colors = ButtonDefaults.outlinedButtonColors(contentColor = MaterialTheme.colorScheme.secondary)
            ) {
                Icon(Icons.Default.NotificationsPaused, contentDescription = null, modifier = Modifier.size(18.dp))
                Spacer(Modifier.width(8.dp))
                Text("Snooze Player")
            }
            Spacer(Modifier.height(8.dp))
        }

        // View Slot button
        if (item.slot_id != null && item.room_db_id != null && onViewSlot != null) {
            OutlinedButton(
                onClick = onViewSlot,
                modifier = Modifier.fillMaxWidth(),
                colors = ButtonDefaults.outlinedButtonColors(contentColor = MaterialTheme.colorScheme.primary)
            ) {
                Icon(Icons.AutoMirrored.Filled.ViewList, contentDescription = null, modifier = Modifier.size(18.dp))
                Spacer(Modifier.width(8.dp))
                Text("View Slot")
            }
            Spacer(Modifier.height(8.dp))
        }

        // Group fetch loading indicator
        if (isFetchingGroups) {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(vertical = 12.dp),
                horizontalArrangement = Arrangement.Center,
                verticalAlignment = Alignment.CenterVertically
            ) {
                CircularProgressIndicator(
                    modifier = Modifier.size(20.dp),
                    strokeWidth = 2.dp,
                    color = MaterialTheme.colorScheme.primary
                )
                Spacer(Modifier.width(8.dp))
                Text(
                    text = "Checking for item groups...",
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
            }
            Spacer(Modifier.height(8.dp))
        }
        val hasGroups = !isFetchingGroups && !item.receivingGame.isNullOrBlank() && itemGroups.isNotEmpty()

        var actionMode by remember { mutableStateOf(ItemActionMode.MENU) }

        AnimatedContent(
            targetState = actionMode,
            transitionSpec = {
                if (targetState == ItemActionMode.MENU) {
                    (slideInHorizontally(initialOffsetX = { -it / 4 }) + fadeIn())
                        .togetherWith(slideOutHorizontally(targetOffsetX = { it / 4 }) + fadeOut())
                } else {
                    (slideInHorizontally(initialOffsetX = { it / 4 }) + fadeIn())
                        .togetherWith(slideOutHorizontally(targetOffsetX = { -it / 4 }) + fadeOut())
                }
            },
            label = "item-action-mode"
        ) { mode ->
            when (mode) {
                ItemActionMode.MENU -> Column {
                    OutlinedButton(
                        onClick = { actionMode = ItemActionMode.WHITELIST },
                        modifier = Modifier.fillMaxWidth(),
                        colors = ButtonDefaults.outlinedButtonColors(contentColor = MaterialTheme.colorScheme.primary)
                    ) {
                        Icon(Icons.Default.Visibility, contentDescription = null, modifier = Modifier.size(18.dp))
                        Spacer(Modifier.width(8.dp))
                        Text("Whitelist...")
                    }
                    Spacer(Modifier.height(8.dp))

                    OutlinedButton(
                        onClick = { actionMode = ItemActionMode.IGNORE },
                        modifier = Modifier.fillMaxWidth(),
                        colors = ButtonDefaults.outlinedButtonColors(contentColor = MaterialTheme.colorScheme.error)
                    ) {
                        Icon(Icons.Default.VisibilityOff, contentDescription = null, modifier = Modifier.size(18.dp))
                        Spacer(Modifier.width(8.dp))
                        Text("Ignore...")
                    }
                }

                ItemActionMode.WHITELIST -> Column {
                    TextButton(onClick = { actionMode = ItemActionMode.MENU }) {
                        Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = null, modifier = Modifier.size(18.dp))
                        Spacer(Modifier.width(8.dp))
                        Text("Back")
                    }
                    Spacer(Modifier.height(4.dp))

                    if (hasGroups) {
                        itemGroups.forEach { groupName ->
                            OutlinedButton(
                                onClick = { onWhitelistGroup(groupName) },
                                modifier = Modifier.fillMaxWidth(),
                                colors = ButtonDefaults.outlinedButtonColors(contentColor = MaterialTheme.colorScheme.primary)
                            ) {
                                Icon(Icons.Default.Visibility, contentDescription = null, modifier = Modifier.size(18.dp))
                                Spacer(Modifier.width(8.dp))
                                Text("Whitelist group '$groupName' in ${item.receivingGame}")
                            }
                            Spacer(Modifier.height(8.dp))
                        }
                    }

                    if (!item.receivingGame.isNullOrBlank()) {
                        OutlinedButton(
                            onClick = { onWhitelistItem(item.receivingGame) },
                            modifier = Modifier.fillMaxWidth(),
                            colors = ButtonDefaults.outlinedButtonColors(contentColor = MaterialTheme.colorScheme.primary)
                        ) {
                            Icon(Icons.Default.Visibility, contentDescription = null, modifier = Modifier.size(18.dp))
                            Spacer(Modifier.width(8.dp))
                            Text("Whitelist in ${item.receivingGame}")
                        }
                        Spacer(Modifier.height(8.dp))
                    }

                    OutlinedButton(
                        onClick = { onWhitelistItem(null) },
                        modifier = Modifier.fillMaxWidth(),
                        colors = ButtonDefaults.outlinedButtonColors(contentColor = MaterialTheme.colorScheme.primary)
                    ) {
                        Icon(Icons.Default.Visibility, contentDescription = null, modifier = Modifier.size(18.dp))
                        Spacer(Modifier.width(8.dp))
                        Text("Whitelist Globally")
                    }
                }

                ItemActionMode.IGNORE -> Column {
                    TextButton(onClick = { actionMode = ItemActionMode.MENU }) {
                        Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = null, modifier = Modifier.size(18.dp))
                        Spacer(Modifier.width(8.dp))
                        Text("Back")
                    }
                    Spacer(Modifier.height(4.dp))

                    if (item.isWhitelisted) {
                        Surface(
                            modifier = Modifier.fillMaxWidth(),
                            shape = MaterialTheme.shapes.small,
                            color = MaterialTheme.colorScheme.errorContainer
                        ) {
                            Row(
                                modifier = Modifier.padding(12.dp),
                                verticalAlignment = Alignment.CenterVertically
                            ) {
                                Icon(
                                    imageVector = Icons.Default.Warning,
                                    contentDescription = null,
                                    tint = MaterialTheme.colorScheme.onErrorContainer,
                                    modifier = Modifier.size(20.dp)
                                )
                                Spacer(Modifier.width(12.dp))
                                Text(
                                    text = "This item matches a rule on your Whitelist, which overrides your Ignore List. Remove it from your Whitelist to stop notifications.",
                                    style = MaterialTheme.typography.bodySmall,
                                    color = MaterialTheme.colorScheme.onErrorContainer
                                )
                            }
                        }
                        Spacer(Modifier.height(8.dp))
                    }

                    if (hasGroups) {
                        itemGroups.forEach { groupName ->
                            OutlinedButton(
                                onClick = { onIgnoreGroup(groupName) },
                                modifier = Modifier.fillMaxWidth(),
                                colors = ButtonDefaults.outlinedButtonColors(contentColor = MaterialTheme.colorScheme.error)
                            ) {
                                Icon(Icons.Default.VisibilityOff, contentDescription = null, modifier = Modifier.size(18.dp))
                                Spacer(Modifier.width(8.dp))
                                Text("Ignore group '$groupName' in ${item.receivingGame}")
                            }
                            Spacer(Modifier.height(8.dp))
                        }
                    }

                    if (!item.receivingGame.isNullOrBlank()) {
                        OutlinedButton(
                            onClick = { onIgnoreItem(item.receivingGame) },
                            modifier = Modifier.fillMaxWidth(),
                            colors = ButtonDefaults.outlinedButtonColors(contentColor = MaterialTheme.colorScheme.error)
                        ) {
                            Icon(Icons.Default.VisibilityOff, contentDescription = null, modifier = Modifier.size(18.dp))
                            Spacer(Modifier.width(8.dp))
                            Text("Ignore in ${item.receivingGame}")
                        }
                        Spacer(Modifier.height(8.dp))
                    }

                    OutlinedButton(
                        onClick = { onIgnoreItem(null) },
                        modifier = Modifier.fillMaxWidth(),
                        colors = ButtonDefaults.outlinedButtonColors(contentColor = MaterialTheme.colorScheme.error)
                    ) {
                        Icon(Icons.Default.VisibilityOff, contentDescription = null, modifier = Modifier.size(18.dp))
                        Spacer(Modifier.width(8.dp))
                        Text("Ignore Globally")
                    }
                }
            }
        }
    }
}

@Composable
fun CompactDetailItem(label: String, value: String) {
    Column {
        Text(
            text = label.uppercase(),
            style = MaterialTheme.typography.labelSmall,
            fontWeight = FontWeight.Bold,
            color = MaterialTheme.colorScheme.primary
        )
        Text(
            text = value,
            style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurface
        )
    }
}


@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ItemHistoryTab(
    historyViewModel: HistoryViewModel,
    syncProgress: SyncProgressState,
    searchQuery: String,
    dateFormatPreset: DateFormatPreset,
    onItemClick: (HistoryItem) -> Unit,
    showRoomFilter: Boolean,
    showIgnoredItems: Boolean
) {
    val fullHistory by historyViewModel.itemHistory.collectAsState()
    val availablePlayers by historyViewModel.availablePlayers.collectAsState()
    val selectedPlayer by historyViewModel.selectedPlayerFilter.collectAsState()
    val showFinished by historyViewModel.showFinished.collectAsState()
    val finishedKeys by historyViewModel.finishedPlayerKeys.collectAsState()
    val watchedKeys by historyViewModel.watchedPlayerKeys.collectAsState()
    val useCondensed by historyViewModel.useCondensed.collectAsState()

    // Type Filters
    val showProgression by historyViewModel.showProgression.collectAsState()
    val showUseful by historyViewModel.showUseful.collectAsState()
    val showFiller by historyViewModel.showFiller.collectAsState()
    val showTrap by historyViewModel.showTrap.collectAsState()

    val historyFilter by historyViewModel.historyFilter.collectAsState()
    val activeRoomIds by historyViewModel.activeRoomIds.collectAsState()
    val archivedRoomIds by historyViewModel.archivedRoomIds.collectAsState()
    val availableRooms by historyViewModel.availableRooms.collectAsState()

    val formatter = remember(dateFormatPreset) {
        dateFormatPreset.getFormatter(isDetail = false)
    }

    val finishedColor = finishedGreen()

    // Filter Logic
    val itemsToShow = remember(
        fullHistory, searchQuery, selectedPlayer, showFinished, finishedKeys, historyFilter,
        activeRoomIds, archivedRoomIds, showProgression, showUseful, showFiller, showTrap, showIgnoredItems
    ) {
        fullHistory.filter { item ->
            val matchesSearch = searchQuery.isBlank() ||
                    item.playerName.contains(searchQuery, ignoreCase = true) ||
                    item.itemName.contains(searchQuery, ignoreCase = true)

            val matchesRoom = when (val f = historyFilter) {
                is HistoryFilter.Active -> item.room_db_id in activeRoomIds
                is HistoryFilter.Archived -> item.room_db_id in archivedRoomIds
                is HistoryFilter.All -> true
                is HistoryFilter.Specific -> item.room_db_id == f.roomId
            }

            val matchesPlayer = selectedPlayer?.matches(item.room_db_id, item.playerName) ?: true

            val isFinished = if (item.room_db_id != null) {
                finishedKeys.contains(item.room_db_id to item.playerName)
            } else {
                false
            }
            val matchesFinished = showFinished || !isFinished

            // --- TYPE CHECK (Prioritized to match visual colors) ---
            val isProgression = (item.itemFlags and 1) != 0
            val isUseful = (item.itemFlags and 2) != 0
            val isTrap = (item.itemFlags and 4) != 0

            val matchesType = if (isProgression) {
                showProgression
            } else if (isUseful) {
                showUseful
            } else if (isTrap) {
                showTrap
            } else {
                showFiller
            }

            // isIgnored/isWhitelisted are computed server-side (see history_routes.py),
            // since item-group membership isn't known to the client.
            val matchesCategoryOrWhitelist = item.isWhitelisted || matchesType
            val matchesIgnoredOrWhitelist = item.isWhitelisted || (showIgnoredItems || !item.isIgnored)

            matchesSearch && matchesRoom && matchesPlayer && matchesFinished && matchesCategoryOrWhitelist && matchesIgnoredOrWhitelist
        }
    }

    Column(modifier = Modifier.fillMaxSize()) {
        ActivityFilterRow(
            historyViewModel = historyViewModel,
            showRoomFilter = showRoomFilter,
            players = availablePlayers,
            allLabel = "All Slots"
        )

        if (itemsToShow.isEmpty() && !historyViewModel.isLoading.collectAsState().value) {
            val selectedPlayerInfo = availablePlayers.find { it.key == selectedPlayer }
            val isBackfilling = if (selectedPlayer != null) {
                selectedPlayerInfo?.needsBackfill == true
            } else {
                availablePlayers.any { it.needsBackfill }
            }
            val isStillSyncing = syncProgress.isSyncing || syncProgress.hasPendingBackfill || isBackfilling

            Box(
                modifier = Modifier
                    .fillMaxSize()
                    .weight(1f)
                    .verticalScroll(rememberScrollState()),
                contentAlignment = Alignment.Center
            ) {
                if (isStillSyncing) {
                    Column(
                        horizontalAlignment = Alignment.CenterHorizontally,
                        verticalArrangement = Arrangement.Center,
                        modifier = Modifier.padding(16.dp)
                    ) {
                        CircularProgressIndicator(
                            modifier = Modifier.size(36.dp),
                            color = MaterialTheme.colorScheme.primary,
                            strokeWidth = 3.dp
                        )
                        Spacer(modifier = Modifier.height(16.dp))
                        Text(
                            text = "Retrieving history from Archipelago...",
                            style = MaterialTheme.typography.bodyMedium,
                            color = MaterialTheme.colorScheme.onSurfaceVariant
                        )
                        val progressSubtext = if (syncProgress.totalDeltaToFetch > 0) {
                            "Loaded ${syncProgress.itemsFetchedInSync} / ${syncProgress.totalDeltaToFetch} items (${syncProgress.progressPercentage}%)..."
                        } else if (syncProgress.itemsFetchedInSync > 0) {
                            "Loaded ${syncProgress.itemsFetchedInSync} items so far. Populating..."
                        } else {
                            "This may take a moment for large multiworlds."
                        }
                        Text(
                            text = progressSubtext,
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.outline
                        )
                    }
                } else {
                    Text("No item history matches.")
                }
            }
        } else {
            val listState = rememberLazyListState()
            val isNextPageLoading by historyViewModel.isNextPageLoading.collectAsState()

            LaunchedEffect(listState.canScrollForward, fullHistory.size) {
                if (!listState.canScrollForward && fullHistory.isNotEmpty()) {
                    historyViewModel.loadNextPage()
                }
            }

            LazyColumn(
                state = listState,
                modifier = Modifier.weight(1f),
                contentPadding = PaddingValues(16.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                items(itemsToShow, key = { it.id }) { item ->
                    val isClickable = item.tracker_id != null && item.slot_id != null
                    Card(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clickable(enabled = isClickable) {
                                if (isClickable) {
                                    onItemClick(item)
                                }
                            },
                        elevation = CardDefaults.cardElevation(defaultElevation = 2.dp)
                    ) {
                        Row(
                            modifier = Modifier.padding(16.dp),
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Icon(
                                imageVector = getIconByName(item.icon_name),
                                contentDescription = "Item received",
                                tint = MaterialTheme.colorScheme.primary
                            )
                            Spacer(modifier = Modifier.width(16.dp))
                            Column(modifier = Modifier.weight(1f)) {

                                val itemColor = when {
                                    (item.itemFlags and 1) != 0 -> APTheme.colors.progression
                                    (item.itemFlags and 2) != 0 -> APTheme.colors.useful
                                    (item.itemFlags and 4) != 0 -> APTheme.colors.trap
                                    else -> Color.Unspecified
                                }

                                val displayPlayer = getDisplayName(item.playerName, item.playerAlias, useCondensed)
                                val displaySender = getDisplayName(item.senderName, item.senderAlias, useCondensed)

                                // A vector icon rather than a literal emoji: it renders the
                                // same on every device, carries a contentDescription for
                                // screen readers, and can distinguish "goaled, still has
                                // items to send" from "fully done" (issue #262).
                                val fullyDone = item.isPlayerFinished && item.playerHasAllChecks == true
                                val statusIcon = if (fullyDone) Icons.Filled.CheckCircle else Icons.Filled.Flag
                                val statusLabel = if (fullyDone) "Goaled, no items left to send" else "Goaled"

                                // Same eye, same leading position as the rooms list and the
                                // slot detail header, so a slot that reads as watched there
                                // still reads as watched in its activity. Only rows whose
                                // slot is in the live roster can be marked; a cached row for
                                // a slot the user no longer tracks simply is not.
                                val isWatchedRow = item.room_db_id != null &&
                                        watchedKeys.contains(item.room_db_id to item.playerName)
                                val watchTint = MaterialTheme.colorScheme.onSurfaceVariant
                                val inlineStatusIcon = remember(statusIcon, statusLabel, finishedColor, watchTint) {
                                    mapOf(
                                        STATUS_ICON_ID to InlineTextContent(
                                            Placeholder(
                                                width = 1.2.em,
                                                height = 1.2.em,
                                                placeholderVerticalAlign = PlaceholderVerticalAlign.TextCenter
                                            )
                                        ) {
                                            Icon(
                                                imageVector = statusIcon,
                                                contentDescription = statusLabel,
                                                tint = finishedColor
                                            )
                                        },
                                        WATCH_ICON_ID to InlineTextContent(
                                            Placeholder(
                                                width = 1.2.em,
                                                height = 1.2.em,
                                                placeholderVerticalAlign = PlaceholderVerticalAlign.TextCenter
                                            )
                                        ) {
                                            Icon(
                                                imageVector = Icons.Filled.Visibility,
                                                contentDescription = WATCHING_DESCRIPTION,
                                                tint = watchTint
                                            )
                                        }
                                    )
                                }

                                // MAIN TEXT: "Player received Item"
                                Text(
                                    buildAnnotatedString {
                                        // Watch first, then goal: the rooms list orders them
                                        // the same way.
                                        if (isWatchedRow) {
                                            appendInlineContent(WATCH_ICON_ID, WATCHING_DESCRIPTION)
                                            append(" ")
                                        }
                                        if (item.isPlayerFinished) {
                                            appendInlineContent(STATUS_ICON_ID, statusLabel)
                                            append(" ")
                                            withStyle(style = SpanStyle(color = finishedColor, fontWeight = FontWeight.SemiBold)) {
                                                append("$displayPlayer ")
                                            }
                                        } else {
                                            withStyle(style = SpanStyle(fontWeight = FontWeight.SemiBold)) {
                                                append("$displayPlayer ")
                                            }
                                        }

                                        append("received ")

                                        withStyle(style = SpanStyle(color = itemColor, fontWeight = FontWeight.Bold)) {
                                            append(item.itemName)
                                        }
                                    },
                                    inlineContent = inlineStatusIcon,
                                    style = MaterialTheme.typography.bodyLarge
                                )

                                // SUBTEXT: "Sent by Sender • Time"
                                val subtext = buildString {
                                    if (!item.senderName.isNullOrBlank() && item.senderName != item.playerName) {
                                        append("Sent by $displaySender • ")
                                    }
                                    append(formatTimestamp(item.timestamp, formatter))
                                }

                                Text(
                                    text = subtext,
                                    style = MaterialTheme.typography.bodySmall,
                                    color = Color.Gray
                                )
                            }
                        }
                    }
                }

                if (isNextPageLoading) {
                    item {
                        Box(
                            modifier = Modifier
                                .fillMaxWidth()
                                .padding(16.dp),
                            contentAlignment = Alignment.Center
                        ) {
                            androidx.compose.material3.CircularProgressIndicator(
                                modifier = Modifier.size(24.dp),
                                strokeWidth = 2.dp
                            )
                        }
                    }
                }
            }
        }
    }
}

@Composable
fun RoomFilterChip(
    currentFilter: HistoryFilter,
    availableRooms: List<Pair<Int, String>>,
    onFilterSelected: (HistoryFilter) -> Unit
) {
    var expanded by remember { mutableStateOf(false) }

    val label = when (currentFilter) {
        HistoryFilter.Active -> "Active Rooms"
        HistoryFilter.Archived -> "Archived Rooms"
        HistoryFilter.All -> "All History"
        is HistoryFilter.Specific -> availableRooms.find { it.first == currentFilter.roomId }?.second ?: "Unknown Room"
    }

    val isMetaFilter = currentFilter !is HistoryFilter.Specific

    Box {
        FilterChip(
            selected = true,
            onClick = { expanded = true },
            label = {
                Text(
                    text = label,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                    modifier = Modifier.widthIn(max = 160.dp)
                )
            },
            trailingIcon = {
                Icon(
                    imageVector = Icons.Default.KeyboardArrowDown,
                    contentDescription = null,
                    modifier = Modifier.size(16.dp)
                )
            },
            colors = FilterChipDefaults.filterChipColors(
                containerColor = if (isMetaFilter) MaterialTheme.colorScheme.surfaceVariant else MaterialTheme.colorScheme.secondaryContainer,
                labelColor = if (isMetaFilter) MaterialTheme.colorScheme.onSurfaceVariant else MaterialTheme.colorScheme.onSecondaryContainer
            )
        )

        DropdownMenu(
            expanded = expanded,
            onDismissRequest = { expanded = false }
        ) {
            DropdownMenuItem(
                text = { Text("Active Rooms") },
                onClick = { onFilterSelected(HistoryFilter.Active); expanded = false },
                trailingIcon = { if (currentFilter is HistoryFilter.Active) Icon(Icons.Default.Check, null) }
            )
            DropdownMenuItem(
                text = { Text("Archived Rooms") },
                onClick = { onFilterSelected(HistoryFilter.Archived); expanded = false },
                trailingIcon = { if (currentFilter is HistoryFilter.Archived) Icon(Icons.Default.Check, null) }
            )
            DropdownMenuItem(
                text = { Text("All History") },
                onClick = { onFilterSelected(HistoryFilter.All); expanded = false },
                trailingIcon = { if (currentFilter is HistoryFilter.All) Icon(Icons.Default.Check, null) }
            )

            if (availableRooms.isNotEmpty()) {
                HorizontalDivider()
                availableRooms.forEach { (id, name) ->
                    DropdownMenuItem(
                        text = { Text(name) },
                        onClick = {
                            onFilterSelected(HistoryFilter.Specific(id))
                            expanded = false
                        },
                        trailingIcon = {
                            if (currentFilter is HistoryFilter.Specific && currentFilter.roomId == id) {
                                Icon(Icons.Default.Check, null)
                            }
                        }
                    )
                }
            }
        }
    }
}


@Composable
fun HintHistoryTab(
    historyViewModel: HistoryViewModel,
    syncProgress: SyncProgressState,
    searchQuery: String,
    dateFormatPreset: DateFormatPreset,
    onHintClick: (HintEntity) -> Unit,
    showRoomFilter: Boolean,
    showIgnoredItems: Boolean
) {
    val hintsForYou by historyViewModel.hintsForYou.collectAsState()
    val hintsByYou by historyViewModel.hintsByYou.collectAsState()
    val useCondensed by historyViewModel.useCondensed.collectAsState()
    val showFinished by historyViewModel.showFinished.collectAsState()
    val finishedKeys by historyViewModel.finishedPlayerKeys.collectAsState()

    // Type Filters
    val showProgression by historyViewModel.showProgression.collectAsState()
    val showUseful by historyViewModel.showUseful.collectAsState()
    val showFiller by historyViewModel.showFiller.collectAsState()
    val showTrap by historyViewModel.showTrap.collectAsState()

    val availablePlayers by historyViewModel.availableHintPlayers.collectAsState()
    val selectedPlayer by historyViewModel.selectedPlayerFilter.collectAsState()

    val historyFilter by historyViewModel.historyFilter.collectAsState()
    val activeRoomIds by historyViewModel.activeRoomIds.collectAsState()
    val archivedRoomIds by historyViewModel.archivedRoomIds.collectAsState()
    val availableRooms by historyViewModel.availableRooms.collectAsState()

    val formatter = remember(dateFormatPreset) {
        dateFormatPreset.getFormatter(isDetail = false)
    }

    var isForYouExpanded by rememberSaveable { mutableStateOf(true) }
    var isByYouExpanded by rememberSaveable { mutableStateOf(true) }

    val filteredHintsForYou = remember(
        hintsForYou, searchQuery, showFinished, finishedKeys, selectedPlayer,
        historyFilter, activeRoomIds, archivedRoomIds,
        showProgression, showUseful, showFiller, showTrap, showIgnoredItems
    ) {
        filterHints(
            hintsForYou, searchQuery, showFinished, finishedKeys, selectedPlayer,
            historyFilter, activeRoomIds, archivedRoomIds,
            showProgression, showUseful, showFiller, showTrap, showIgnoredItems
        )
    }
    val filteredHintsByYou = remember(
        hintsByYou, searchQuery, showFinished, finishedKeys, selectedPlayer,
        historyFilter, activeRoomIds, archivedRoomIds,
        showProgression, showUseful, showFiller, showTrap, showIgnoredItems
    ) {
        filterHints(
            hintsByYou, searchQuery, showFinished, finishedKeys, selectedPlayer,
            historyFilter, activeRoomIds, archivedRoomIds,
            showProgression, showUseful, showFiller, showTrap, showIgnoredItems
        )
    }

    Column(modifier = Modifier.fillMaxSize()) {

        ActivityFilterRow(
            historyViewModel = historyViewModel,
            showRoomFilter = showRoomFilter,
            players = availablePlayers,
            allLabel = "All"
        )

        if (filteredHintsForYou.isEmpty() && filteredHintsByYou.isEmpty() && !historyViewModel.isLoading.collectAsState().value) {
            Box(
                modifier = Modifier
                    .fillMaxSize()
                    .weight(1f)
                    .verticalScroll(rememberScrollState()),
                contentAlignment = Alignment.Center
            ) {
                if (syncProgress.isSyncing || syncProgress.hasPendingBackfill) {
                    Column(
                        horizontalAlignment = Alignment.CenterHorizontally,
                        verticalArrangement = Arrangement.Center,
                        modifier = Modifier.padding(16.dp)
                    ) {
                        CircularProgressIndicator(
                            modifier = Modifier.size(36.dp),
                            color = MaterialTheme.colorScheme.primary,
                            strokeWidth = 3.dp
                        )
                        Spacer(modifier = Modifier.height(16.dp))
                        Text(
                            text = "Retrieving hint history from Archipelago...",
                            style = MaterialTheme.typography.bodyMedium,
                            color = MaterialTheme.colorScheme.onSurfaceVariant
                        )
                        Text(
                            text = "This may take a moment to populate.",
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.outline
                        )
                    }
                } else {
                    Text("No hint history found.")
                }
            }
        } else {
            LazyColumn(
                modifier = Modifier.weight(1f),
                contentPadding = PaddingValues(16.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp)
            ) {
                if (filteredHintsForYou.isNotEmpty()) {
                    item {
                        SectionHeader(
                            title = "Hints For Your Items",
                            count = filteredHintsForYou.size,
                            isExpanded = isForYouExpanded,
                            onClick = { isForYouExpanded = !isForYouExpanded }
                        )
                    }
                    if (isForYouExpanded) {
                        items(filteredHintsForYou, key = { it.hint_db_id }) { hint ->
                            HintCard(
                                hint = hint,
                                formatter = formatter,
                                useCondensed = useCondensed,
                                onClick = { onHintClick(hint) }
                            )
                        }
                    }
                }

                if (filteredHintsByYou.isNotEmpty()) {
                    item {
                        if (filteredHintsForYou.isNotEmpty()) {
                            Spacer(Modifier.height(16.dp))
                            HorizontalDivider() // Updated Divider
                            Spacer(Modifier.height(16.dp))
                        }
                        SectionHeader(
                            title = "Hints For Items In Your World",
                            count = filteredHintsByYou.size,
                            isExpanded = isByYouExpanded,
                            onClick = { isByYouExpanded = !isByYouExpanded }
                        )
                    }
                    if (isByYouExpanded) {
                        items(filteredHintsByYou, key = { it.hint_db_id }) { hint ->
                            HintCard(
                                hint = hint,
                                formatter = formatter,
                                useCondensed = useCondensed,
                                onClick = { onHintClick(hint) }
                            )
                        }
                    }
                }
            }
        }
    }
}

@Composable
fun HintCard(
    hint: HintEntity,
    formatter: DateTimeFormatter,
    useCondensed: Boolean,
    onClick: () -> Unit
) {
    val cardColors = if (hint.isFound) {
        CardDefaults.cardColors(
            containerColor = MaterialTheme.colorScheme.secondaryContainer,
            contentColor = MaterialTheme.colorScheme.onSecondaryContainer
        )
    } else {
        CardDefaults.cardColors()
    }

    val iconTint = if (hint.isFound) {
        MaterialTheme.colorScheme.onSecondaryContainer
    } else {
        MaterialTheme.colorScheme.primary
    }

    Card(
        modifier = Modifier
            .fillMaxWidth()
            .clickable(onClick = onClick),
        elevation = CardDefaults.cardElevation(defaultElevation = 2.dp),
        colors = cardColors
    ) {
        Row(
            modifier = Modifier.padding(16.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            Icon(
                imageVector = if (hint.isFound) Icons.Default.CheckCircle else Icons.Default.Info,
                contentDescription = if (hint.isFound) "Found" else "Hint",
                tint = iconTint,
                modifier = Modifier.size(24.dp)
            )

            Spacer(modifier = Modifier.width(16.dp))

            Column(modifier = Modifier.weight(1f)) {
                val itemColor = when {
                    (hint.itemFlags and 1) != 0 -> APTheme.colors.progression
                    (hint.itemFlags and 2) != 0 -> APTheme.colors.useful
                    (hint.itemFlags and 4) != 0 -> APTheme.colors.trap
                    else -> Color.Unspecified
                }

                val itemOwner = getDisplayName(hint.itemOwnerName, hint.itemOwnerAlias, useCondensed)
                val locOwner = getDisplayName(hint.locationOwnerName, hint.locationOwnerAlias, useCondensed)

                // Line 1: [ItemOwner]'s [Item]
                Text(
                    buildAnnotatedString {
                        withStyle(style = SpanStyle(fontWeight = FontWeight.SemiBold)) {
                            append("$itemOwner's ")
                        }
                        withStyle(style = SpanStyle(color = itemColor, fontWeight = FontWeight.Bold)) {
                            append(hint.itemName)
                        }
                    },
                    style = MaterialTheme.typography.bodyLarge
                )

                // Line 2: is at [Location]
                Text(
                    text = "is at ${hint.locationName}",
                    style = MaterialTheme.typography.bodyMedium
                )

                // Line 3: in [LocationOwner]'s World • Timestamp
                Text(
                    text = buildAnnotatedString {
                        append("in ")
                        withStyle(style = SpanStyle(fontWeight = FontWeight.Medium)) {
                            append("$locOwner's World")
                        }

                        append(" • ")

                        if (hint.isFound) {
                            withStyle(style = SpanStyle(fontWeight = FontWeight.Bold)) {
                                append("Found")
                            }
                            append(" • ")
                        }
                        append(formatTimestamp(hint.timestamp, formatter))
                    },
                    style = MaterialTheme.typography.bodySmall,
                    color = LocalContentColor.current.copy(alpha = 0.7f)
                )
            }
        }
    }
}

@Composable
fun HintDetailSheet(
    hint: HintEntity,
    onDismiss: () -> Unit
) {
    val context = LocalContext.current

    // Explicit copy text: [ItemOwner]'s [Item] is at [Location] in [LocationOwner]'s World
    val itemOwner = getDisplayName(hint.itemOwnerName, hint.itemOwnerAlias, useCondensed = false)
    val locOwner = getDisplayName(hint.locationOwnerName, hint.locationOwnerAlias, useCondensed = false)
    val copyText = "$itemOwner's ${hint.itemName} is at ${hint.locationName} in $locOwner's World"

    Column(
        modifier = Modifier
            .fillMaxWidth()
            .verticalScroll(rememberScrollState())
            .padding(24.dp)
            .navigationBarsPadding()
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Icon(
                imageVector = Icons.Default.Info,
                contentDescription = null,
                tint = MaterialTheme.colorScheme.secondary,
                modifier = Modifier.size(32.dp)
            )
            Spacer(Modifier.width(16.dp))
            Text(
                text = "Hint Detail",
                style = MaterialTheme.typography.headlineSmall,
                fontWeight = FontWeight.Bold
            )
        }

        Spacer(Modifier.height(16.dp))

        Card(
            colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceVariant),
            modifier = Modifier.fillMaxWidth()
        ) {
            Text(
                text = copyText,
                style = MaterialTheme.typography.bodyLarge,
                modifier = Modifier.padding(16.dp)
            )
        }

        Spacer(Modifier.height(24.dp))

        Button(
            onClick = {
                val clipboard = context.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
                val clip = ClipData.newPlainText("Archipelago Hint", copyText)
                clipboard.setPrimaryClip(clip)
                Toast.makeText(context, "Copied to clipboard", Toast.LENGTH_SHORT).show()
                onDismiss()
            },
            modifier = Modifier.fillMaxWidth()
        ) {
            Icon(Icons.Default.ContentCopy, contentDescription = null, modifier = Modifier.size(18.dp))
            Spacer(Modifier.width(8.dp))
            Text("Copy Text to Clipboard")
        }
    }
}

private fun filterHints(
    hints: List<HintEntity>,
    query: String,
    showFinished: Boolean,
    finishedKeys: Set<Pair<Int, String>>,
    selectedPlayer: PlayerKey?,
    historyFilter: HistoryFilter,
    activeRoomIds: Set<Int>,
    archivedRoomIds: Set<Int>,
    showProgression: Boolean,
    showUseful: Boolean,
    showFiller: Boolean,
    showTrap: Boolean,
    showIgnoredItems: Boolean
): List<HintEntity> {
    return hints.filter { hint ->
        // 1. Room Check
        val matchesRoom = when (val f = historyFilter) {
            is HistoryFilter.Active -> hint.roomDbId in activeRoomIds
            is HistoryFilter.Archived -> hint.roomDbId in archivedRoomIds
            is HistoryFilter.All -> true
            is HistoryFilter.Specific -> hint.roomDbId == f.roomId
        }

        val matchesQuery = if (query.isBlank()) true else {
            hint.itemName.contains(query, ignoreCase = true) ||
                    hint.locationName.contains(query, ignoreCase = true) ||
                    hint.itemOwnerName.contains(query, ignoreCase = true) ||
                    hint.locationOwnerName.contains(query, ignoreCase = true) ||
                    hint.roomAlias.contains(query, ignoreCase = true)
        }

        val isItemOwnerFinished = finishedKeys.contains(hint.roomDbId to hint.itemOwnerName)
        val matchesFinished = showFinished || !isItemOwnerFinished

        val matchesPlayer = if (selectedPlayer == null) true else {
            if (hint.hintType == "for_you") {
                selectedPlayer.matches(hint.roomDbId, hint.itemOwnerName)
            } else {
                selectedPlayer.matches(hint.roomDbId, hint.locationOwnerName)
            }
        }

        // --- TYPE CHECK (Prioritized to match visual colors) ---
        val isProgression = (hint.itemFlags and 1) != 0
        val isUseful = (hint.itemFlags and 2) != 0
        val isTrap = (hint.itemFlags and 4) != 0

        val matchesType = if (isProgression) {
            showProgression
        } else if (isUseful) {
            showUseful
        } else if (isTrap) {
            showTrap
        } else {
            showFiller
        }

        // isIgnored/isWhitelisted are computed server-side (see history_routes.py),
        // since item-group membership isn't known to the client.
        val matchesCategoryOrWhitelist = hint.isWhitelisted || matchesType
        val matchesIgnoredOrWhitelist = hint.isWhitelisted || (showIgnoredItems || !hint.isIgnored)

        matchesRoom && matchesQuery && matchesFinished && matchesPlayer && matchesCategoryOrWhitelist && matchesIgnoredOrWhitelist
    }
}

@Composable
fun SectionHeader(
    title: String,
    count: Int,
    isExpanded: Boolean,
    onClick: () -> Unit
) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .clickable(onClick = onClick)
            .padding(vertical = 8.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.SpaceBetween
    ) {
        Text(
            text = "$title ($count)",
            style = MaterialTheme.typography.titleMedium,
        )
        Icon(
            imageVector = if (isExpanded) Icons.Default.KeyboardArrowUp else Icons.Default.KeyboardArrowDown,
            contentDescription = if (isExpanded) "Collapse" else "Expand"
        )
    }
}

private fun formatTimestamp(isoString: String, formatter: DateTimeFormatter): String {
    return try {
        var cleanString = isoString.trim()

        if (cleanString.contains(" ") && !cleanString.contains("T")) {
            cleanString = cleanString.replace(" ", "T")
        }

        val hasTimeZone = cleanString.endsWith("Z") ||
                (cleanString.indexOfAny(charArrayOf('+', '-'), 10) != -1)

        if (!hasTimeZone) {
            cleanString += "Z"
        }
        val instant = Instant.parse(cleanString)

        instant.atZone(ZoneId.systemDefault()).format(formatter)
    } catch (e: Exception) {
        Log.e("TimestampFormat", "Failed to parse timestamp: '$isoString'", e)
        "Invalid date"
    }
}

@Composable
fun SyncProgressBanner(
    syncProgress: SyncProgressState,
    modifier: Modifier = Modifier
) {
    androidx.compose.animation.AnimatedVisibility(
        visible = syncProgress.isSyncing || syncProgress.isJustCompleted,
        enter = androidx.compose.animation.fadeIn() + androidx.compose.animation.expandVertically(),
        exit = androidx.compose.animation.fadeOut() + androidx.compose.animation.shrinkVertically()
    ) {
        val isCompleted = syncProgress.isJustCompleted && !syncProgress.isSyncing
        val containerColor = if (isCompleted) MaterialTheme.colorScheme.tertiaryContainer else MaterialTheme.colorScheme.primaryContainer
        val contentColor = if (isCompleted) MaterialTheme.colorScheme.onTertiaryContainer else MaterialTheme.colorScheme.onPrimaryContainer
        val iconColor = if (isCompleted) MaterialTheme.colorScheme.tertiary else MaterialTheme.colorScheme.primary

        androidx.compose.material3.Surface(
            color = containerColor,
            contentColor = contentColor,
            modifier = modifier
                .fillMaxWidth()
                .padding(horizontal = 16.dp, vertical = 4.dp),
            shape = androidx.compose.foundation.shape.RoundedCornerShape(10.dp),
            tonalElevation = 2.dp
        ) {
            Column(
                modifier = Modifier.padding(horizontal = 12.dp, vertical = 8.dp)
            ) {
                Row(
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    if (isCompleted) {
                        Icon(
                            imageVector = Icons.Default.CheckCircle,
                            contentDescription = null,
                            tint = iconColor,
                            modifier = Modifier.size(20.dp)
                        )
                        Spacer(modifier = Modifier.width(10.dp))
                        Text(
                            text = if (syncProgress.itemsFetchedInSync > 0)
                                "History sync complete (${syncProgress.itemsFetchedInSync} new items synced)"
                            else
                                "History is up to date",
                            style = MaterialTheme.typography.labelMedium,
                            fontWeight = FontWeight.SemiBold
                        )
                    } else {
                        CircularProgressIndicator(
                            modifier = Modifier.size(16.dp),
                            strokeWidth = 2.dp,
                            color = iconColor
                        )
                        Spacer(modifier = Modifier.width(10.dp))
                        val statusText = if (syncProgress.totalDeltaToFetch > 0) {
                            "Syncing history... ${syncProgress.progressPercentage}% (${syncProgress.itemsFetchedInSync} / ${syncProgress.totalDeltaToFetch} items)"
                        } else if (syncProgress.itemsFetchedInSync > 0) {
                            "Syncing history... (${syncProgress.itemsFetchedInSync} items)"
                        } else {
                            "Checking for updates..."
                        }
                        Text(
                            text = statusText,
                            style = MaterialTheme.typography.labelMedium,
                            fontWeight = FontWeight.Medium,
                            modifier = Modifier.weight(1f)
                        )
                    }
                }
                if (!isCompleted && syncProgress.totalDeltaToFetch > 0) {
                    Spacer(modifier = Modifier.height(6.dp))
                    androidx.compose.material3.LinearProgressIndicator(
                        progress = { syncProgress.progressPercentage / 100f },
                        modifier = Modifier
                            .fillMaxWidth()
                            .height(4.dp),
                        color = iconColor,
                        trackColor = iconColor.copy(alpha = 0.2f)
                    )
                }
            }
        }
    }
}