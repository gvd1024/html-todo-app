package io.github.gvd1024.htaalarms

import android.content.Context
import io.github.gvd1024.htaalarms.core.Planner
import io.github.gvd1024.htaalarms.core.Remind
import io.github.gvd1024.htaalarms.core.WriteBack
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId

/**
 * The answers (R2-22, R3-1, R3-6): Done, Dismiss, Snooze, Reschedule. They go to the task file (for repeating tasks only
 * once the folder is at data format 6; before that they stay on this phone, see [WriteBack.edit]):
 * a line-level edit with If-Match, once more after a 412; gone elsewhere → just stop. When the file can't be written
 * (offline, signed out, a newer data format), Dismiss and Snooze are kept on this phone and the message says so; Done
 * says "Not marked done" and the popup stays.
 */
object Actions {
    /** kind: dismiss | 10m | 1h | tomorrow | at (with [to0] = "YYYY-MM-DD HH:MM") | mute. → a short message for the screen. */
    fun answer(ctx: Context, key: String, kind: String, to0: String?): String {
        if (kind == "mute") { RingService.mute(ctx, listOf(key)); return "Muted" }
        if (kind == "at" && (to0 == null || Remind.parse(to0) == null)) return "Not a valid time."
        State.edit(ctx) { it.waiting.remove(key) }                       // the voice and the popup stop at once
        RingService.waitingChanged(ctx)
        if (key.startsWith("test|")) { Scheduler.replan(ctx); return "Test reminder done" }
        val st = State.load(ctx)
        val r = Planner.find(st.index.values, key) ?: run { Scheduler.replan(ctx); return "That reminder is gone (changed elsewhere)." }
        val zone = ZoneId.systemDefault()
        val to = when (kind) { "dismiss" -> null; "at" -> to0; else -> Remind.snooze(kind, r.entry, Instant.now(), zone) }
        val device = { why: String ->
            State.edit(ctx) { s -> s.rung[key] = System.currentTimeMillis(); if (to != null) s.snoozed[key] = Remind.epochMillis(to, zone)!! else s.snoozed.remove(key) }
            Scheduler.replan(ctx); why
        }
        val local = { why: String -> device("$why On this phone only: the task file still has the old reminder.") }
        val res = try { WriteBack.edit(Graph { Auth.token(ctx) }, r.itemId, r.path, r.entry, to, st.configId) }
            catch (e: Auth.SignInNeeded) { return local("Sign-in needed.") }
            catch (e: Exception) { return local("No connection.") }
        return when (res) {
            WriteBack.Result.WRITTEN -> { State.edit(ctx) { it.rung[key] = System.currentTimeMillis(); it.snoozed.remove(key) }; Checker.check(ctx, "after $kind"); if (to == null) "Dismissed" else "Moved to $to" }
            WriteBack.Result.GONE -> { Checker.check(ctx, "gone"); "It was already changed elsewhere." }
            WriteBack.Result.NEWER -> local("This folder is from a newer HTA: update HTA Alarms.")
            WriteBack.Result.DEVICE -> device(if (to == null) "Dismissed: it comes back with the next repeat." else "Snoozed on this phone.")
            WriteBack.Result.CONFLICT -> local("The task keeps changing elsewhere.")
            else -> local("The task file can't be edited safely (check it in HTA).")
        }
    }

    /** Done. → a message, and the task's id when HTA has to finish it. The popup only goes once the task really is done. */
    fun done(ctx: Context, key: String): Pair<String, String?> {
        if (key.startsWith("test|")) return answer(ctx, key, "dismiss", null) to null
        RingService.mute(ctx, listOf(key))                                // whoever taps Done has heard it
        Checker.check(ctx, "before done")                                 // subtasks added elsewhere since the last check
        val st = State.load(ctx)
        val r = Planner.find(st.index.values, key) ?: return "It was already changed elsewhere." to null
        val res = try { WriteBack.done(Graph { Auth.token(ctx) }, r.itemId, r.path, WriteBack.openSubtasks(st.index.values, r.taskId), LocalDate.now().toString(), st.configId) }
            catch (e: Auth.SignInNeeded) { return "Not marked done: sign-in needed." to null }
            catch (e: Exception) { return "Not marked done: no connection." to null }
        return when (res) {
            WriteBack.Result.WRITTEN -> { State.edit(ctx) { it.waiting.remove(key) }; RingService.waitingChanged(ctx); Checker.check(ctx, "after done"); "Done: “${r.title}”" to null }
            WriteBack.Result.GONE -> { State.edit(ctx) { it.waiting.remove(key) }; Checker.check(ctx, "gone"); "It was already done or changed elsewhere." to null }
            WriteBack.Result.HANDOFF -> { Scheduler.armFollowUp(ctx); (if (r.repeats) "It repeats: finish it in HTA." else "It has open items: finish it in HTA.") to r.taskId }
            WriteBack.Result.NEWER -> "Not marked done: this folder is from a newer HTA. Update HTA Alarms." to null
            WriteBack.Result.CONFLICT -> "Not marked done: the task keeps changing elsewhere. Try again." to null
            WriteBack.Result.REFUSED, WriteBack.Result.DEVICE -> "Not marked done: the task file can't be edited safely (check it in HTA)." to null
        }
    }
}
