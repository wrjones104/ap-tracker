package com.jones.aptracker.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.ArrowDropDown
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.filled.RadioButtonUnchecked
import androidx.compose.material.icons.automirrored.filled.Sort
import androidx.compose.material3.Card
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.Icon
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.jones.aptracker.repository.MilestoneGroupDisplay
import com.jones.aptracker.repository.MilestoneItemProgress

enum class MilestoneSort(val key: String, val label: String) {
    CLOSEST_TO_DONE("closest", "Closest to done"),
    BY_SLOT("by_slot", "By room & slot");

    companion object {
        fun fromKey(key: String?): MilestoneSort = entries.find { it.key == key } ?: CLOSEST_TO_DONE
    }
}

private fun groupStatusLabel(group: MilestoneGroupDisplay): String = when {
    group.isComplete -> "Complete"
    group.isServerTracked -> "Tracked on server"
    else -> "${group.totalAcquired}/${group.totalRequired}"
}

/**
 * A milestone group's bar and count. [trailing] sits after the count, for a control that
 * belongs to the line, like the slot detail expand chevron.
 */
@Composable
internal fun MilestoneProgressLine(
    group: MilestoneGroupDisplay,
    modifier: Modifier = Modifier,
    trailing: @Composable RowScope.() -> Unit = {}
) {
    val label = groupStatusLabel(group)
    val accent = if (group.isComplete) finishedGreen() else MaterialTheme.colorScheme.primary
    Row(modifier = modifier, verticalAlignment = Alignment.CenterVertically) {
        // A group made only of item groups the server could not resolve has no bar to draw.
        if (group.isComplete || !group.isServerTracked) {
            LinearProgressIndicator(
                progress = { if (group.isComplete) 1f else group.progressRatio },
                modifier = Modifier
                    .weight(1f)
                    .height(6.dp)
                    .clip(RoundedCornerShape(3.dp))
                    .semantics { contentDescription = "Progress $label" },
                color = accent,
                trackColor = MaterialTheme.colorScheme.onSurfaceVariant.copy(alpha = 0.24f),
                gapSize = 0.dp,
                drawStopIndicator = {}
            )
            Spacer(Modifier.width(8.dp))
        } else {
            Spacer(Modifier.weight(1f))
        }
        Text(
            text = label,
            style = MaterialTheme.typography.labelMedium,
            fontWeight = FontWeight.Bold,
            color = accent,
            maxLines = 1
        )
        trailing()
    }
}

/** One line per requirement: a check, the item, and its count. */
@Composable
internal fun MilestoneItemLines(items: List<MilestoneItemProgress>, modifier: Modifier = Modifier) {
    val done = finishedGreen()
    Column(modifier = modifier, verticalArrangement = Arrangement.spacedBy(4.dp)) {
        items.forEach { item ->
            Row(verticalAlignment = Alignment.CenterVertically) {
                Icon(
                    imageVector = if (item.isComplete) Icons.Default.CheckCircle else Icons.Default.RadioButtonUnchecked,
                    contentDescription = if (item.isComplete) "Done" else null,
                    tint = if (item.isComplete) done else MaterialTheme.colorScheme.onSurfaceVariant.copy(alpha = 0.6f),
                    modifier = Modifier.size(14.dp)
                )
                Spacer(Modifier.width(6.dp))
                Text(
                    text = if (item.isGroup) "${item.itemName} (Group)" else item.itemName,
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    modifier = Modifier.weight(1f)
                )
                Spacer(Modifier.width(8.dp))
                Text(
                    text = item.progressLabel,
                    style = MaterialTheme.typography.labelMedium,
                    color = if (item.isComplete) done else MaterialTheme.colorScheme.onSurfaceVariant
                )
            }
        }
    }
}

/**
 * The Activity tab's third page: milestone progress for every slot the room and slot filters
 * leave in view. Complete groups always sort last; [MilestoneSort] orders the rest.
 */
@Composable
internal fun MilestonesTab(
    historyViewModel: HistoryViewModel,
    searchQuery: String,
    showRoomFilter: Boolean,
    onGroupClick: (roomDbId: Int, slotId: Int) -> Unit
) {
    val snapshot by historyViewModel.milestoneSnapshot.collectAsState()
    val sort by historyViewModel.milestoneSort.collectAsState()
    val availablePlayers by historyViewModel.availablePlayers.collectAsState()
    val selectedPlayer by historyViewModel.selectedPlayerFilter.collectAsState()
    val historyFilter by historyViewModel.historyFilter.collectAsState()
    val activeRoomIds by historyViewModel.activeRoomIds.collectAsState()
    val archivedRoomIds by historyViewModel.archivedRoomIds.collectAsState()
    val showFinished by historyViewModel.showFinished.collectAsState()
    val finishedKeys by historyViewModel.finishedPlayerKeys.collectAsState()
    val isCacheLoading by historyViewModel.isMilestoneCacheLoading.collectAsState()
    val isHistoryLoading by historyViewModel.isLoading.collectAsState()
    // Empty until a roster is applied, and the room filters are empty along with it.
    val trackedSlots by historyViewModel.validTrackedSlots.collectAsState()
    val isRosterLoaded = trackedSlots.isNotEmpty()

    val current = snapshot
    val allGroups = current?.groups.orEmpty()
    val visibleGroups = remember(
        allGroups, searchQuery, selectedPlayer, historyFilter, activeRoomIds, archivedRoomIds,
        showFinished, finishedKeys, trackedSlots
    ) {
        filterMilestoneGroups(
            allGroups, searchQuery, selectedPlayer, historyFilter, activeRoomIds, archivedRoomIds,
            showFinished, finishedKeys, trackedSlots.takeIf { it.isNotEmpty() }
        )
    }

    Column(modifier = Modifier.fillMaxSize()) {
        ActivityFilterRow(
            historyViewModel = historyViewModel,
            showRoomFilter = showRoomFilter,
            players = availablePlayers,
            allLabel = "All Slots"
        )

        when {
            current == null || (!current.hasCache && allGroups.isEmpty() && isCacheLoading) ->
                MilestonesLoading()
            !current.hasCache && allGroups.isEmpty() -> MilestonesMessage {
                Text("Couldn't load milestones.", style = MaterialTheme.typography.bodyMedium)
                Spacer(Modifier.height(8.dp))
                TextButton(onClick = { historyViewModel.refreshMilestones(force = true) }) {
                    Text("Retry")
                }
            }
            // Until the roster lands the room filters match nothing, which would read as
            // "nothing matches" for the moment it takes to arrive.
            !isRosterLoaded && isHistoryLoading -> MilestonesLoading()
            allGroups.isEmpty() -> MilestonesMessage {
                Text("No milestone groups yet.", style = MaterialTheme.typography.bodyMedium)
                Spacer(Modifier.height(4.dp))
                Text(
                    "Add them from a slot's screen, under Milestone Groups.",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    textAlign = TextAlign.Center
                )
            }
            else -> {
                MilestoneSortRow(
                    groups = visibleGroups,
                    sort = sort,
                    onSortSelected = historyViewModel::setMilestoneSort
                )
                if (visibleGroups.isEmpty()) {
                    MilestonesMessage {
                        Text("No milestone groups match these filters.", style = MaterialTheme.typography.bodyMedium)
                    }
                } else {
                    MilestoneList(visibleGroups, sort, onGroupClick)
                }
            }
        }
    }
}

@Composable
private fun MilestonesLoading() = MilestonesMessage {
    CircularProgressIndicator(modifier = Modifier.size(36.dp), strokeWidth = 3.dp)
    Spacer(Modifier.height(16.dp))
    Text("Loading milestones...", style = MaterialTheme.typography.bodyMedium)
}

@Composable
private fun MilestonesMessage(content: @Composable () -> Unit) {
    // Scrollable so the surrounding SwipeRefresh still sees a pull on an empty page.
    Box(
        modifier = Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(32.dp),
        contentAlignment = Alignment.Center
    ) {
        Column(horizontalAlignment = Alignment.CenterHorizontally) { content() }
    }
}

@Composable
private fun MilestoneSortRow(
    groups: List<MilestoneGroupDisplay>,
    sort: MilestoneSort,
    onSortSelected: (MilestoneSort) -> Unit
) {
    var showMenu by remember { mutableStateOf(false) }
    val completeCount = groups.count { it.isComplete }
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(start = 16.dp, end = 8.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        Text(
            text = "${groups.size} ${if (groups.size == 1) "group" else "groups"} · $completeCount complete",
            style = MaterialTheme.typography.labelMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            modifier = Modifier.weight(1f)
        )
        Box {
            TextButton(onClick = { showMenu = true }) {
                Icon(Icons.AutoMirrored.Filled.Sort, contentDescription = null, modifier = Modifier.size(18.dp))
                Spacer(Modifier.width(6.dp))
                Text(sort.label)
                Icon(Icons.Default.ArrowDropDown, contentDescription = null, modifier = Modifier.size(18.dp))
            }
            DropdownMenu(expanded = showMenu, onDismissRequest = { showMenu = false }) {
                MilestoneSort.entries.forEach { option ->
                    DropdownMenuItem(
                        text = { Text(option.label) },
                        leadingIcon = if (option == sort) {
                            { Icon(Icons.Default.CheckCircle, contentDescription = "Selected", modifier = Modifier.size(18.dp)) }
                        } else null,
                        onClick = {
                            showMenu = false
                            onSortSelected(option)
                        }
                    )
                }
            }
        }
    }
}

internal fun filterMilestoneGroups(
    groups: List<MilestoneGroupDisplay>,
    query: String,
    selectedPlayer: PlayerKey?,
    historyFilter: HistoryFilter,
    activeRoomIds: Set<Int>,
    archivedRoomIds: Set<Int>,
    showFinished: Boolean,
    finishedKeys: Set<Pair<Int, String>>,
    /**
     * The roster's (room, slot) pairs, or null before it has loaded. The cache can still hold a
     * slot untracked since its last refresh, whose card would open a slot screen with no slot.
     */
    trackedSlots: Set<Pair<Int, Int>>?
): List<MilestoneGroupDisplay> = groups.filter { group ->
    val isTracked = trackedSlots == null || (group.roomDbId to group.slotId) in trackedSlots
    val matchesRoom = when (historyFilter) {
        is HistoryFilter.Active -> group.roomDbId in activeRoomIds
        is HistoryFilter.Archived -> group.roomDbId in archivedRoomIds
        is HistoryFilter.All -> true
        is HistoryFilter.Specific -> group.roomDbId == historyFilter.roomId
    }
    val matchesPlayer = selectedPlayer?.matches(group.roomDbId, group.playerName) ?: true
    val matchesFinished = showFinished || (group.roomDbId to group.playerName) !in finishedKeys
    val matchesQuery = query.isBlank() ||
        group.name.contains(query, ignoreCase = true) ||
        group.slotName.contains(query, ignoreCase = true) ||
        group.playerName.contains(query, ignoreCase = true) ||
        group.roomAlias.contains(query, ignoreCase = true) ||
        group.items.any { it.itemName.contains(query, ignoreCase = true) }
    isTracked && matchesRoom && matchesPlayer && matchesFinished && matchesQuery
}

/** A run of groups under one heading; [slot] is null for the single unheaded run. */
internal data class MilestoneSection(
    val slot: MilestoneGroupDisplay?,
    val groups: List<MilestoneGroupDisplay>
)

/** Incomplete before complete, then most progress first; ties fall back to the group name. */
private val byCompletionThenProgress = compareBy<MilestoneGroupDisplay> { it.isComplete }
    .thenByDescending { it.progressRatio }
    .thenBy(String.CASE_INSENSITIVE_ORDER) { it.name }

/**
 * [MilestoneSort.CLOSEST_TO_DONE] is one unheaded run; [MilestoneSort.BY_SLOT] is one section
 * per slot, by room then slot name. Complete groups sort last within every run.
 */
internal fun sortMilestoneGroups(groups: List<MilestoneGroupDisplay>, sort: MilestoneSort): List<MilestoneSection> =
    when (sort) {
        MilestoneSort.CLOSEST_TO_DONE -> listOf(MilestoneSection(null, groups.sortedWith(byCompletionThenProgress)))
        // Keyed by room and slot, not slot name: two rooms can each have a slot of the same name.
        // groupBy keeps first-seen order, so sorting first orders the sections.
        MilestoneSort.BY_SLOT -> groups
            .sortedWith(
                compareBy(String.CASE_INSENSITIVE_ORDER, MilestoneGroupDisplay::roomAlias)
                    .thenBy(String.CASE_INSENSITIVE_ORDER, MilestoneGroupDisplay::slotName)
            )
            .groupBy { it.roomDbId to it.slotId }
            .values
            .map { slotGroups -> MilestoneSection(slotGroups.first(), slotGroups.sortedWith(byCompletionThenProgress)) }
    }

@Composable
private fun MilestoneList(
    groups: List<MilestoneGroupDisplay>,
    sort: MilestoneSort,
    onGroupClick: (roomDbId: Int, slotId: Int) -> Unit
) {
    val sections = remember(groups, sort) { sortMilestoneGroups(groups, sort) }

    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(start = 16.dp, end = 16.dp, top = 4.dp, bottom = 16.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp)
    ) {
        sections.forEach { (slot, slotGroups) ->
            if (slot != null) {
                item(key = "header:${slot.roomDbId}:${slot.slotId}") {
                    Text(
                        text = "${slot.slotName} · ${slot.roomAlias}",
                        style = MaterialTheme.typography.titleSmall,
                        fontWeight = FontWeight.Bold,
                        color = MaterialTheme.colorScheme.primary,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                        modifier = Modifier.padding(top = 8.dp)
                    )
                }
            }
            items(slotGroups, key = { "${it.roomDbId}:${it.slotId}:${it.id}" }) { group ->
                MilestoneCard(group, showSlot = slot == null, onClick = { onGroupClick(group.roomDbId, group.slotId) })
            }
        }
    }
}

@Composable
private fun MilestoneCard(group: MilestoneGroupDisplay, showSlot: Boolean, onClick: () -> Unit) {
    Card(onClick = onClick, modifier = Modifier.fillMaxWidth()) {
        Column(modifier = Modifier.padding(horizontal = 14.dp, vertical = 12.dp)) {
            Text(
                text = group.name,
                style = MaterialTheme.typography.titleSmall,
                fontWeight = FontWeight.Bold,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis
            )
            if (showSlot) {
                Text(
                    text = "${group.slotName} · ${group.roomAlias}",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis
                )
            }
            Spacer(Modifier.height(8.dp))
            MilestoneProgressLine(group)
            Spacer(Modifier.height(6.dp))
            Text(
                text = group.items.joinToString(" · ") { item ->
                    val check = if (item.isComplete) "✓ " else ""
                    "$check${item.itemName} ${item.progressLabel}"
                },
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                maxLines = 2,
                overflow = TextOverflow.Ellipsis
            )
        }
    }
}
