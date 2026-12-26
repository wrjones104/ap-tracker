package com.jones.aptracker.ui

import com.jones.aptracker.network.WhitelistItem

internal fun globMatches(text: String, pattern: String): Boolean {
    val normalizedText = text.trim().lowercase()
    val normalizedPattern = pattern.trim().lowercase()
    val regexPattern = buildString {
        append('^')
        val literal = StringBuilder()
        fun flushLiteral() {
            if (literal.isNotEmpty()) {
                append(Regex.escape(literal.toString()))
                literal.setLength(0)
            }
        }
        for (ch in normalizedPattern) {
            when (ch) {
                '*' -> {
                    flushLiteral()
                    append(".*")
                }
                '?' -> {
                    flushLiteral()
                    append('.')
                }
                else -> literal.append(ch)
            }
        }
        flushLiteral()
        append('$')
    }
    return Regex(regexPattern).matches(normalizedText)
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
            scopeOverlaps && (globMatches(ignoreName, wlName) || globMatches(wlName, ignoreName))
        } else {
            // Group vs single-item checks need per-room checksum memberships, which
            // HistoryDetailSheet already gets from server-computed item.isWhitelisted.
            false
        }
    }
}

internal fun formatWhitelistConflictWarning(
    ignoreGameName: String?,
    conflicts: List<WhitelistItem>
): String? {
    if (conflicts.isEmpty()) return null
    if (conflicts.size == 1) {
        val conflict = conflicts.first()
        val gameQualifier = if (ignoreGameName.isNullOrBlank() && !conflict.gameName.isNullOrBlank()) {
            " (${conflict.gameName})"
        } else {
            ""
        }
        val groupQualifier = if (conflict.isGroup) " group" else ""
        return "Overridden by Whitelist$groupQualifier: '${conflict.itemName}'$gameQualifier"
    }
    return "Overridden by ${conflicts.size} Whitelist rules (e.g. '${conflicts.first().itemName}')"
}
