package com.jones.aptracker.ui

import com.jones.aptracker.network.WhitelistItem
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class IgnoreWhitelistConflictTest {

    private fun rule(
        id: Int,
        itemName: String,
        gameName: String? = null,
        isGroup: Boolean = false
    ) = WhitelistItem(
        id = id,
        itemName = itemName,
        gameName = gameName,
        isGroup = isGroup,
        createdAt = "2026-12-24T00:00:00Z"
    )

    @Test
    fun matchesExactGlobalAndPerGameCaseInsensitiveWithWhitespace() {
        val whitelist = listOf(
            rule(1, "  blue coin  "),
            rule(2, "Shine Sprite", "Super Mario Sunshine")
        )
        val globalConflicts = findConflictingWhitelistRules("Blue Coin", null, false, whitelist)
        assertEquals(listOf(whitelist[0]), globalConflicts)

        val gameConflicts = findConflictingWhitelistRules(
            "  shine sprite ",
            "super mario sunshine",
            false,
            whitelist
        )
        assertEquals(listOf(whitelist[1]), gameConflicts)
    }

    @Test
    fun matchesWildcardWhitelistOverridingExactIgnore() {
        val starRule = rule(1, "*Coin*", "Super Mario Sunshine")
        val singleCharRule = rule(2, "Blue ?oin", "Super Mario Sunshine")
        val conflicts = findConflictingWhitelistRules(
            "Blue Coin",
            "Super Mario Sunshine",
            false,
            listOf(starRule, singleCharRule)
        )
        assertEquals(listOf(starRule, singleCharRule), conflicts)
        assertEquals(
            WhitelistConflictWarning("Overridden by Whitelist: 2 rules (e.g. '*Coin*')", overridesWholeRule = true),
            describeWhitelistConflicts("Blue Coin", "Super Mario Sunshine", conflicts)
        )
    }

    @Test
    fun exactWhitelistIsAnExceptionToWildcardIgnore() {
        val exactRule = rule(1, "Blue Coin", "Super Mario Sunshine")
        val conflicts = findConflictingWhitelistRules("*Coin*", null, false, listOf(exactRule))
        assertEquals(listOf(exactRule), conflicts)
        assertEquals(
            WhitelistConflictWarning("Whitelist exception: 'Blue Coin' (Super Mario Sunshine)", overridesWholeRule = false),
            describeWhitelistConflicts("*Coin*", null, conflicts)
        )
    }

    @Test
    fun globalWhitelistOverridesGameSpecificIgnore() {
        val globalRule = rule(1, "Blue Coin", null)
        val conflicts = findConflictingWhitelistRules(
            "Blue Coin",
            "Super Mario Sunshine",
            false,
            listOf(globalRule)
        )
        assertEquals(listOf(globalRule), conflicts)
        assertEquals(
            WhitelistConflictWarning("Overridden by Whitelist: 'Blue Coin'", overridesWholeRule = true),
            describeWhitelistConflicts("Blue Coin", "Super Mario Sunshine", conflicts)
        )
    }

    @Test
    fun differentGamesDoNotConflict() {
        val whitelist = listOf(rule(1, "Blue Coin", "Sonic Adventure 2 Battle"))
        val conflicts = findConflictingWhitelistRules(
            "Blue Coin",
            "Super Mario Sunshine",
            false,
            whitelist
        )
        assertTrue(conflicts.isEmpty())
        assertNull(describeWhitelistConflicts("Blue Coin", "Super Mario Sunshine", conflicts))
    }

    @Test
    fun groupToGroupMatchesOnlyOnSameGameAndName() {
        val sameGame = rule(1, "Coins", "Super Mario Sunshine", isGroup = true)
        val otherGame = rule(2, "Coins", "Super Mario 64", isGroup = true)
        val otherName = rule(3, "Shines", "Super Mario Sunshine", isGroup = true)
        val singleItem = rule(4, "Coins", "Super Mario Sunshine", isGroup = false)

        val conflicts = findConflictingWhitelistRules(
            "coins",
            "super mario sunshine",
            true,
            listOf(sameGame, otherGame, otherName, singleItem)
        )
        assertEquals(listOf(sameGame), conflicts)
        assertEquals(
            WhitelistConflictWarning("Overridden by Whitelist group: 'Coins'", overridesWholeRule = true),
            describeWhitelistConflicts("coins", "Super Mario Sunshine", conflicts)
        )
    }

    @Test
    fun oneGameWhitelistIsAnExceptionToGlobalIgnore() {
        val whitelist = listOf(rule(1, "Blue Coin", "Super Mario Sunshine"))
        val conflicts = findConflictingWhitelistRules("Blue Coin", null, false, whitelist)
        assertEquals(
            WhitelistConflictWarning(
                "Whitelist exception: 'Blue Coin' (Super Mario Sunshine)",
                overridesWholeRule = false
            ),
            describeWhitelistConflicts("Blue Coin", null, conflicts)
        )
    }

    @Test
    fun broaderWildcardOverridesNarrowerOneButNotTheReverse() {
        fun overrides(ignoreName: String, whitelistName: String): Boolean? {
            val conflicts = findConflictingWhitelistRules(ignoreName, null, false, listOf(rule(1, whitelistName)))
            return describeWhitelistConflicts(ignoreName, null, conflicts)?.overridesWholeRule
        }
        assertEquals(true, overrides("*Blue Coin*", "*Coin*"))
        assertEquals(true, overrides("*Coin*", "*"))
        assertEquals(true, overrides("Key *", "Key *"))
        assertEquals(false, overrides("*Coin*", "*Blue Coin*"))
        assertEquals(false, overrides("Key *", "Key ?"))
    }

    @Test
    fun namesOnlyTheOverridingRulesWhenExceptionsMatchToo() {
        val whitelist = listOf(rule(1, "Blue Coin"), rule(2, "*Coin*"))
        val conflicts = findConflictingWhitelistRules("*Coin*", null, false, whitelist)
        assertEquals(whitelist, conflicts)
        assertEquals(
            WhitelistConflictWarning("Overridden by Whitelist: '*Coin*'", overridesWholeRule = true),
            describeWhitelistConflicts("*Coin*", null, conflicts)
        )
    }

    @Test
    fun globRetriesLaterPositionsAfterAPartialMatch() {
        assertTrue(globMatches("Small Small Key", "*Small Key"))
        assertTrue(globMatches("Key", "Key*"))
        assertFalse(globMatches("Small Keys", "*Key"))
        assertFalse(globMatches("Key", "Key?"))
    }

    @Test(timeout = 2_000)
    fun repeatedStarsDoNotStallMatching() {
        assertFalse(globMatches("Progressive Sword Upgrade", "****************!"))
    }

    @Test
    fun treatsRegexMetacharactersLiterally() {
        val whitelist = listOf(
            rule(1, "Magic Increase [Sora]", "Kingdom Hearts"),
            rule(2, "Unlock (1I)", "Celeste")
        )
        assertEquals(
            listOf(whitelist[0]),
            findConflictingWhitelistRules("Magic Increase [Sora]", "Kingdom Hearts", false, whitelist)
        )
        assertTrue(
            findConflictingWhitelistRules("Magic Increase S", "Kingdom Hearts", false, whitelist).isEmpty()
        )
        assertEquals(
            listOf(whitelist[1]),
            findConflictingWhitelistRules("Unlock (1I)", "Celeste", false, whitelist)
        )
        assertTrue(
            findConflictingWhitelistRules("Unlock 1I", "Celeste", false, whitelist).isEmpty()
        )
    }
}
