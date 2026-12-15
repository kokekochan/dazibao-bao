package app.dazibao

import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Test
import java.time.LocalDate

/** The same frozen vectors the JS, QML and Rust clients are tested against. */
class PickTest {
    @Test
    fun matchesSharedVectors() {
        val text = javaClass.classLoader!!.getResourceAsStream("vectors.json")!!.bufferedReader().use { it.readText() }
        val vectors = JSONObject(text)
        val count = vectors.getInt("count")
        val cases = vectors.getJSONArray("cases")
        for (i in 0 until cases.length()) {
            val c = cases.getJSONObject(i)
            val date = c.getString("date")
            assertEquals(date, c.getLong("day"), Quotes.dayNumber(LocalDate.parse(date)))
            assertEquals(date, c.getInt("index"), Quotes.indexForDay(c.getLong("day"), count))
        }
    }
}
