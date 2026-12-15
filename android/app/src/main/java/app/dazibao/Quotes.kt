package app.dazibao

import android.content.Context
import org.json.JSONObject
import java.time.LocalDate
import java.util.Locale

/** The shared quotes (assets/quotes.json, generated from quotes/quotes.json) and the daily pick. */
data class Quote(
    val id: String,
    val zh: String,
    val pinyin: String,
    val sourceZh: String,
    val sourceEn: String,
    val year: Int,
    val tr: Map<String, String>,
) {
    fun text(lang: String): String = if (lang == "zh") zh else tr[lang] ?: tr["en"] ?: zh
    fun source(lang: String): String = if (lang == "zh") "$sourceZh $year" else "$sourceZh · $sourceEn, $year"
}

object Quotes {
    /** ((day * 2654435761) mod 2^32) mod count, exactly as quotes/pick.js. */
    fun indexForDay(day: Long, count: Int): Int = ((day * 2654435761L and 0xFFFFFFFFL) % count).toInt()

    fun dayNumber(date: LocalDate): Long = date.toEpochDay()

    @Volatile private var cache: Pair<List<String>, List<Quote>>? = null

    private fun load(context: Context): Pair<List<String>, List<Quote>> = cache ?: synchronized(this) {
        cache ?: run {
            val json = context.assets.open("quotes.json").bufferedReader().use { JSONObject(it.readText()) }
            val langs = json.getJSONArray("languages").let { a -> List(a.length()) { a.getString(it) } }
            val quotes = json.getJSONArray("quotes").let { a ->
                List(a.length()) { i ->
                    val q = a.getJSONObject(i)
                    val src = q.getJSONObject("source")
                    val tr = q.getJSONObject("tr")
                    Quote(
                        q.getString("id"), q.getString("zh"), q.getString("pinyin"),
                        src.getString("zh"), src.getString("en"), src.getInt("year"),
                        tr.keys().asSequence().associateWith { tr.getString(it) },
                    )
                }
            }
            (langs to quotes).also { cache = it }
        }
    }

    fun languages(context: Context): List<String> = load(context).first

    fun forDate(context: Context, date: LocalDate = LocalDate.now()): Quote {
        val quotes = load(context).second
        return quotes[indexForDay(dayNumber(date), quotes.size)]
    }

    /** The phone's language if we have it, else English. */
    fun language(context: Context, locale: Locale = Locale.getDefault()): String {
        val base = locale.language.lowercase()
        return if (base in languages(context)) base else "en"
    }
}
