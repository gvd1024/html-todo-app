package io.github.gvd1024.htaalarms

import android.app.Activity
import android.app.KeyguardManager
import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.view.KeyEvent
import android.view.WindowManager

/**
 * The ringing screen, over the lock screen (showWhenLocked + turnScreenOn in the manifest). Lists every reminder that
 * waits for an answer, each with its buttons, and stays until all are answered (R3-6). The volume buttons mute.
 */
class RingActivity : Activity() {
    private lateinit var box: android.widget.LinearLayout

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setShowWhenLocked(true); setTurnScreenOn(true)
        box = Ui.column(this)
        setContentView(Ui.screen(this, box))
        onAction(intent)
    }

    override fun onNewIntent(intent: Intent) { super.onNewIntent(intent); onAction(intent) }
    /** Done on a notification comes here, so that a task HTA has to finish can be opened. */
    private fun onAction(i: Intent?) { val key = i?.getStringExtra("done") ?: return; i.removeExtra("done"); done(this, key) { draw() } }

    override fun onResume() { super.onResume(); refresh = { runOnUiThread { draw() } }; worker.execute { RingService.waitingChanged(applicationContext) } }
    override fun onPause() { super.onPause(); refresh = null }

    override fun onKeyDown(keyCode: Int, event: KeyEvent): Boolean {
        if (keyCode != KeyEvent.KEYCODE_VOLUME_UP && keyCode != KeyEvent.KEYCODE_VOLUME_DOWN && keyCode != KeyEvent.KEYCODE_VOLUME_MUTE) return super.onKeyDown(keyCode, event)
        val loud = RingService.list.filter { !it.waiting.muted && !it.waiting.silent }.map { it.key }
        if (loud.isEmpty()) return super.onKeyDown(keyCode, event)
        if (event.repeatCount == 0) worker.execute { RingService.mute(applicationContext, loud) }
        return true
    }

    private fun draw() {
        val q = RingService.list
        if (q.isEmpty()) { finish(); return }
        val now = System.currentTimeMillis()
        // the screen stays on while the voice speaks; after that it may turn off (the popup is still here on waking)
        if (q.any { it.waiting.speaks(now) }) window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON) else window.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        box.removeAllViews()
        box.addView(Ui.text(this, "⏰ HTA reminder" + if (q.size > 1) "s (${q.size})" else "", 16f, Ui.MUTED))
        for (r in q) {
            val late = r.waiting.late
            box.addView(Ui.text(this, r.text, 28f, bold = true).apply { setPadding(0, Ui.dp(this@RingActivity, 16), 0, 0) })
            if (r.title != r.text) box.addView(Ui.text(this, r.title, 16f, Ui.MUTED))
            box.addView(Ui.text(this, listOfNotNull(if (r.entry == "now") null else Ui.nice(r.entry), if (late) "late" else null, if (r.waiting.silent) "silent" else null).joinToString(" · "), 16f, if (late) Ui.WARN else Ui.MUTED))
            // two buttons a row, so no label breaks mid-word ("Tomorr / ow" with three a row on the S23)
            val buttons = listOfNotNull(
                Ui.button(this, "✓ Done") { done(this, r.key) { draw() } },
                Ui.button(this, "Dismiss") { Ui.run(this, r.key, "dismiss", null) { draw() } },
                Ui.button(this, "Snooze 10 min") { Ui.run(this, r.key, "10m", null) { draw() } },
                Ui.button(this, "Snooze 1 hour") { Ui.run(this, r.key, "1h", null) { draw() } },
                Ui.button(this, "Tomorrow") { Ui.run(this, r.key, "tomorrow", null) { draw() } },
                Ui.button(this, "Snooze until…") { Ui.pickTime(this) { t -> Ui.run(this, r.key, "at", t) { draw() } } },
                Ui.button(this, "Reschedule…") { Ui.pickDateTime(this, r.entry) { t -> Ui.run(this, r.key, "at", t) { draw() } } },
                if (r.waiting.silent) null else Ui.button(this, if (r.waiting.muted) "🔇 Muted" else "🔇 Mute") { worker.execute { RingService.mute(applicationContext, listOf(r.key)) } }.apply { isEnabled = !r.waiting.muted },
            )
            for (pair in buttons.chunked(2)) box.addView(Ui.row(this).apply { pair.forEach { addView(Ui.weight(it)) } })
        }
    }

    companion object {
        @Volatile var refresh: (() -> Unit)? = null

        /** Done: HTA Alarms does a plain task itself; for anything else it opens the task in HTA (R3-6). */
        fun done(a: Activity, key: String, after: () -> Unit) {
            worker.execute {
                val ctx = a.applicationContext
                val (msg, taskId) = Actions.done(ctx, key)
                Ui.toast(a, msg)
                a.runOnUiThread { if (taskId != null) openInHta(a, taskId); after() }
            }
        }

        /** The link only opens the task; nothing is completed by it. The installed HTA first, else the browser. */
        private fun openInHta(a: Activity, taskId: String) {
            if (!Regex("[A-Za-z0-9_-]{1,80}").matches(taskId)) return Ui.toast(a, "Open the task in HTA to finish it.")
            val go = {
                val uri = Uri.parse(Settings(a).htaUrl + "#task=" + taskId)
                val i = Intent(Intent.ACTION_VIEW, uri).addCategory(Intent.CATEGORY_BROWSABLE).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                try {
                    if (Build.VERSION.SDK_INT < 30) a.startActivity(i)
                    else try { a.startActivity(Intent(i).addFlags(Intent.FLAG_ACTIVITY_REQUIRE_NON_BROWSER)) } catch (e: ActivityNotFoundException) { a.startActivity(i) }
                } catch (e: Exception) { Ui.toast(a, "Couldn't open HTA. Open the task there to finish it.") }
            }
            val km = a.getSystemService(Context.KEYGUARD_SERVICE) as KeyguardManager
            if (!km.isKeyguardLocked) go()
            else km.requestDismissKeyguard(a, object : KeyguardManager.KeyguardDismissCallback() { override fun onDismissSucceeded() { go() } })
        }
    }
}
