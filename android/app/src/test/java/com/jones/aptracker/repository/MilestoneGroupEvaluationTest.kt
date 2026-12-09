package com.jones.aptracker.repository

import com.jones.aptracker.network.ThresholdGroupItem
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * How one milestone group's progress is worked out from the server's counts and local history,
 * which the widget, slot detail and the Activity Milestones tab all show.
 */
class MilestoneGroupEvaluationTest {

    private fun evaluate(
        requirements: List<ThresholdGroupItem>,
        localCounts: Map<String, Int> = emptyMap(),
        isTriggered: Boolean = false
    ) = MilestonesRepository.evaluateGroup(
        groupId = 7,
        slotId = 3,
        groupName = "Dungeon kit",
        isTriggered = isTriggered,
        requirements = requirements,
        roomDbId = 1,
        roomAlias = "Zelda Async",
        playerName = "Link",
        slotName = "Link",
        countsByItem = localCounts
    )

    @Test
    fun `a plain item takes the higher of the local and server counts`() {
        val group = evaluate(
            requirements = listOf(
                ThresholdGroupItem(item_name = "Small Key", quantity = 4, acquired = 1),
                ThresholdGroupItem(item_name = "Bomb Bag", quantity = 2, acquired = 2)
            ),
            localCounts = mapOf("small key" to 3, "bomb bag" to 0)
        )

        assertEquals(listOf(3, 2), group.items.map { it.quantityAcquired })
        assertEquals(5, group.totalAcquired)
        assertEquals(6, group.totalRequired)
        assertFalse(group.isComplete)
    }

    @Test
    fun `counts are capped at what the requirement asks for`() {
        val group = evaluate(
            requirements = listOf(ThresholdGroupItem(item_name = "Rupee", quantity = 2, acquired = 9))
        )

        assertEquals("2/2", group.items.single().progressLabel)
        assertTrue(group.isComplete)
    }

    @Test
    fun `an item group uses the server count and ignores local history`() {
        val group = evaluate(
            requirements = listOf(ThresholdGroupItem(item_name = "Swords", quantity = 3, is_group = true, acquired = 2)),
            localCounts = mapOf("swords" to 3)
        )

        assertEquals(2, group.items.single().quantityAcquired)
        assertFalse(group.isComplete)
    }

    @Test
    fun `an unresolved item group keeps the group from reading complete`() {
        val group = evaluate(
            requirements = listOf(
                ThresholdGroupItem(item_name = "Hookshot", quantity = 1, acquired = 1),
                ThresholdGroupItem(item_name = "Swords", quantity = 3, is_group = true, acquired = null)
            )
        )

        assertTrue(group.items.last().isIndeterminate)
        assertEquals("—", group.items.last().progressLabel)
        assertEquals(1, group.totalRequired)
        assertFalse(group.isComplete)
    }

    @Test
    fun `a triggered group is complete whatever the counts say`() {
        val group = evaluate(
            requirements = listOf(ThresholdGroupItem(item_name = "Swords", quantity = 3, is_group = true, acquired = null)),
            isTriggered = true
        )

        assertTrue(group.isComplete)
    }
}
