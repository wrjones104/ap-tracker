package com.jones.aptracker.ui

import com.jones.aptracker.network.WhitelistItem

/**
 * Case-insensitive match where `*` is any run of characters and `?` is any one character.
 * Not a Regex: this runs on every keystroke, and a few `*` in a row make one backtrack for seconds.
 */
internal fun globMatches(text: String, pattern: String): Boolean {
    val name = text.trim().lowercase()
    val glob = pattern.trim().lowercase()
    var nameIndex = 0
    var globIndex = 0
    var lastStar = -1
    var retryFrom = 0

    while (nameIndex < name.length) {
        val token = glob.getOrNull(globIndex)
        when {
            // Before the equality check: callers also pass a pattern as [text], where a `*` in
            // both must still act as a wildcard.
            token == '*' -> {
                lastStar = globIndex++
                retryFrom = nameIndex
            }
            token == '?' || token == name[nameIndex] -> {
                nameIndex++
                globIndex++
            }
            lastStar != -1 -> {
                globIndex = lastStar + 1
                nameIndex = ++retryFrom
            }
            else -> return false
        }
    }
    return glob.drop(globIndex).all { it == '*' }
}

internal fun findConflictingWhitelistRules(
    ignoreItemName: String,
    ignoreGameName: String?,
    ignoreIsGroup: Boolean,
    whitelist: List<WhitelistItem>
): List<WhitelistItem> {
    val ignoreName = ignoreItemName.trim()
    if (ignoreName.isEmpty() || whitelist.isEmpty()) return emptyList()
    val ignoreGame = ignoreGameName?.trim()?.ifBlank { null }

    return whitelist.filter { wl ->
        val wlName = wl.itemName.trim()
        if (wlName.isEmpty()) return@filter false
        val wlGame = wl.gameName?.trim()?.ifBlank { null }

        if (ignoreIsGroup && wl.isGroup) {
            ignoreGame != null && wlGame != null &&
                ignoreGame.equals(wlGame, ignoreCase = true) &&
                ignoreName.equals(wlName, ignoreCase = true)
        } else if (!ignoreIsGroup && !wl.isGroup) {
            val scopeOverlaps = wlGame == null || ignoreGame == null ||
                wlGame.equals(ignoreGame, ignoreCase = true)
            // Two patterns that only might share an item ("Progressive *" and "*Trap") are left
            // out on purpose: most such pairs match nothing in common.
            scopeOverlaps && (globMatches(ignoreName, wlName) || globMatches(wlName, ignoreName))
        } else {
            // Group vs single-item checks need per-room checksum memberships, which
            // HistoryDetailSheet already gets from server-computed item.isWhitelisted.
            false
        }
    }
}

internal data class WhitelistConflictWarning(val text: String, val overridesWholeRule: Boolean)

private fun overridesWholeRule(
    ignoreItemName: String,
    ignoreGameName: String?,
    whitelistRule: WhitelistItem
): Boolean {
    val whitelistGame = whitelistRule.gameName?.trim()?.ifBlank { null }
    val coversScope = whitelistGame == null || whitelistGame.equals(ignoreGameName?.trim(), ignoreCase = true)
    if (!coversScope) return false
    // Doubling each `*` rules out a whitelist `?` standing in for it: "Key ?" does not cover "Key *".
    return whitelistRule.isGroup ||
        (globMatches(ignoreItemName, whitelistRule.itemName) &&
            globMatches(ignoreItemName.replace("*", "**"), whitelistRule.itemName))
}

/**
 * Describes [conflicts], the result of [findConflictingWhitelistRules] for the same ignore rule.
 * A whitelist rule that covers only part of the ignore rule is an exception, not an override:
 * ignoring "*Coin*" but whitelisting "Blue Coin" is a normal setup.
 */
internal fun describeWhitelistConflicts(
    ignoreItemName: String,
    ignoreGameName: String?,
    conflicts: List<WhitelistItem>
): WhitelistConflictWarning? {
    if (conflicts.isEmpty()) return null
    val overriding = conflicts.filter { overridesWholeRule(ignoreItemName, ignoreGameName, it) }
    val described = overriding.ifEmpty { conflicts }
    val prefix = if (overriding.isEmpty()) "Whitelist exception" else "Overridden by Whitelist"
    val first = described.first()

    val text = if (described.size > 1) {
        "$prefix: ${described.size} rules (e.g. '${first.itemName}')"
    } else {
        val gameQualifier = if (ignoreGameName.isNullOrBlank() && !first.gameName.isNullOrBlank()) {
            " (${first.gameName})"
        } else {
            ""
        }
        val groupQualifier = if (first.isGroup) " group" else ""
        "$prefix$groupQualifier: '${first.itemName}'$gameQualifier"
    }
    return WhitelistConflictWarning(text, overridesWholeRule = overriding.isNotEmpty())
}
