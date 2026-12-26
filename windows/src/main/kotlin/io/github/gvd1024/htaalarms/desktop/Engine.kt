package io.github.gvd1024.htaalarms.desktop

import io.github.gvd1024.htaalarms.core.IndexEntry
import io.github.gvd1024.htaalarms.core.Planner
import io.github.gvd1024.htaalarms.core.Remind
import io.github.gvd1024.htaalarms.core.Waiting
import io.github.gvd1024.htaalarms.core.WriteBack
import org.json.JSONObject
import java.nio.file.Files
import java.nio.file.Path
import java.nio.file.StandardCopyOption
import java.time.Instant
import java.time.ZoneId

/** What this PC remembers between starts: settings, which reminders already rang here, and the popups still waiting. */
class Memory(private val file: Path) {
    var folder = ""
    var htaUrl = DEFAULT_HTA
    val rung = mutableMapOf<String, Long>()
    val waiting = mutableMapOf<String, Waiting>()
    val snoozed = mutableMapOf<String, Long>()          // only when the file couldn't be written

    init {
        if (Files.exists(file)) try {
            val o = JSONObject(Files.readString(file))
            folder = o.optString("folder"); htaUrl = o.optString("htaUrl").ifEmpty { DEFAULT_HTA }
            o.optJSONObject("rung")?.let { m -> m.keys().forEach { rung[it] = m.getLong(it) } }
            o.optJSONObject("snoozed")?.let { m -> m.keys().forEach { snoozed[it] = m.getLong(it) } }
            o.optJSONObject("waiting")?.let { m -> m.keys().forEach { k -> val w = m.getJSONObject(k); waiting[k] = Waiting(w.getLong("since"), w.optBoolean("late"), w.optBoolean("silent"), w.optBoolean("muted")) } }
        } catch (e: Exception) { Files.move(file, file.resolveSibling("state-unreadable.json"), StandardCopyOption.REPLACE_EXISTING) }
    }

    fun save() {
        Files.createDirectories(file.parent)
        val o = JSONObject().put("folder", folder).put("htaUrl", htaUrl).put("rung", JSONObject(rung as Map<*, *>)).put("snoozed", JSONObject(snoozed as Map<*, *>))
            .put("waiting", JSONObject().apply { waiting.forEach { (k, w) -> put(k, JSONObject().put("since", w.since).put("late", w.late).put("silent", w.silent).put("muted", w.muted)) } })
        val tmp = file.resolveSibling(file.fileName.toString() + ".tmp")
        Files.writeString(tmp, o.toString()); Files.move(tmp, file, StandardCopyOption.REPLACE_EXISTING)
    }

    companion object { const val DEFAULT_HTA = "https://gvd1024.github.io/html-todo-app/app/" }
}

/**
 * Everything the app does without a window (tested on a temporary folder): reads the folder, decides what rings, keeps the
 * popups that wait, and writes the answers. The rules are the phone's ([Planner], [Waiting], [WriteBack]). Not thread-safe
 * by itself: every public function takes the lock.
 */
class Engine(private val memory: Memory, private val tempDir: Path, private val zone: () -> ZoneId = { ZoneId.systemDefault() }, private val clock: () -> Long = { System.currentTimeMillis() }) {
    data class Popup(val key: String, val text: String, val title: String, val entry: String, val repeats: Boolean, val waiting: Waiting)
    data class Upcoming(val key: String, val text: String, val title: String, val entry: String, val at: Long, val snoozed: Boolean, val silent: Boolean, val repeats: Boolean)
    /** [error] = what to show in red; [ok] = the folder could be read. */
    data class Status(val folder: String, val ok: Boolean, val error: String, val lastCheck: Long, val format: Int, val tasks: Int, val upcoming: List<Upcoming>, val unanswered: List<Upcoming>, val popups: List<Popup>)
    /** [openTask] = the id of a task that HTA has to finish; [done] = the popup's reminder was answered. */
    data class Answer(val message: String, val answered: Boolean, val openTask: String? = null)

    private var index: Map<String, IndexEntry> = emptyMap()
    private var format = 0
    private var hasConfig = false
    private var error = ""
    private var lastCheck = 0L
    private var testAt: Long? = null

    private fun store() = FolderStore(Path.of(memory.folder), tempDir)

    val htaUrl: String @Synchronized get() = memory.htaUrl
    val folder: String @Synchronized get() = memory.folder

    /** Settings. Another folder starts fresh; the address must be https, http on this PC, or a file. */
    @Synchronized fun configure(folder: String, url: String): String? {
        val f = folder.trim(); val u = url.trim().substringBefore('#').ifEmpty { Memory.DEFAULT_HTA }
        if (f.isNotEmpty() && !Files.isDirectory(Path.of(f))) return "That folder isn't there: $f"
        if (!Regex("^(https://|http://localhost[:/]|file:///).+").matches(u)) return "HTA's address must start with https:// or file:///"
        if (f != memory.folder) { index = emptyMap(); memory.rung.clear(); memory.snoozed.clear(); memory.waiting.clear() }
        memory.folder = f; memory.htaUrl = u; memory.save(); check(); return null
    }

    /** Read the folder (what changed) and forget what is gone. A folder that's gone is only reported: never created. */
    @Synchronized fun check() {
        lastCheck = clock()
        if (memory.folder.isEmpty()) { error = "Choose your task folder in Settings."; return }
        try {
            val s = store().scan(index)
            index = s.index; format = s.format; hasConfig = s.hasConfig
            error = when { s.unreadable > 0 -> "${s.unreadable} file(s) couldn't be read just now."; !s.hasConfig -> "This doesn't look like an HTA task folder (no _todo.json)."; else -> "" }
        } catch (e: FolderStore.FolderMissing) {
            error = "The task folder is gone: ${memory.folder}. Nothing was created. If it was renamed or moved, choose it again in Settings."
            return                                                         // what it knew still rings, like the phone when it's offline
        } catch (e: Exception) { error = "The folder couldn't be read: ${e.message}"; return }
        val live = index.values.flatMap { it.reminders() }.map { it.key }.toSet()
        val a = memory.rung.keys.retainAll(live); val b = memory.snoozed.keys.retainAll(live)
        val c = memory.waiting.keys.removeIf { it !in live && !it.startsWith(TEST) }     // answered, changed or deleted elsewhere: the popup closes
        if (a || b || c) memory.save()
    }

    /** What's due now becomes a popup. Called every second; after sleep the first call finds everything that was missed. → new popups? */
    @Synchronized fun tick(): Boolean {
        val now = clock(); var new = false
        testAt?.let { if (now >= it) { testAt = null; memory.waiting[TEST + it] = Waiting(now); new = true } }
        for (p in Planner.plan(index.values, now, zone(), memory.rung.keys, memory.snoozed)) {
            if (p.atMillis > now) break
            memory.waiting[p.reminder.key] = Waiting(now, p.late, p.reminder.silent); memory.rung[p.reminder.key] = now; memory.snoozed.remove(p.reminder.key); new = true
        }
        if (new) memory.save()
        return new
    }

    @Synchronized fun popups(): List<Popup> = memory.waiting.entries.sortedBy { it.value.since }.mapNotNull { (k, w) ->
        if (k.startsWith(TEST)) Popup(k, "This is a test reminder from HTA Alarms.", "Test reminder", "", false, w)
        else Planner.find(index.values, k)?.let { Popup(k, it.speak, it.title, it.entry, it.repeats, w) } }

    /** What the voice says now (nothing when all are silent, muted, or between two rounds). */
    @Synchronized fun speaking(): List<Popup> { val now = clock(); return popups().filter { it.waiting.speaks(now) } }

    @Synchronized fun status(): Status {
        val now = clock(); val z = zone()
        fun up(r: io.github.gvd1024.htaalarms.core.Reminder, at: Long, sn: Boolean) = Upcoming(r.key, r.speak, r.title, r.entry, at, sn, r.silent, r.repeats)
        return Status(memory.folder, error.isEmpty(), error, lastCheck, format, index.size,
            Planner.plan(index.values, now, z, memory.rung.keys, memory.snoozed).map { up(it.reminder, it.atMillis, it.snoozed) },
            Planner.unanswered(index.values, now, z, memory.rung.keys, memory.snoozed).map { up(it, Remind.epochMillis(it.entry, z)!!, false) }, popups())
    }

    @Synchronized fun mute(keys: Collection<String>) { for (k in keys) memory.waiting[k]?.let { memory.waiting[k] = it.copy(muted = true) }; memory.save() }

    @Synchronized fun test() { testAt = clock() + 60_000L }

    /** kind: dismiss | 10m | 1h | tomorrow | at ([to0] = "YYYY-MM-DD HH:MM"). */
    @Synchronized fun answer(key: String, kind: String, to0: String? = null): Answer {
        if (key.startsWith(TEST)) { memory.waiting.remove(key); memory.save(); return Answer("Test reminder done", true) }
        if (kind == "at" && (to0 == null || Remind.parse(to0) == null)) return Answer("Not a valid time.", false)
        val r = Planner.find(index.values, key) ?: return gone(key, "That reminder is gone (changed elsewhere).")
        val to = when (kind) { "dismiss" -> null; "at" -> to0; else -> Remind.snooze(kind, r.entry, Instant.ofEpochMilli(clock()), zone()) ?: return Answer("Not a valid time.", false) }
        fun device(why: String): Answer {
            memory.waiting.remove(key); memory.rung[key] = clock(); if (to != null) memory.snoozed[key] = Remind.epochMillis(to, zone())!! else memory.snoozed.remove(key)
            memory.save(); return Answer(why, true)
        }
        fun local(why: String) = device("$why On this PC only: the task file still has the old reminder.")
        val res = try { WriteBack.edit(store(), r.itemId, r.path, r.entry, to, config()) } catch (e: Exception) { return local("The task file couldn't be written (${e.message}).") }
        return when (res) {
            WriteBack.Result.WRITTEN -> { memory.waiting.remove(key); memory.rung[key] = clock(); memory.snoozed.remove(key); memory.save(); check(); Answer(if (to == null) "Dismissed" else "Moved to $to", true) }
            WriteBack.Result.GONE -> gone(key, "It was already changed elsewhere.")
            WriteBack.Result.NEWER -> local("This folder is from a newer HTA: update HTA Alarms.")
            WriteBack.Result.DEVICE -> device(if (to == null) "Dismissed: it comes back with the next repeat." else "Snoozed on this PC.")
            WriteBack.Result.CONFLICT -> local("The task keeps changing elsewhere.")
            else -> local("The task file can't be edited safely (check it in HTA).")
        }
    }

    /** Done: a plain task is completed here; anything else opens in HTA and the popup stays until it's done there. */
    @Synchronized fun done(key: String): Answer {
        if (key.startsWith(TEST)) return answer(key, "dismiss")
        mute(listOf(key)); check()
        val r = Planner.find(index.values, key) ?: return gone(key, "It was already changed elsewhere.")
        val today = Instant.ofEpochMilli(clock()).atZone(zone()).toLocalDate().toString()
        val res = try { WriteBack.done(store(), r.itemId, r.path, WriteBack.openSubtasks(index.values, r.taskId), today, config()) } catch (e: Exception) { return Answer("Not marked done: ${e.message}", false) }
        return when (res) {
            WriteBack.Result.WRITTEN -> { memory.waiting.remove(key); memory.save(); check(); Answer("Done: “${r.title}”", true) }
            WriteBack.Result.GONE -> gone(key, "It was already done or changed elsewhere.")
            WriteBack.Result.HANDOFF -> Answer(if (r.repeats) "It repeats: finish it in HTA." else "It has open items: finish it in HTA.", false, r.taskId)
            WriteBack.Result.NEWER -> Answer("Not marked done: this folder is from a newer HTA. Update HTA Alarms.", false)
            WriteBack.Result.CONFLICT -> Answer("Not marked done: the task keeps changing elsewhere. Try again.", false)
            WriteBack.Result.REFUSED, WriteBack.Result.DEVICE -> Answer("Not marked done: the task file can't be edited safely (check it in HTA).", false)
        }
    }

    private fun gone(key: String, message: String): Answer { memory.waiting.remove(key); memory.save(); check(); return Answer(message, true) }
    private fun config() = if (hasConfig) FolderStore.CONFIG else null

    companion object { const val TEST = "test|" }
}
