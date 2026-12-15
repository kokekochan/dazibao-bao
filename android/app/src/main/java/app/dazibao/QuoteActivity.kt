package app.dazibao

import android.app.Activity
import android.content.Intent
import android.content.res.Configuration
import android.content.res.Resources
import android.webkit.WebView
import android.webkit.RenderProcessGoneDetail
import android.view.ViewGroup
import android.webkit.WebViewClient
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import org.json.JSONArray
import android.content.ClipData
import android.content.ClipboardManager
import android.graphics.Typeface
import android.media.MediaPlayer
import android.media.PlaybackParams
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import android.window.OnBackInvokedDispatcher
import android.text.Editable
import android.text.SpannableString
import android.text.Spanned
import android.text.TextWatcher
import android.text.style.BackgroundColorSpan
import android.util.TypedValue
import android.view.View
import android.widget.Button
import android.widget.CheckBox
import android.widget.EditText
import android.widget.GridLayout
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import org.json.JSONObject
import java.time.LocalDate
import java.util.Locale

/**
 * The app: "Today" (the daily card) and "Book" (the whole Quotations, bundled
 * as assets/book.json at build time), with recitations from assets/audio/.
 * The home-screen widget stays daily-only; this is where the book lives.
 */
class QuoteActivity : Activity() {
    private lateinit var lesson: WebView
    private var ready = false
    private var fallback: ScrollView? = null
    private var language: String? = null
    private lateinit var labels: Resources
    private var offset = 0L
    private var showingBook = false
    private var chapterOpen = 0            // 0 = contents
    private var query = ""
    private var player: MediaPlayer? = null
    private var playingId: String? = null
    private var playingButton: Button? = null
    private var playingLabel: CharSequence? = null
    private var speech: TextToSpeech? = null

    private data class BookQuote(val id: String, val text: String, val source: String)
    private data class Chapter(val n: Int, val title: String, val quotes: List<BookQuote>)

    private val hasBook by lazy { "book.json" in assets.list("").orEmpty() }
    private val hasCourse by lazy { "course.json" in assets.list("lesson").orEmpty() }
    private val book: List<Chapter>? by lazy {
        runCatching {
            val json = assets.open("book.json").bufferedReader().use { JSONObject(it.readText()) }
            val chapters = json.getJSONArray("chapters")
            List(chapters.length()) { i ->
                val c = chapters.getJSONObject(i)
                val qs = c.getJSONArray("quotes")
                Chapter(c.getInt("n"), c.getString("title"), List(qs.length()) { j ->
                    val q = qs.getJSONObject(j)
                    BookQuote(q.getString("id"), q.getString("text"), q.optString("source"))
                })
            }
        }.getOrNull()
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_quote)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            onBackInvokedDispatcher.registerOnBackInvokedCallback(
                OnBackInvokedDispatcher.PRIORITY_DEFAULT, ::goBack
            )
        }
        offset = savedInstanceState?.getLong("offset") ?: 0L
        showingBook = hasBook && savedInstanceState?.getBoolean("book") == true
        chapterOpen = savedInstanceState?.getInt("chapter") ?: 0

        findViewById<Button>(R.id.tab_today).setOnClickListener {
            showBook(false)
            renderToday(openDaily = true)
        }
        findViewById<Button>(R.id.tab_book).setOnClickListener { showBook(true) }
        setLanguage(savedInstanceState?.getString("language"))
        lesson = findViewById(R.id.today_view)
        setupLesson()
        findViewById<EditText>(R.id.search).apply {
            addTextChangedListener(object : TextWatcher {
                override fun beforeTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
                override fun onTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
                override fun afterTextChanged(s: Editable?) { query = s?.toString()?.trim() ?: ""; renderBook() }
            })
        }
        renderToday()
        showBook(showingBook)
    }

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        outState.putString("language", language)
        outState.putLong("offset", offset)
        outState.putBoolean("book", showingBook)
        outState.putInt("chapter", chapterOpen)
    }

    override fun onStop() {
        super.onStop()
        if (ready) lesson.evaluateJavascript("Lesson.stop()", null)
        stop()
    }

    @Deprecated("Android 13 and later use the back dispatcher")
    override fun onBackPressed() = goBack()

    private fun goBack() {
        when {
            showingBook && (chapterOpen != 0 || query.isNotEmpty()) -> {
                chapterOpen = 0
                findViewById<EditText>(R.id.search).setText("")
                renderBook()
            }
            showingBook -> showBook(false)
            !ready -> finish()
            else -> lesson.evaluateJavascript("Lesson.back()") {
                if (it != "true") finish()
            }
        }
    }

    // ---- views ---------------------------------------------------------------
    // Keep the native reader controls in the language selected in the lesson.
    private fun setLanguage(code: String?) {
        language = code?.takeIf { it in Quotes.languages(this) }
        val selected = language ?: Quotes.language(this)
        val config = Configuration(resources.configuration).apply { setLocale(Locale.forLanguageTag(selected)) }
        labels = createConfigurationContext(config).resources
        findViewById<Button>(R.id.tab_today).text = labels.getString(R.string.lesson)
        findViewById<Button>(R.id.tab_book).text = labels.getString(R.string.book)
        findViewById<EditText>(R.id.search).hint = labels.getString(R.string.search)
    }

    private fun showBook(on: Boolean) {
        if (on && !hasBook) return
        stop()
        if (ready) lesson.evaluateJavascript("Lesson.stop()", null)
        showingBook = on
        findViewById<View>(R.id.book_header).visibility = if (hasBook && (on || fallback != null)) View.VISIBLE else View.GONE
        findViewById<View>(R.id.today_view).visibility = if (on) View.GONE else View.VISIBLE
        findViewById<View>(R.id.book_view).visibility = if (on) View.VISIBLE else View.GONE
        findViewById<Button>(R.id.tab_today).isSelected = !on
        findViewById<Button>(R.id.tab_book).isSelected = on
        if (on) renderBook()
    }

    private fun shownDate(): LocalDate = LocalDate.now().plusDays(offset)

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        offset = 0
        showBook(false)
        renderToday(openDaily = true)
    }

    private fun setupLesson() {
        lesson.settings.apply {
            javaScriptEnabled = true
            domStorageEnabled = true // Outfit, book position and practice progress stay on this device.
            allowFileAccess = false
            allowContentAccess = false
            blockNetworkLoads = true
            mediaPlaybackRequiresUserGesture = false
        }
        lesson.webViewClient = object : WebViewClient() {
            override fun onRenderProcessGone(view: WebView, detail: RenderProcessGoneDetail): Boolean {
                // A failed renderer cannot be reused. The native reader can
                // still play the local recordings and open the book.
                ready = false
                val parent = view.parent as ViewGroup
                val position = parent.indexOfChild(view)
                val params = view.layoutParams
                parent.removeView(view)
                view.destroy()
                if (isFinishing || isDestroyed) return true
                val reader = ScrollView(this@QuoteActivity).apply {
                    id = R.id.today_view
                    visibility = if (showingBook) View.GONE else View.VISIBLE
                }
                parent.addView(reader, position, params)
                fallback = reader
                renderToday()
                if (hasBook) findViewById<View>(R.id.book_header).visibility = View.VISIBLE
                return true
            }

            override fun shouldInterceptRequest(view: WebView, request: WebResourceRequest): WebResourceResponse {
                val url = request.url
                val path = url.path.orEmpty().removePrefix("/")
                val mime = when (path.substringAfterLast('.')) {
                    "js" -> "application/javascript"
                    "json" -> "application/json"
                    "css" -> "text/css"
                    "svg" -> "image/svg+xml"
                    "png" -> "image/png"
                    "webp" -> "image/webp"
                    "m4a" -> "audio/mp4"
                    "html" -> "text/html"
                    else -> "text/plain"
                }
                val allowed = url.scheme == "https" && url.host == "lesson.invalid" &&
                    !path.contains("..") && (path.startsWith("lesson/") || path == "ui.js" ||
                        path.matches(Regex("audio/[a-z0-9]{2,8}[.]m4a")))
                val stream = if (allowed) runCatching { assets.open(path) }.getOrNull() else null
                return if (stream == null) WebResourceResponse("text/plain","utf-8",404,"Missing",emptyMap(),null)
                else WebResourceResponse(mime, if (mime.startsWith("audio")) null else "utf-8", stream)
            }

            override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
                val url = request.url
                if (url.scheme != "https" || url.host != "lesson.invalid" || !request.isForMainFrame) return true
                when (url.path) {
                    "/action/book" -> showBook(true)
                    "/action/copy" -> copy()
                    "/action/previous" -> { offset--; renderToday() }
                    "/action/next" -> { if (offset < 0) offset++; renderToday() }
                    else -> if (hasCourse && url.path?.matches(Regex("/action/passage/c[0-9]{2}q[0-9]{2}")) == true) {
                        copyPassage(url.lastPathSegment.orEmpty())
                    } else if (url.path?.startsWith("/action/lang/") == true &&
                        url.lastPathSegment in Quotes.languages(this@QuoteActivity)) {
                        setLanguage(url.lastPathSegment)
                        renderToday()
                    }
                }
                return true
            }

            override fun onPageFinished(view: WebView, url: String) {
                if (fallback != null) return
                ready = true
                renderToday()
            }
        }
        lesson.loadUrl("https://lesson.invalid/lesson/lesson.html")
    }

    private fun renderToday(openDaily: Boolean = false) {
        val date = shownDate()
        val q = Quotes.forDate(this, date)
        fallback?.let { reader ->
            reader.removeAllViews()
            reader.addView(listeningCard(q, language ?: Quotes.language(this)))
            reader.scrollTo(0, 0)
            return
        }
        if (!ready) return
        val state = JSONObject().put("hasBook", hasBook).put("date", date.toString()).put("offset", offset)
            .put("hasCourse", hasCourse).put("openDaily", openDaily)
            .put("lang", language ?: Quotes.language(this)).put("languages", JSONArray(Quotes.languages(this)))
            .put("quote", JSONObject().put("id", q.id).put("tr", JSONObject(q.tr))
                .put("source", JSONObject().put("zh", q.sourceZh).put("en", q.sourceEn).put("year", q.year)))
        lesson.evaluateJavascript("showLesson($state)", null)
    }

    // Used only after a WebView failure. Keep the same quotation and audio
    // IDs as the interactive lesson. Each character uses its citation tone.
    private fun listeningCard(q: Quote, lang: String) = LinearLayout(this).apply {
        orientation = LinearLayout.VERTICAL
        setPadding(dp(18), dp(20), dp(18), dp(20))
        addView(small(labels.getString(R.string.lesson) + "   ·   " + shownDate()))
        addView(heading(q.zh).apply { textSize = 23f })
        addView(small(q.pinyin).apply { textSize = 15f })
        if (lang != "zh") addView(TextView(context).apply {
            text = q.text(lang)
            setTextColor(getColor(R.color.dz_text))
            textSize = 17f
            setPadding(0, dp(12), 0, 0)
        })
        addView(small(q.source(lang)).apply { setPadding(0, dp(6), 0, dp(14)) })

        fun option(label: String) = CheckBox(context).apply {
            text = label
            setTextColor(getColor(R.color.dz_text))
            setOnCheckedChangeListener { _, _ -> stop() }
        }
        val slow = option(labels.getString(R.string.slow) + " 0.7×")
        val chorus = option(labels.getString(R.string.chorus))
        val line = navButton(labels.getString(R.string.line)) { button ->
            toggle(if (chorus.isChecked) "g" + q.id else q.id, button, slow.isChecked)
        }.apply {
            setBackgroundColor(getColor(R.color.dz_accent))
            setTextColor(android.graphics.Color.WHITE)
        }
        addView(line, ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT)
        addView(LinearLayout(context).apply {
            addView(slow, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
            addView(chorus, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        })
        addView(small(labels.getString(R.string.listen_after_error)).apply {
            setPadding(0, dp(12), 0, dp(8))
            textSize = 14f
        })
        val tiles = assets.open("lesson/lessons.json").bufferedReader().use {
            JSONObject(it.readText()).getJSONArray(q.id)
        }
        addView(GridLayout(context).apply {
            columnCount = ((resources.configuration.screenWidthDp - 36) / 54).coerceIn(1, 8)
            for (i in 0 until tiles.length()) {
                val tile = tiles.getJSONObject(i)
                val label = tile.getString("solo") + "\n" + tile.getString("ch")
                val key = tile.getString("audio")
                val listen = navButton(label) { toggle(key, it) }.apply {
                    textSize = 15f
                    setPadding(0, dp(6), 0, dp(6))
                }
                addView(listen, GridLayout.LayoutParams().apply {
                    width = 0
                    columnSpec = GridLayout.spec(GridLayout.UNDEFINED, 1f)
                })
            }
        })
        addView(navButton("↻  " + labels.getString(R.string.retry_lesson)) { recreate() })
    }

    private fun renderBook() {
        if (speech != null) stop()
        val pages = findViewById<LinearLayout>(R.id.book_pages)
        pages.removeAllViews()
        val chapters = book
        if (chapters == null) {
            pages.addView(small("—"))
            return
        }
        val needle = query.lowercase()
        when {
            needle.length >= 2 -> {
                val hits = chapters.flatMap { c -> c.quotes.filter { it.text.lowercase().contains(needle) || it.source.lowercase().contains(needle) }.map { c to it } }
                if (hits.isEmpty()) pages.addView(small(labels.getString(R.string.no_matches)))
                hits.take(200).forEach { (c, q) -> pages.addView(quoteView(q, "${c.n}. ${c.title}", needle)) }
            }
            chapterOpen == 0 -> {
                pages.addView(heading(labels.getString(R.string.contents)))
                chapters.forEach { c ->
                    pages.addView(TextView(this).apply {
                        text = "★  ${c.n}.  ${c.title}"
                        setTextColor(getColor(R.color.dz_text))
                        textSize = 16f
                        setPadding(0, dp(9), 0, dp(9))
                        setOnClickListener { chapterOpen = c.n; renderBook(); scrollTop() }
                    })
                }
            }
            else -> {
                val c = chapters.first { it.n == chapterOpen }
                pages.addView(Button(this, null, android.R.attr.borderlessButtonStyle).apply {
                    text = "‹ " + labels.getString(R.string.contents)
                    isAllCaps = false
                    setTextColor(getColor(R.color.dz_muted))
                    setOnClickListener { chapterOpen = 0; renderBook(); scrollTop() }
                })
                pages.addView(heading("${c.n}. ${c.title}"))
                c.quotes.forEach { pages.addView(quoteView(it, null, null)) }
                pages.addView(LinearLayout(this).apply {
                    orientation = LinearLayout.HORIZONTAL
                    if (c.n > 1) addView(navButton("‹ ${c.n - 1}") { chapterOpen = c.n - 1; renderBook(); scrollTop() })
                    addView(View(this@QuoteActivity), LinearLayout.LayoutParams(0, 1, 1f))
                    if (c.n < chapters.size) addView(navButton("${c.n + 1} ›") { chapterOpen = c.n + 1; renderBook(); scrollTop() })
                })
            }
        }
    }

    private fun quoteView(q: BookQuote, where: String?, needle: String?): View = LinearLayout(this).apply {
        orientation = LinearLayout.VERTICAL
        setPadding(dp(12), dp(4), 0, dp(4))
        background = getDrawable(R.drawable.quote_rule)
        layoutParams = LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT).apply { bottomMargin = dp(16) }
        addView(TextView(context).apply {
            text = highlight(q.text, needle)
            setTextColor(getColor(R.color.dz_text))
            textSize = 16f
            setTextIsSelectable(true)
        })
        if (q.source.isNotEmpty()) addView(small(q.source).apply { setPadding(0, dp(4), 0, 0) })
        addView(LinearLayout(context).apply {
            orientation = LinearLayout.HORIZONTAL
            addView(small(where ?: ""), LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f))
            addView(Button(context, null, android.R.attr.borderlessButtonStyle).apply {
                text = labels.getString(R.string.play)
                isAllCaps = false
                textSize = 12f
                setTextColor(getColor(R.color.dz_accent))
                setOnClickListener { readEnglish(q, this) }
            })
        })
    }

    private fun highlight(text: String, needle: String?): CharSequence {
        if (needle.isNullOrEmpty()) return text
        val span = SpannableString(text)
        val lower = text.lowercase()
        var at = lower.indexOf(needle)
        val color = (getColor(R.color.dz_accent) and 0x00FFFFFF) or 0x73000000
        while (at >= 0) {
            span.setSpan(BackgroundColorSpan(color), at, at + needle.length, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
            at = lower.indexOf(needle, at + needle.length)
        }
        return span
    }

    private fun heading(text: String) = TextView(this).apply {
        this.text = text
        setTextColor(getColor(R.color.dz_accent))
        typeface = Typeface.DEFAULT_BOLD
        textSize = 18f
        setPadding(0, dp(4), 0, dp(12))
    }

    private fun small(text: String) = TextView(this).apply {
        this.text = text
        setTextColor(getColor(R.color.dz_muted))
        textSize = 12f
    }

    private fun navButton(label: String, onClick: (Button) -> Unit) = Button(this, null, android.R.attr.borderlessButtonStyle).apply {
        text = label
        isAllCaps = false
        setTextColor(getColor(R.color.dz_text))
        setOnClickListener { onClick(this) }
    }

    private fun scrollTop() = findViewById<ScrollView>(R.id.book_scroll).scrollTo(0, 0)

    private fun dp(v: Int) = TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v.toFloat(), resources.displayMetrics).toInt()

    // ---- reading aloud ---------------------------------------------------------
    // The old recording IDs refer to a different edition. Only read the actual
    // passage, on a tap, with a voice already installed on this device.
    private fun readEnglish(q: BookQuote, button: Button) {
        if (playingId == q.id) { stop(); return }
        stop()
        playingId = q.id
        playingButton = button
        playingLabel = button.text
        button.text = labels.getString(R.string.stop)
        val main = Handler(Looper.getMainLooper())
        lateinit var engine: TextToSpeech
        fun unavailable() {
            stop()
            Toast.makeText(this, labels.getString(R.string.english_voice), Toast.LENGTH_SHORT).show()
        }
        val listener = object : UtteranceProgressListener() {
            override fun onStart(id: String) = Unit
            override fun onDone(id: String) { main.post { if (speech === engine) stop() } }
            override fun onError(id: String) { main.post { if (speech === engine) unavailable() } }
        }
        runCatching {
            engine = TextToSpeech(applicationContext) { status ->
                // A navigation or a second tap can cancel an unfinished startup.
                main.post {
                    if (speech !== engine) return@post
                    runCatching {
                        check(status == TextToSpeech.SUCCESS)
                        val local = engine.voices.orEmpty().filter {
                            it.locale.language == "en" && !it.isNetworkConnectionRequired &&
                                TextToSpeech.Engine.KEY_FEATURE_NOT_INSTALLED !in it.features.orEmpty()
                        }.maxByOrNull { it.quality } ?: error("No offline English voice")
                        check(engine.setVoice(local) == TextToSpeech.SUCCESS)
                        engine.setOnUtteranceProgressListener(listener)
                        check(engine.speak(q.text, TextToSpeech.QUEUE_FLUSH, null, q.id) == TextToSpeech.SUCCESS)
                    }.onFailure { unavailable() }
                }
            }
            speech = engine
        }.onFailure { unavailable() }
    }

    private fun toggle(id: String, button: Button, slow: Boolean = false) {
        if (playingId == id) { stop(); return }
        stop()
        playingId = id
        playingButton = button
        playingLabel = button.text
        button.text = labels.getString(R.string.stop)
        fun unavailable() {
            stop()
            Toast.makeText(this, labels.getString(R.string.unavailable), Toast.LENGTH_SHORT).show()
        }
        runCatching {
            val audio = MediaPlayer()
            player = audio
            assets.openFd("audio/$id.m4a").use {
                audio.setDataSource(it.fileDescriptor, it.startOffset, it.length)
            }
            audio.setOnCompletionListener { if (it === player) stop() }
            audio.setOnErrorListener { failed, _, _ ->
                if (failed === player) unavailable()
                true
            }
            audio.setOnPreparedListener { prepared ->
                if (prepared === player) runCatching {
                    if (slow) prepared.playbackParams = PlaybackParams().setPitch(1f).setSpeed(.7f)
                    prepared.start()
                }.onFailure { unavailable() }
            }
            audio.prepareAsync()
        }.onFailure { unavailable() }
    }

    private fun stop() {
        val engine = speech
        speech = null
        engine?.stop()
        engine?.shutdown()
        player?.run { runCatching { stop() }; release() }
        player = null
        playingButton?.text = playingLabel
        playingLabel = null
        playingId = null
        playingButton = null
    }

    // The WebView can request a known passage by ID. It cannot supply clipboard text.
    private fun copyPassage(id: String) {
        val chapter = id.substring(1, 3).toInt() - 1
        val number = id.substring(4).toInt() - 1
        val chapters = assets.open("lesson/course.json").bufferedReader().use {
            JSONObject(it.readText()).getJSONArray("chapters")
        }
        val passage = chapters.optJSONObject(chapter)?.optJSONArray("quotes")?.optJSONObject(number) ?: return
        if (passage.optString("id") != id) return
        val zh = passage.getJSONObject("zh")
        val en = passage.getJSONObject("en")
        val text = listOf(zh.getString("text"), en.getString("text"),
            "— " + zh.getString("source"), "— " + en.getString("source")).joinToString("\n")
        getSystemService(ClipboardManager::class.java)?.setPrimaryClip(ClipData.newPlainText("Dazibao", text))
    }

    private fun copy() {
        val lang = language ?: Quotes.language(this)
        val quote = Quotes.forDate(this, shownDate())
        val secondLine = if (lang == "zh") quote.pinyin else quote.text(lang)
        val text = "${quote.zh}\n$secondLine\n— ${quote.source(lang)}"
        getSystemService(ClipboardManager::class.java)?.setPrimaryClip(ClipData.newPlainText("Dazibao", text))
    }
}
