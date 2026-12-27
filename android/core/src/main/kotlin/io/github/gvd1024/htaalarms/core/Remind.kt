package io.github.gvd1024.htaalarms.core

import java.time.DateTimeException
import java.time.Instant
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.LocalTime
import java.time.ZoneId
import java.time.ZonedDateTime
import java.time.temporal.ChronoUnit
import kotlin.math.abs

/** One reminder (data format 6, R3-1): the actual date and time of this occurrence, and the rule of a relative one. */
data class Entry(val date: LocalDate, val time: LocalTime?, val silent: Boolean, val rule: Rule?) {
    /** [days] from the due date (negative = before), at [time] (null = a date-only rule). */
    data class Rule(val days: Int, val time: LocalTime?)

    override fun toString(): String = "%04d-%02d-%02d".format(date.year, date.monthValue, date.dayOfMonth) +
        (time?.let { " " + hm(it) } ?: "") + (if (silent) " silent" else "") +
        (rule?.let { " due" + (if (it.days < 0) "-" else "+") + abs(it.days) + (it.time?.let { t -> "@" + hm(t) } ?: "") } ?: "")

    private fun hm(t: LocalTime) = "%02d:%02d".format(t.hour, t.minute)
}

/**
 * Reminder values and time math (R2-22, R3-1). Grammar of an entry:
 * `YYYY-MM-DD[ HH:MM][ silent][ due(+|-)N[@HH:MM]]`, 24-hour, local time, no zone. The first part is what rings; the
 * rule is only used when the due date changes. The same rules as HTA (rmParse … remindDone in app/index.html), proven by
 * tests/fixtures/frontmatter.
 */
object Remind {
    private val RE = Regex("^([0-9]{4}-[0-9]{2}-[0-9]{2})(?: ([0-9]{2}):([0-9]{2}))?( silent)?(?: due([+-])([0-9]{1,3})(?:@([0-9]{2}):([0-9]{2}))?)?$")
    private val YMD = Regex("^([0-9]{4})-([0-9]{2})-([0-9]{2})$")

    /** null = doesn't fit the grammar: ⚠ in HTA, kept as it is, never rings. */
    fun entry(s: String): Entry? {
        val g = (RE.matchEntire(s) ?: return null).groupValues
        fun time(h: String, m: String): LocalTime? = if (h.toInt() > 23 || m.toInt() > 59) null else LocalTime.of(h.toInt(), m.toInt())
        val date = ymd(g[1]) ?: return null
        val at = if (g[2].isEmpty()) null else time(g[2], g[3]) ?: return null
        val rule = if (g[5].isEmpty()) null else {
            val t = if (g[7].isEmpty()) null else time(g[7], g[8]) ?: return null
            Entry.Rule(if (g[5] == "-") -g[6].toInt() else g[6].toInt(), t)
        }
        return Entry(date, at, g[4].isNotEmpty(), rule)
    }

    /** When it rings, in local time; null = never (a date only, or not a valid entry). */
    fun parse(s: String): LocalDateTime? = entry(s)?.let { e -> e.time?.let { LocalDateTime.of(e.date, it) } }

    fun isValid(s: String) = entry(s) != null

    /** The part that rings: `YYYY-MM-DD HH:MM` (just the date for a date-only entry, the entry itself when it isn't valid). */
    fun minute(s: String): String = entry(s)?.copy(silent = false, rule = null)?.toString() ?: s

    /** The voice stays off for a silent one. */
    fun isSilent(s: String) = entry(s)?.silent == true

    private fun ymd(s: String): LocalDate? {
        val m = YMD.matchEntire(s) ?: return null
        return try { LocalDate.of(m.groupValues[1].toInt(), m.groupValues[2].toInt(), m.groupValues[3].toInt()) } catch (e: DateTimeException) { null }
    }

    fun isYmd(s: String): Boolean = ymd(s) != null

    /**
     * The answer to a ringing reminder: [to] = null (Dismiss) or `YYYY-MM-DD HH:MM` (Snooze, Reschedule). Two reminders at
     * the same minute are one popup, so the answer applies to both. Relative: only this occurrence changes, the rule
     * stays. Fixed: Dismiss leaves the date, or nothing when the task has another reminder that day.
     * Returns the new list, or null when the entry isn't there any more.
     */
    fun answer(list: List<String>, entry: String, to: String?): List<String>? {
        val p0 = entry(entry) ?: return null
        if (entry !in list) return null
        val hit = list.filter { s -> entry(s)?.let { it.date == p0.date && it.time == p0.time } == true }
        val out = list.filter { it !in hit }.toMutableList()
        val at = to?.let { parse(it) ?: return null }
        var bare = false
        for (s in hit) {
            val p = entry(s)!!
            if (at != null) out.add(p.copy(date = at.toLocalDate(), time = at.toLocalTime()).toString())
            else if (p.rule != null) out.add(p.copy(time = null).toString())
            else bare = true
        }
        if (bare && out.none { entry(it)?.date == p0.date }) out.add(Entry(p0.date, null, false, null).toString())
        return out.distinct()
    }

    /**
     * The due date changed ("" = removed): relative reminders are rebuilt from their rule (one that lands in the past
     * keeps only its date, so nothing rings late), or become fixed at their current dates. Fixed ones never move.
     */
    fun onDue(list: List<String>, due: String, now: LocalDateTime): List<String> {
        val d = if (due.isEmpty()) null else ymd(due) ?: return list
        return list.map { s ->
            val p = entry(s); val r = p?.rule
            if (p == null || r == null) s
            else if (d == null) p.copy(silent = p.silent && p.time != null, rule = null).toString()
            else {
                val date = d.plusDays(r.days.toLong())
                p.copy(date = date, time = r.time?.takeIf { LocalDateTime.of(date, it).isAfter(now) }).toString()
            }
        }.distinct()
    }

    /** Done on a plain task: every reminder goes; entries that don't fit the grammar stay (only a person removes those). */
    fun onDone(list: List<String>): List<String> = list.filter { !isValid(it) }

    fun format(t: LocalDateTime): String = "%04d-%02d-%02d %02d:%02d".format(t.year, t.monthValue, t.dayOfMonth, t.hour, t.minute)

    /**
     * When an entry rings, as an instant in [zone]. A time that doesn't exist (the hour skipped when clocks go
     * forward) rings that many minutes later; a time that happens twice (clocks go back) rings the first time.
     */
    fun epochMillis(entry: String, zone: ZoneId): Long? = parse(entry)?.let { ZonedDateTime.of(it, zone).toInstant().toEpochMilli() }

    /** Snooze: "10m" / "1h" from now (whole minutes), "tomorrow" = the entry's time of day on tomorrow's calendar date. */
    fun snooze(kind: String, entry: String, now: Instant, zone: ZoneId): String? {
        val base = now.truncatedTo(ChronoUnit.MINUTES)
        return when (kind) {
            "10m" -> format(LocalDateTime.ofInstant(base.plus(10, ChronoUnit.MINUTES), zone))
            "1h" -> format(LocalDateTime.ofInstant(base.plus(60, ChronoUnit.MINUTES), zone))
            "tomorrow" -> {
                val today = LocalDateTime.ofInstant(now, zone).toLocalDate()   // not LocalDate.ofInstant: Android has it only from API 34 (minSdk 29)
                val tod = parse(entry)?.toLocalTime() ?: LocalDateTime.ofInstant(base, zone).toLocalTime()
                format(LocalDateTime.of(today.plusDays(1), tod))
            }
            else -> null
        }
    }

    /** The next quarter hour (:00 :15 :30 :45) strictly after [now], in local time. */
    fun nextQuarter(now: ZonedDateTime): ZonedDateTime {
        val hour = now.truncatedTo(ChronoUnit.HOURS)
        var n = hour.plusMinutes((now.minute - now.minute % 15).toLong())
        while (!n.isAfter(now)) n = n.plusMinutes(15)
        return n
    }

    /** Only open and active tasks ring (done, archived, deleted and unknown statuses never do). */
    fun ringable(status: String) = status == "open" || status == "active"

    /** A repeating task (a repeat phrase and a real due date): only HTA checks it off, it knows the schedules. */
    fun repeats(repeat: String, due: String) = repeat.isNotBlank() && isYmd(due)
}
