package io.github.gvd1024.htaalarms.core

/** The few calls a write-back needs: Microsoft Graph (Android), a local folder (Windows), or a fake (tests). Files are
 *  named by an opaque id: Graph's item id, or the path in the folder. */
interface FileApi {
    /** → (text, version) or throws [NotFound]. */
    fun download(itemId: String): Pair<String, String>
    /** Writes only if the file still has version [ifMatch]. → the new version, or throws [PreconditionFailed] / [NotFound]. */
    fun upload(itemId: String, text: String, ifMatch: String): String
    class PreconditionFailed : Exception("412: changed elsewhere")
    class NotFound : Exception("404: not found")
}

/** `_todo.json`, as text: read its format, and raise it without touching anything else in the file (R3-1). */
object Config {
    /** The newest data format this code understands. A folder from a newer HTA is never written to. */
    const val KNOWN_FORMAT = 6

    /** Where the top-level "format" number is: (value, start, end), or null (no such number, or not a JSON object). */
    private fun find(text: String): Triple<Int, Int, Int>? {
        var depth = 0; var i = 0; var hit: Triple<Int, Int, Int>? = null
        while (i < text.length) {
            when (text[i]) {
                '{', '[' -> depth++
                '}', ']' -> depth--
                '"' -> {
                    val s = i; i++
                    while (i < text.length && text[i] != '"') { if (text[i] == '\\') i++; i++ }
                    if (depth == 1 && i < text.length && text.substring(s, i + 1) == "\"format\"") {
                        val m = Regex("\\G\\s*:\\s*(\\d{1,9})(?=\\s*[,}])").find(text, i + 1)
                        if (m != null) { if (hit != null) return null; hit = Triple(m.groupValues[1].toInt(), m.groups[1]!!.range.first, m.groups[1]!!.range.last + 1) }
                    }
                }
            }
            i++
        }
        return if (depth == 0) hit else null
    }

    fun format(text: String): Int? = find(text)?.first

    /** The text with "format" raised to [to] (never lowered); null when it can't be done safely. */
    fun bump(text: String, to: Int): String? { val (v, a, b) = find(text) ?: return null; return if (v >= to) text else text.substring(0, a) + to + text.substring(b) }

    /** Format 6 = anything that isn't a plain `YYYY-MM-DD HH:MM`. */
    fun formatFor(entries: List<String>) = if (entries.any { Remind.isValid(it) && (Remind.parse(it) == null || it != Remind.minute(it)) }) 6 else 5
}

/**
 * Answers written to the task file: re-read it, change only the lines that must change, write only if nobody changed it
 * meanwhile (once more after a conflict). [configId] = the folder's `_todo.json`; its format is checked before every
 * write and raised first when the entry needs it.
 */
object WriteBack {
    enum class Result { WRITTEN, GONE, REFUSED, CONFLICT, NEWER, HANDOFF }

    /** Dismiss ([to] = null) or move ([to] = `YYYY-MM-DD HH:MM`) one reminder ([Remind.answer]). */
    fun edit(api: FileApi, itemId: String, path: String, entry: String, to: String?, configId: String?): Result =
        attempt(api, itemId, configId) { text ->
            val task = Frontmatter.readTask(path, text) ?: return@attempt Step(Result.REFUSED)
            val cur = task.remind ?: return@attempt Step(Result.REFUSED)
            if (!Remind.ringable(task.status)) return@attempt Step(Result.GONE)
            val hit = cur.firstOrNull { Remind.parse(it) != null && Remind.minute(it) == Remind.minute(entry) } ?: return@attempt Step(Result.GONE)
            val next = Remind.answer(cur, hit, to) ?: return@attempt Step(Result.GONE)
            Step(Result.WRITTEN, Frontmatter.remindPatch(text, next), Config.formatFor(next))
        }

    /**
     * Done (R3-6): only a plain task (no repeat, no open subtask, no unchecked line) is completed here. Anything else is
     * [Result.HANDOFF]: HTA does those. GONE = already done, archived or deleted.
     */
    fun done(api: FileApi, itemId: String, path: String, openSubtasks: Boolean, today: String, configId: String?): Result {
        if (openSubtasks) return Result.HANDOFF
        return attempt(api, itemId, configId) { text ->
            val task = Frontmatter.readTask(path, text) ?: return@attempt Step(Result.REFUSED)
            if (!Remind.ringable(task.status)) return@attempt Step(Result.GONE)
            if (!task.plain) return@attempt Step(Result.HANDOFF)
            Step(Result.WRITTEN, Frontmatter.donePatch(text, today), 0)
        }
    }

    /** Is this reminder still to be answered? Read from the file itself, before the voice starts again. */
    fun stillThere(api: FileApi, itemId: String, path: String, entry: String): Boolean {
        val text = try { api.download(itemId).first } catch (e: FileApi.NotFound) { return false }
        val t = Frontmatter.readTask(path, text) ?: return true
        return Remind.ringable(t.status) && (t.remind ?: return true).any { Remind.parse(it) != null && Remind.minute(it) == Remind.minute(entry) }
    }

    /** Open subtasks at any level (HTA's rule: a done or archived one doesn't count, but what's under it does). */
    fun openSubtasks(index: Collection<IndexEntry>, taskId: String): Boolean {
        val tasks = index.mapNotNull { it.task }.groupBy { it.parent }; val seen = mutableSetOf(taskId); val todo = ArrayDeque(listOf(taskId))
        while (todo.isNotEmpty()) for (t in tasks[todo.removeFirst()] ?: emptyList()) if (seen.add(t.id)) { if (Remind.ringable(t.status)) return true; todo.add(t.id) }
        return false
    }

    private class Step(val result: Result, val text: String? = null, val format: Int = 0)

    private fun attempt(api: FileApi, itemId: String, configId: String?, change: (String) -> Step): Result {
        repeat(2) {
            val (text, version) = try { api.download(itemId) } catch (e: FileApi.NotFound) { return Result.GONE }
            val s = change(text)
            if (s.result != Result.WRITTEN) return s.result
            if (s.text == null) return Result.REFUSED
            ensureFormat(api, configId, s.format)?.let { return it }
            if (s.text == text) return Result.WRITTEN
            try { api.upload(itemId, s.text, version); return Result.WRITTEN }
            catch (e: FileApi.PreconditionFailed) { /* changed elsewhere: read again */ }
            catch (e: FileApi.NotFound) { return Result.GONE }
        }
        return Result.CONFLICT
    }

    /** null = go ahead. The folder says the format first, then the task file is written (rule 15). */
    private fun ensureFormat(api: FileApi, configId: String?, need: Int): Result? {
        if (configId == null) return Result.REFUSED
        repeat(2) {
            val (text, version) = try { api.download(configId) } catch (e: FileApi.NotFound) { return Result.REFUSED }
            val f = Config.format(text) ?: return Result.REFUSED
            if (f > Config.KNOWN_FORMAT) return Result.NEWER
            if (f >= need) return null
            try { api.upload(configId, Config.bump(text, need) ?: return Result.REFUSED, version); return null }
            catch (e: FileApi.PreconditionFailed) { }
            catch (e: FileApi.NotFound) { return Result.REFUSED }
        }
        return Result.CONFLICT
    }
}
