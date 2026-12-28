package com.jones.aptracker.network

import com.google.gson.Gson
import com.google.gson.JsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class TextClientHandshakeTest {

    private val gson = Gson()
    private val slotName = "TerrariaPlayer"

    private fun refusalShownFor(packetJson: String): String {
        val packet = gson.fromJson(packetJson, ApPacket::class.java)
        return connectionRefusedMessage(packet.errors, slotName)
    }

    @Test
    fun `connect sends a blank game so a world's own version requirement is skipped`() {
        val sent = gson.fromJson(
            gson.toJson(textClientConnectPacket(slotName, password = null)),
            JsonObject::class.java
        )

        assertTrue("Archipelago rejects a Connect with no game key", sent.has("game"))
        assertEquals("", sent["game"].asString)
        assertTrue("Archipelago rejects a Connect with no password key", sent.has("password"))
        assertEquals("", sent["password"].asString)
        assertEquals(0, sent["items_handling"].asInt)
        assertEquals(listOf("TextOnly"), sent["tags"].asJsonArray.map { it.asString })
        assertEquals(slotName, sent["name"].asString)
    }

    @Test
    fun `a version refusal is not reported as a password problem`() {
        assertEquals(
            "This room doesn't accept the Archipelago version this app uses.",
            refusalShownFor("""{"cmd":"ConnectionRefused","errors":["IncompatibleVersion"]}""")
        )
    }

    @Test
    fun `an unknown slot names the slot`() {
        assertEquals(
            "This room has no slot named TerrariaPlayer. The room may have moved to a new address.",
            refusalShownFor("""{"cmd":"ConnectionRefused","errors":["InvalidSlot"]}""")
        )
    }

    @Test
    fun `every reason is shown when the server gives several`() {
        assertEquals(
            "Wrong or missing password for this room.\n" +
                "This room doesn't accept the Archipelago version this app uses.",
            refusalShownFor("""{"cmd":"ConnectionRefused","errors":["InvalidPassword","IncompatibleVersion"]}""")
        )
    }

    @Test
    fun `an unrecognized reason is passed through`() {
        assertEquals(
            "The room refused the connection (InvalidItemsHandling).",
            refusalShownFor("""{"cmd":"ConnectionRefused","errors":["InvalidItemsHandling"]}""")
        )
    }

    @Test
    fun `a refusal with no reason does not guess at one`() {
        val expected = "The room refused the connection without giving a reason."
        assertEquals(expected, refusalShownFor("""{"cmd":"ConnectionRefused"}"""))
        assertEquals(expected, refusalShownFor("""{"cmd":"ConnectionRefused","errors":[]}"""))
    }
}
