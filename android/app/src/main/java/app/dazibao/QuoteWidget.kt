package app.dazibao

import android.app.AlarmManager
import android.app.PendingIntent
import android.appwidget.AppWidgetManager
import android.appwidget.AppWidgetProvider
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.res.Configuration
import android.widget.RemoteViews
import java.time.LocalDate
import java.time.ZoneId
import java.util.Locale

/**
 * The widget label switches between English and Chinese with pinyin.
 * Tap the quotation to open the full lesson. The day changes at local midnight.
 */
class QuoteWidget : AppWidgetProvider() {

    override fun onUpdate(context: Context, manager: AppWidgetManager, ids: IntArray) {
        ids.forEach { render(context, manager, it) }
        scheduleMidnight(context)
    }

    override fun onReceive(context: Context, intent: Intent) {
        super.onReceive(context, intent)
        when (intent.action) {
            ACTION_FLIP -> {
                val id = intent.getIntExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, AppWidgetManager.INVALID_APPWIDGET_ID)
                if (id != AppWidgetManager.INVALID_APPWIDGET_ID) {
                    val prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
                    val chinese = prefs.getBoolean("chinese_$id", Quotes.language(context) == "zh")
                    prefs.edit().putBoolean("chinese_$id", !chinese).apply()
                    render(context, AppWidgetManager.getInstance(context), id)
                }
            }
            ACTION_MIDNIGHT, Intent.ACTION_TIME_CHANGED, Intent.ACTION_TIMEZONE_CHANGED, Intent.ACTION_LOCALE_CHANGED -> {
                refreshAll(context)
                scheduleMidnight(context)
            }
        }
    }

    override fun onDeleted(context: Context, ids: IntArray) {
        val edit = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit()
        ids.forEach { edit.remove("chinese_$it") }
        edit.apply()
    }

    companion object {
        private const val PREFS = "widget"
        private const val ACTION_FLIP = "app.dazibao.FLIP"
        private const val ACTION_MIDNIGHT = "app.dazibao.MIDNIGHT"

        fun refreshAll(context: Context) {
            val manager = AppWidgetManager.getInstance(context)
            manager.getAppWidgetIds(ComponentName(context, QuoteWidget::class.java)).forEach { render(context, manager, it) }
        }

        private fun render(context: Context, manager: AppWidgetManager, id: Int) {
            val quote = Quotes.forDate(context)
            val chinese = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
                .getBoolean("chinese_$id", Quotes.language(context) == "zh")
            val config = Configuration(context.resources.configuration).apply {
                setLocale(if (chinese) Locale.SIMPLIFIED_CHINESE else Locale.ENGLISH)
            }
            val labels = context.createConfigurationContext(config)
            val views = RemoteViews(context.packageName, R.layout.widget)
            views.setTextViewText(R.id.widget_label, labels.getString(R.string.widget_label))
            views.setContentDescription(R.id.widget_open, labels.getString(R.string.tap_hint))
            views.setTextViewText(R.id.widget_quote, if (chinese) quote.zh else quote.text("en"))
            views.setTextViewText(R.id.widget_sub, if (chinese) quote.pinyin else "— " + quote.source("en"))

            val flip = Intent(context, QuoteWidget::class.java).setAction(ACTION_FLIP).putExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, id)
            views.setOnClickPendingIntent(R.id.widget_label,
                PendingIntent.getBroadcast(context, id, flip, PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE))
            val open = Intent(context, QuoteActivity::class.java).setAction("app.dazibao.LESSON").addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP)
            views.setOnClickPendingIntent(R.id.widget_root,
                PendingIntent.getActivity(context, 0, open, PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE))
            manager.updateAppWidget(id, views)
        }

        /** An inexact alarm just after local midnight: no exact-alarm permission needed. */
        private fun scheduleMidnight(context: Context) {
            val zone = ZoneId.systemDefault()
            val next = LocalDate.now(zone).plusDays(1).atStartOfDay(zone).toInstant().toEpochMilli() + 5_000
            val intent = Intent(context, QuoteWidget::class.java).setAction(ACTION_MIDNIGHT)
            val pending = PendingIntent.getBroadcast(context, -1, intent, PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
            context.getSystemService(AlarmManager::class.java)?.set(AlarmManager.RTC, next, pending)
        }
    }
}
