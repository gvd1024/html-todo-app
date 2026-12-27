package io.github.gvd1024.htaalarms.core

import java.time.ZoneId

/**
 * One popup that HTA Alarms knows about: a task file's reminder at one minute. Two entries at the same minute (a fixed and
 * a relative one) are one reminder, answered together (R3-1). key = "<file id>|<YYYY-MM-DD HH:MM>".
 */
data class Reminder(val itemId: String, val path: String, val taskId: String, val title: String, val text: String, val entry: String, val repeats: Boolean, val silent: Boolean = false) {
    val at get() = Remind.minute(entry)
    val key get() = "$itemId|$at"
    val speak get() = text.ifBlank { title }
}

/** What the local index holds for one task file. */
data class IndexEntry(val itemId: String, val path: String, val eTag: String, val cTag: String, val task: Frontmatter.Task?) {
    fun reminders(): List<Reminder> {
        val t = task ?: return emptyList()
        if (!Remind.ringable(t.status)) return emptyList()
        val rep = Remind.repeats(t.repeat, t.due)
        return (t.remind ?: emptyList()).filter { Remind.parse(it) != null }.groupBy { Remind.minute(it) }.values
            .map { same -> Reminder(itemId, path, t.id, t.title, t.remindText, same[0], rep, same.all { Remind.isSilent(it) }) }
    }
}

/**
 * Decides what to schedule. [rung] = keys that already rang (or were answered) on this device; [snoozed] = snoozes that
 * couldn't be written to the file (offline, signed out), key → epoch ms, this device only.
 */
object Planner {
    data class Plan(val reminder: Reminder, val atMillis: Long, val late: Boolean, val snoozed: Boolean)

    fun plan(index: Collection<IndexEntry>, nowMillis: Long, zone: ZoneId, rung: Set<String>, snoozed: Map<String, Long>): List<Plan> {
        val out = mutableListOf<Plan>()
        for (r in all(index)) {
            val at = Remind.epochMillis(r.entry, zone) ?: continue
            val z = snoozed[r.key]
            when {
                z != null -> out.add(Plan(r, maxOf(z, nowMillis), false, true))
                r.key in rung -> {}                                   // rang or answered on this device already
                at > nowMillis -> out.add(Plan(r, at, false, false))
                nowMillis - at > LATE_LIMIT_MS -> {}                  // more than a day old: listed as unanswered, never rung late
                else -> out.add(Plan(r, nowMillis, nowMillis - at > 2 * 60_000, false))   // found already past: ring at once, "late"
            }
        }
        return out.sortedBy { it.atMillis }
    }

    /** Unanswered = past, already rung here (or too old to ring), not snoozed: the status window lists these with their buttons. */
    fun unanswered(index: Collection<IndexEntry>, nowMillis: Long, zone: ZoneId, rung: Set<String>, snoozed: Map<String, Long>) =
        all(index).filter { r -> val at = Remind.epochMillis(r.entry, zone)
            at != null && at <= nowMillis && r.key !in snoozed && (r.key in rung || nowMillis - at > LATE_LIMIT_MS) }

    /** A reminder found past rings late only within a day (HTA's popup has the same limit); older ones are only listed. */
    const val LATE_LIMIT_MS = 24 * 3600_000L

    /** Every reminder once: two files with the same task id (a conflict copy) ring once, like HTA. */
    private fun all(index: Collection<IndexEntry>) =
        index.sortedBy { it.path }.flatMap { it.reminders() }.distinctBy { it.taskId + "|" + it.at }

    fun find(index: Collection<IndexEntry>, key: String): Reminder? = index.asSequence().flatMap { it.reminders() }.firstOrNull { it.key == key }
}

/**
 * A popup that waits for its answer (R3-6). [since] = when it came up. The voice speaks for 3 minutes, and again every
 * 10 minutes during the first hour; then the popup waits silently, for as long as it takes. A silent reminder never
 * speaks; a muted one never again.
 */
data class Waiting(val since: Long, val late: Boolean = false, val silent: Boolean = false, val muted: Boolean = false) {
    fun speaks(now: Long) = !silent && !muted && now >= since && now - since < HOUR_MS && (now - since) % EVERY_MS < ROUND_MS
    /** When the voice starts next; null = it has said what it had to say. */
    fun nextRound(now: Long): Long? {
        if (silent || muted) return null
        if (now < since) return since
        val n = since + ((now - since) / EVERY_MS + 1) * EVERY_MS
        return if (n - since < HOUR_MS) n else null
    }

    companion object { const val ROUND_MS = 3 * 60_000L; const val EVERY_MS = 10 * 60_000L; const val HOUR_MS = 60 * 60_000L }
}

/** Stable alarm request codes: one per reminder key, kept across restarts; codes of keys that are gone are freed. */
class AlarmIds(private val map: MutableMap<String, Int> = mutableMapOf()) {
    fun codeFor(key: String): Int = map.getOrPut(key) { var c = 1000; val used = map.values.toSet(); while (c in used) c++; c }
    fun retain(keys: Set<String>): Map<String, Int> { val gone = map.filterKeys { it !in keys }; gone.keys.forEach { map.remove(it) }; return gone }
    fun all(): Map<String, Int> = map.toMap()
}
