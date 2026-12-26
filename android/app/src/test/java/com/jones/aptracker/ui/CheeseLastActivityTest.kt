package com.jones.aptracker.ui

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class CheeseLastActivityTest {

    @Test
    fun returnsLastActivityWhenNewerWithDifferentPrecision() {
        val lastChecked = "2026-12-17T19:06:24.870Z"
        val lastActivity = "2026-12-21T23:01:21.515589Z"
        assertEquals(lastActivity, latestIsoTimestamp(lastChecked, lastActivity))
    }

    @Test
    fun returnsLastCheckedWhenNewerAfterStillBk() {
        val lastChecked = "2026-12-25T23:39:07.975Z"
        val lastActivity = "2026-12-21T23:01:21.515589Z"
        assertEquals(lastChecked, latestIsoTimestamp(lastChecked, lastActivity))
    }

    @Test
    fun fallsBackWhenEitherIsNullOrBlank() {
        val ts = "2026-12-21T23:01:21.515589Z"
        assertEquals(ts, latestIsoTimestamp(null, ts))
        assertEquals(ts, latestIsoTimestamp("", ts))
        assertEquals(ts, latestIsoTimestamp("   ", ts))
        assertEquals(ts, latestIsoTimestamp(ts, null))
        assertEquals(ts, latestIsoTimestamp(ts, ""))
        assertEquals(ts, latestIsoTimestamp(ts, "   "))
    }

    @Test
    fun returnsNullWhenBothAreNullOrBlank() {
        assertNull(latestIsoTimestamp(null, null))
        assertNull(latestIsoTimestamp("", "   "))
    }

    @Test
    fun fallsBackToParseableTimestampWhenOtherIsInvalid() {
        val valid = "2026-12-21T23:01:21Z"
        assertEquals(valid, latestIsoTimestamp("not-a-timestamp", valid))
        assertEquals(valid, latestIsoTimestamp(valid, "not-a-timestamp"))
    }
}
