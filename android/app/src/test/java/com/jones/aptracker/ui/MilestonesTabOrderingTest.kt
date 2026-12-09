package com.jones.aptracker.ui

import com.jones.aptracker.repository.MilestoneGroupDisplay
import com.jones.aptracker.repository.MilestoneItemProgress
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

/**
 * The Activity Milestones tab: which groups the shared room and slot filters leave in view,
 * and the two sort orders, both of which keep complete groups last.
 */
class MilestonesTabOrderingTest {

    private val zeldaRoom = 1
    private val metroidRoom = 2

    private fun group(
        id: Int,
        room: Int,
        slot: Int,
        acquired: Int,
        required: Int,
        name: String = "Group $id",
        roomAlias: String = if (room == zeldaRoom) "Zelda Async" else "Metroid Sync",
        player: String = "Link",
        triggered: Boolean = false,
        items: List<MilestoneItemProgress> = listOf(MilestoneItemProgress("Hookshot", acquired, required))
    ) = MilestoneGroupDisplay(
        id = id,
        roomDbId = room,
        roomAlias = roomAlias,
        slotId = slot,
        playerName = player,
        slotName = player,
        name = name,
        isTriggered = triggered,
        items = items,
        totalAcquired = acquired,
        totalRequired = required,
        progressRatio = if (required > 0) acquired.toFloat() / required else 0f
    )

    private fun filter(
        groups: List<MilestoneGroupDisplay>,
        query: String = "",
        selectedPlayer: PlayerKey? = null,
        historyFilter: HistoryFilter = HistoryFilter.All,
        activeRoomIds: Set<Int> = setOf(zeldaRoom, metroidRoom),
        archivedRoomIds: Set<Int> = emptySet(),
        showFinished: Boolean = true,
        finishedKeys: Set<Pair<Int, String>> = emptySet(),
        trackedSlots: Set<Pair<Int, Int>>? = null
    ) = filterMilestoneGroups(
        groups, query, selectedPlayer, historyFilter, activeRoomIds, archivedRoomIds, showFinished, finishedKeys,
        trackedSlots
    ).map { it.id }

    @Test
    fun `closest to done puts complete groups last and the nearest incomplete first`() {
        val groups = listOf(
            group(1, zeldaRoom, 1, acquired = 1, required = 4),
            group(2, zeldaRoom, 1, acquired = 4, required = 4),
            group(3, metroidRoom, 1, acquired = 3, required = 4),
            group(4, metroidRoom, 1, acquired = 0, required = 2, triggered = true)
        )

        val sections = sortMilestoneGroups(groups, MilestoneSort.CLOSEST_TO_DONE)

        assertEquals(1, sections.size)
        assertNull(sections.single().slot)
        assertEquals(listOf(3, 1), sections.single().groups.take(2).map { it.id })
        assertEquals(setOf(2, 4), sections.single().groups.drop(2).map { it.id }.toSet())
    }

    @Test
    fun `by slot orders sections by room then slot and keeps complete groups last in each`() {
        val groups = listOf(
            group(1, zeldaRoom, 1, acquired = 4, required = 4, player = "Link"),
            group(2, zeldaRoom, 1, acquired = 1, required = 4, player = "Link"),
            group(3, metroidRoom, 2, acquired = 2, required = 4, player = "Samus"),
            group(4, zeldaRoom, 3, acquired = 0, required = 1, player = "Impa")
        )

        val sections = sortMilestoneGroups(groups, MilestoneSort.BY_SLOT)

        assertEquals(
            listOf("Metroid Sync" to "Samus", "Zelda Async" to "Impa", "Zelda Async" to "Link"),
            sections.map { it.slot!!.let { slot -> slot.roomAlias to slot.slotName } }
        )
        assertEquals(listOf(2, 1), sections.last().groups.map { it.id })
    }

    @Test
    fun `same slot name in two rooms stays two sections`() {
        val groups = listOf(
            group(1, zeldaRoom, 1, acquired = 1, required = 2, player = "Link"),
            group(2, metroidRoom, 1, acquired = 1, required = 2, player = "Link")
        )

        assertEquals(2, sortMilestoneGroups(groups, MilestoneSort.BY_SLOT).size)
    }

    @Test
    fun `room filter keeps only groups in the chosen scope`() {
        val groups = listOf(
            group(1, zeldaRoom, 1, acquired = 1, required = 2),
            group(2, metroidRoom, 1, acquired = 1, required = 2)
        )

        assertEquals(listOf(2), filter(groups, historyFilter = HistoryFilter.Specific(metroidRoom)))
        assertEquals(
            listOf(1),
            filter(groups, historyFilter = HistoryFilter.Active, activeRoomIds = setOf(zeldaRoom))
        )
        assertEquals(
            listOf(2),
            filter(groups, historyFilter = HistoryFilter.Archived, archivedRoomIds = setOf(metroidRoom))
        )
    }

    @Test
    fun `slot chip matches on room and slot name`() {
        val groups = listOf(
            group(1, zeldaRoom, 1, acquired = 1, required = 2, player = "Link"),
            group(2, metroidRoom, 1, acquired = 1, required = 2, player = "Link"),
            group(3, zeldaRoom, 2, acquired = 1, required = 2, player = "Zelda")
        )

        assertEquals(listOf(1), filter(groups, selectedPlayer = PlayerKey(zeldaRoom, "Link")))
    }

    @Test
    fun `finished slots drop out only when show finished is off`() {
        val groups = listOf(
            group(1, zeldaRoom, 1, acquired = 1, required = 2, player = "Link"),
            group(2, zeldaRoom, 2, acquired = 1, required = 2, player = "Zelda")
        )
        val linkFinished = setOf(zeldaRoom to "Link")

        assertEquals(listOf(2), filter(groups, showFinished = false, finishedKeys = linkFinished))
        assertEquals(listOf(1, 2), filter(groups, showFinished = true, finishedKeys = linkFinished))
    }

    @Test
    fun `search matches group, slot, room and item names`() {
        val groups = listOf(
            group(1, zeldaRoom, 1, acquired = 0, required = 1, name = "Dungeon keys"),
            group(
                2, metroidRoom, 1, acquired = 0, required = 1, player = "Samus",
                items = listOf(MilestoneItemProgress("Varia Suit", 0, 1))
            )
        )

        assertEquals(listOf(1), filter(groups, query = "dungeon"))
        assertEquals(listOf(2), filter(groups, query = "samus"))
        assertEquals(listOf(2), filter(groups, query = "metroid"))
        assertEquals(listOf(2), filter(groups, query = "varia"))
    }

    @Test
    fun `search matches the original slot name behind an alias`() {
        val aliased = group(1, zeldaRoom, 1, acquired = 0, required = 1, player = "Link").copy(slotName = "Hero")

        assertEquals(listOf(1), filter(listOf(aliased), query = "hero"))
        assertEquals(listOf(1), filter(listOf(aliased), query = "link"))
    }

    @Test
    fun `a slot untracked since the last cache refresh drops out once the roster is known`() {
        val groups = listOf(
            group(1, zeldaRoom, 1, acquired = 1, required = 2),
            group(2, zeldaRoom, 2, acquired = 1, required = 2)
        )

        assertEquals(listOf(1), filter(groups, trackedSlots = setOf(zeldaRoom to 1)))
        assertEquals(listOf(1, 2), filter(groups, trackedSlots = null))
    }
}
