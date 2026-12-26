package io.github.gvd1024.htaalarms

import android.app.Notification
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.media.AudioAttributes
import android.media.AudioFocusRequest
import android.media.AudioManager
import android.os.Bundle
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.os.PowerManager
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import io.github.gvd1024.htaalarms.core.Planner
import io.github.gvd1024.htaalarms.core.Waiting
import io.github.gvd1024.htaalarms.core.WriteBack
import java.util.concurrent.TimeUnit

/**
 * The voice (R2-22, R3-6). A reminder that rings becomes a popup that waits (State.waiting) until it's answered. This
 * foreground service runs only while there is something to say: it speaks the reminder text (or the title) with Android's
 * text-to-speech on the ALARM stream (it plays in silent mode, at the alarm volume), pauses about 4 s, and repeats, for 3
 * minutes. Then it stops; a permanent notification keeps the popup within reach, and an alarm starts the next round
 * ([Waiting]: every 10 minutes during the first hour). A silent or muted reminder shows the same popup without the voice.
 *
 * Foreground-service type: mediaPlayback — the service's whole job is audible playback that the user expects. An exact
 * alarm (setAlarmClock) lets it start from the background.
 */
class RingService : Service() {
    private val handler = Handler(Looper.getMainLooper())
    private var tts: TextToSpeech? = null
    private var ttsReady = false
    private var ttsFailed = false
    private var talking = false
    private var lastStart = 0
    private var speakers = setOf<String>()
    private var wake: PowerManager.WakeLock? = null
    private var focus: AudioFocusRequest? = null
    private val attrs = AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ALARM).setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build()

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        val key = intent?.getStringExtra("key")
        if (key != null) addWaiting(this, key, intent.getBooleanExtra("late", false))
        list = shown(this); active = this; lastStart = startId
        // started with startForegroundService: go foreground at once. The notification carries the full-screen intent, so the
        // popup must be known before it is posted.
        startForeground(Notify.RING_ID, notification(alert = true), ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PLAYBACK)
        if (wake == null) wake = getSystemService(PowerManager::class.java).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "HTAAlarms:ring").apply { setReferenceCounted(false) }
        wake?.acquire(Waiting.ROUND_MS + 60_000)
        if (list.isNotEmpty()) showScreen()
        worker.execute {
            if (key == null) recheck(applicationContext)
            Scheduler.replan(applicationContext)                                  // also arms the next round; then waitingChanged → update()
        }
        return START_NOT_STICKY
    }

    /** The voice says what has to be said now, or the service ends. Called after every change and after each spoken round. */
    private fun update() {
        val now = System.currentTimeMillis()
        val q = list
        val speak = q.filter { it.waiting.speaks(now) }
        val quiet = q.any { it.waiting.silent && !it.waiting.muted && now - it.waiting.since < QUIET_MS }     // a silent one: long enough for its popup to open over the lock screen
        handler.removeCallbacks(tick)
        val who = speak.map { it.key }.toSet()
        if (talking && who != speakers) { tts?.stop(); talking = false }                   // one was answered or muted, or one came along: start the round again
        speakers = who
        if (speak.isEmpty() || ttsFailed) { tts?.stop(); talking = false }
        if (speak.isEmpty() && !quiet) { end(); return }
        getSystemService(android.app.NotificationManager::class.java).notify(Notify.RING_ID, notification(alert = false))
        if (speak.isNotEmpty() && !talking) say(speak)
        handler.postDelayed(tick, 5_000)
    }
    private val tick = Runnable { update() }

    private fun say(q: List<Popup>) {
        if (ttsFailed) return
        val t = tts
        if (t == null) {
            val am = getSystemService(AudioManager::class.java)
            focus = AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN_TRANSIENT).setAudioAttributes(attrs).build().also { am.requestAudioFocus(it) }
            tts = TextToSpeech(this) { status ->
                handler.post {
                    ttsReady = status == TextToSpeech.SUCCESS; ttsFailed = !ttsReady     // no voice engine: the popup and the notification still show
                    tts?.setAudioAttributes(attrs)
                    tts?.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
                        override fun onStart(id: String?) {}
                        override fun onDone(id: String?) { if (id == LAST) handler.postDelayed({ talking = false; if (active === this@RingService) update() }, PAUSE_MS) }
                        @Deprecated("old API") override fun onError(id: String?) { if (id == LAST) handler.postDelayed({ talking = false; if (active === this@RingService) update() }, PAUSE_MS) }
                    })
                    update()
                }
            }
            return
        }
        if (!ttsReady) return
        talking = true
        q.forEachIndexed { i, r ->
            val p = Bundle().apply { putInt(TextToSpeech.Engine.KEY_PARAM_STREAM, AudioManager.STREAM_ALARM) }
            t.speak(r.text, if (i == 0) TextToSpeech.QUEUE_FLUSH else TextToSpeech.QUEUE_ADD, p, if (i == q.size - 1) LAST else "r$i")
        }
    }

    private fun notification(alert: Boolean): Notification {
        val q = list; val first = q.firstOrNull()
        val screen = screenIntent(this)
        val b = Notification.Builder(this, Notify.CH_RING).setSmallIcon(R.drawable.ic_bell)
            .setContentTitle(first?.text ?: "Reminder").setContentText(if (q.size > 1) "+${q.size - 1} more" else first?.title ?: "")
            .setCategory(Notification.CATEGORY_ALARM).setOngoing(true).setOnlyAlertOnce(!alert).setFullScreenIntent(screen, true).setContentIntent(screen)
        if (first != null) {
            b.addAction(Notify.action(this, first.key, "done", "Done", 13))
            b.addAction(Notify.action(this, first.key, "mute", "Mute", 11))
            b.addAction(Notify.action(this, first.key, "10m", "Snooze 10 min", 12))
        }
        return b.build()
    }

    private fun showScreen() {
        // the full-screen intent opens it over the lock screen; when the phone is in use Android shows a heads-up
        // notification instead, so also try to open it directly (allowed while an alarm is ringing)
        try { startActivity(Intent(this, RingActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)) } catch (e: Exception) { }
    }

    private fun end() {
        if (active !== this) return
        active = null; stopVoice()
        stopForeground(STOP_FOREGROUND_REMOVE)
        Notify.syncWaiting(this, list)
        stopSelf(lastStart)                                   // not when another reminder has just started it again
    }

    private fun stopVoice() {
        handler.removeCallbacksAndMessages(null)
        tts?.stop(); tts?.shutdown(); tts = null; ttsReady = false; talking = false
        focus?.let { getSystemService(AudioManager::class.java).abandonAudioFocusRequest(it) }; focus = null
        wake?.let { if (it.isHeld) it.release() }; wake = null
    }

    /** Stopped by Android (memory, limits): what's waiting is in the state file and in its notification, never lost. */
    override fun onDestroy() { if (active === this) { active = null; stopVoice(); Notify.syncWaiting(this, list) }; super.onDestroy() }

    /** One reminder on the ringing screen. */
    data class Popup(val key: String, val text: String, val title: String, val entry: String, val waiting: Waiting)

    companion object {
        const val PAUSE_MS = 4_000L
        private const val QUIET_MS = 45_000L
        private const val LAST = "last"
        @Volatile private var active: RingService? = null
        /** What waits for an answer now (read by the ringing screen); a copy of State.waiting with the texts. */
        @Volatile var list: List<Popup> = emptyList(); private set

        fun start(ctx: Context, key: String?, late: Boolean) {
            ctx.startForegroundService(Intent(ctx, RingService::class.java).apply { key?.let { putExtra("key", it) } }.putExtra("late", late))
        }

        fun screenIntent(ctx: Context): PendingIntent = PendingIntent.getActivity(ctx, 0, Intent(ctx, RingActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)

        /** A reminder rings: from now on its popup waits. Never rings twice for the same entry. */
        fun addWaiting(ctx: Context, key: String, late: Boolean) = State.edit(ctx) { st ->
            val now = System.currentTimeMillis(); val test = key.startsWith("test|")
            val r = Planner.find(st.index.values, key)
            if (test && st.tests.remove(key) == null || !test && r == null) return@edit                 // answered, changed or deleted meanwhile
            if (key !in st.waiting) st.waiting[key] = Waiting(now, late, r?.silent ?: false)
            if (!test) st.rung[key] = now
            if ((st.snoozed[key] ?: Long.MAX_VALUE) <= now + 60_000L) st.snoozed.remove(key)            // a phone-only snooze is used up
        }

        /** Before the voice starts again: was it answered elsewhere? At most ~8 s; with no connection it speaks anyway. */
        private fun recheck(ctx: Context) {
            val st = State.load(ctx); val now = System.currentTimeMillis()
            val due = st.waiting.filter { it.value.speaks(now) && !it.key.startsWith("test|") }.keys.mapNotNull { Planner.find(st.index.values, it) }
            if (due.isEmpty()) return
            val f = worker.submit(java.util.concurrent.Callable {
                val g = Graph { Auth.token(ctx) }
                due.filterNot { WriteBack.stillThere(g, it.itemId, it.path, it.entry) }.map { it.key }
            })
            val gone = try { f.get(8, TimeUnit.SECONDS) } catch (e: Exception) { emptyList() }
            if (gone.isEmpty()) return
            State.edit(ctx) { it.waiting.keys.removeAll(gone.toSet()) }
            worker.execute { Checker.check(ctx, "answered elsewhere") }
        }

        fun shown(ctx: Context): List<Popup> {
            val st = State.load(ctx)
            return st.waiting.entries.sortedBy { it.value.since }.mapNotNull { (k, w) ->
                if (k.startsWith("test|")) Popup(k, "This is a test reminder from HTA Alarms.", "Test reminder", "now", w)
                else Planner.find(st.index.values, k)?.let { Popup(k, it.speak, it.title, it.entry, w) } }
        }

        /** State.waiting changed (rung, answered, muted, gone elsewhere): the voice, the screen and the notifications follow. */
        fun waitingChanged(ctx: Context) {
            list = shown(ctx)
            val s = active
            if (s != null) s.handler.post { if (active === s) s.update() }
            else Notify.syncWaiting(ctx, list)
            RingActivity.refresh?.invoke()
        }

        /** Mute: the voice stops for good for these reminders; the popup stays. */
        fun mute(ctx: Context, keys: Collection<String>) {
            active?.let { s -> s.handler.post { s.tts?.stop(); s.talking = false } }
            State.edit(ctx) { st -> for (k in keys) st.waiting[k]?.let { st.waiting[k] = it.copy(muted = true) } }
            Scheduler.replan(ctx)
        }
    }
}
