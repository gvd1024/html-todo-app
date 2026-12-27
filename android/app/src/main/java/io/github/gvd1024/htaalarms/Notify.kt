package io.github.gvd1024.htaalarms

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent

/** Notification channels and the notifications HTA Alarms posts. */
object Notify {
    const val CH_RING = "ring"          // the ringing alarm (full-screen, category ALARM; the voice is the sound)
    const val CH_WAIT = "waiting"       // a popup that still waits for an answer, after the voice stopped (no sound)
    const val CH_STATUS = "status"      // sign-in needed
    const val RING_ID = 1
    const val SIGNIN_ID = 2
    const val FOLDER_ID = 3

    fun channels(ctx: Context) {
        val nm = ctx.getSystemService(NotificationManager::class.java)
        nm.createNotificationChannel(NotificationChannel(CH_RING, "Ringing reminders", NotificationManager.IMPORTANCE_HIGH).apply {
            description = "A reminder that is speaking now"; setSound(null, null); enableVibration(true); setBypassDnd(true) })
        nm.deleteNotificationChannel("missed")                       // before R3-6
        nm.createNotificationChannel(NotificationChannel(CH_WAIT, "Unanswered reminders", NotificationManager.IMPORTANCE_DEFAULT).apply {
            description = "Reminders that wait for an answer; tap one for its buttons"; setSound(null, null); enableVibration(false) })
        nm.createNotificationChannel(NotificationChannel(CH_STATUS, "Status", NotificationManager.IMPORTANCE_DEFAULT).apply {
            description = "Sign-in needed and other problems" })
    }

    fun action(ctx: Context, key: String, kind: String, label: String, code: Int): Notification.Action {
        val flags = PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        val pi = if (kind == "done") PendingIntent.getActivity(ctx, code, Intent(ctx, RingActivity::class.java).setAction("act.done.$code").putExtra("done", key).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK), flags)
            else PendingIntent.getBroadcast(ctx, code, Intent(ctx, ActionReceiver::class.java).setAction("act.$kind.$code").putExtra("key", key).putExtra("kind", kind), flags)
        return Notification.Action.Builder(null as android.graphics.drawable.Icon?, label, pi).build()
    }

    private const val TAG_WAIT = "waiting"
    private fun waitId(key: String) = 1000 + (key.hashCode() and 0xfffff)

    /** A permanent notification for each popup that waits while the voice is quiet; tap → the popup. Swiped away
     *  (Android 14+ allows it on an unlocked phone) → it comes back. Answered ones go. */
    fun syncWaiting(ctx: Context, list: List<RingService.Popup>) {
        val nm = ctx.getSystemService(NotificationManager::class.java)
        val want = list.associateBy { waitId(it.key) }
        for (n in nm.activeNotifications) if (n.tag == TAG_WAIT && n.id !in want) nm.cancel(TAG_WAIT, n.id)
        for ((id, r) in want) {
            val back = PendingIntent.getBroadcast(ctx, id, Intent(ctx, ActionReceiver::class.java).setAction("act.shown.$id").putExtra("key", r.key).putExtra("kind", "shown"), PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
            nm.notify(TAG_WAIT, id, Notification.Builder(ctx, CH_WAIT).setSmallIcon(R.drawable.ic_bell)
                .setContentTitle("⏰ " + r.text).setContentText(listOfNotNull(if (r.title != r.text) r.title else null, if (r.entry == "now") null else Ui.nice(r.entry), "not answered yet").joinToString(" · "))
                .setCategory(Notification.CATEGORY_REMINDER).setOngoing(true).setAutoCancel(false).setOnlyAlertOnce(true).setVisibility(Notification.VISIBILITY_PUBLIC)
                .setContentIntent(RingService.screenIntent(ctx)).setDeleteIntent(back)
                .addAction(action(ctx, r.key, "done", "Done", id * 4)).addAction(action(ctx, r.key, "dismiss", "Dismiss", id * 4 + 1)).addAction(action(ctx, r.key, "10m", "Snooze 10 min", id * 4 + 2)).build())
        }
    }

    /** R3-8: said once, when the check notices it. */
    fun folderRenamed(ctx: Context, old: String, now: String) {
        val open = PendingIntent.getActivity(ctx, 0, Intent(ctx, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE)
        ctx.getSystemService(NotificationManager::class.java).notify(FOLDER_ID, Notification.Builder(ctx, CH_STATUS).setSmallIcon(R.drawable.ic_bell)
            .setContentTitle("Your task folder is now called “$now”").setContentText("It was “$old”. Nothing to do: HTA Alarms goes on with it.").setContentIntent(open).setAutoCancel(true).build())
    }

    fun signInNeeded(ctx: Context) {
        val open = PendingIntent.getActivity(ctx, 0, Intent(ctx, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE)
        val n = Notification.Builder(ctx, CH_STATUS).setSmallIcon(R.drawable.ic_bell).setContentTitle("HTA Alarms: sign in again")
            .setContentText("New or changed reminders can't be read until you sign in. Alarms already set still ring.")
            .setContentIntent(open).setAutoCancel(true).setOnlyAlertOnce(true).build()
        ctx.getSystemService(NotificationManager::class.java).notify(SIGNIN_ID, n)
    }

    fun cancelSignIn(ctx: Context) = ctx.getSystemService(NotificationManager::class.java).cancel(SIGNIN_ID)
}
