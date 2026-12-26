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

/**
 * `_todo.json`, as text: only its format is read. The alarm apps never raise it, HTA does: a new HTA Alarms can be there
 * before the new HTA, and an HTA that only knows format 5 opens a format 6 folder read-only.
 */
object Config {
    /** The newest data format this code understands. A folder from a newer HTA is never written to. */
    const val KNOWN_FORMAT = 6

    /** The top-level "format" number, or null (none, twice, not a number, or not a JSON object). */
    fun format(text: String): Int? {
        var depth = 0; var i = 0; var hit: Int? = null
        while (i < text.length) {
            when (text[i]) {
                '{', '[' -> depth++
                '}', ']' -> depth--
                '"' -> {
                    val s = i; i++
                    while (i < text.length && text[i] != '"') { if (text[i] == '\\') i++; i++ }
                    if (depth == 1 && i < text.length && text.substring(s, i + 1) == "\"format\"") {
                        // cut the text and anchor with ^: \G with a start index never matches in Android's regex engine
                        val m = Regex("^\\s*:\\s*([0-9]{1,9})\\s*[,}]").find(text.substring(i + 1))
                        if (m != null) { if (hit != null) return null; hit = m.groupValues[1].toInt() }
                    }
                }
            }
            i++
        }
        return if (depth == 0) hit else null
    }
}

/**
 * Answers written to the task file: re-read it, change only the lines that must change, write only if nobody changed it
 * meanwhile (once more after a conflict). [configId] = the folder's `_todo.json`; its format is checked before every write.
 */
object WriteBack {
    enum class Result { WRITTEN, GONE, REFUSED, CONFLICT, NEWER, HANDOFF, DEVICE }

    /**
     * Dismiss ([to] = null) or move ([to] = `YYYY-MM-DD HH:MM`) one reminder ([Remind.answer]).
     * In a folder below format 6 the rules of format 5 count, since the HTA next to it may be an older one: Dismiss takes
     * the entry out (there are no date-only ones), and a repeating task's reminders are a schedule that HTA moves along
     * with the due date, so they're never changed here: [Result.DEVICE] = keep the answer on this device.
     */
    fun edit(api: FileApi, itemId: String, path: String, entry: String, to: String?, configId: String?): Result =
        attempt(api, itemId, configId) { text, format ->
            val task = Frontmatter.readTask(path, text) ?: return@attempt Step(Result.REFUSED)
            val cur = task.remind ?: return@attempt Step(Result.REFUSED)
            if (!Remind.ringable(task.status)) return@attempt Step(Result.GONE)
            val hit = cur.firstOrNull { Remind.parse(it) != null && Remind.minute(it) == Remind.minute(entry) } ?: return@attempt Step(Result.GONE)
            if (format < 6 && Remind.repeats(task.repeat, task.due)) return@attempt Step(Result.DEVICE)
            val next = (if (format < 6 && to == null) cur.filter { Remind.parse(it) == null || Remind.minute(it) != Remind.minute(entry) } else Remind.answer(cur, hit, to))
                ?: return@attempt Step(Result.GONE)
            Step(Result.WRITTEN, Frontmatter.remindPatch(text, next))
        }

    /**
     * Done (R3-6): only a plain task (no repeat, no open subtask, no unchecked line) is completed here. Anything else is
     * [Result.HANDOFF]: HTA does those. GONE = already done, archived or deleted.
     */
    fun done(api: FileApi, itemId: String, path: String, openSubtasks: Boolean, today: String, configId: String?): Result {
        if (openSubtasks) return Result.HANDOFF
        return attempt(api, itemId, configId) { text, _ ->
            val task = Frontmatter.readTask(path, text) ?: return@attempt Step(Result.REFUSED)
            if (!Remind.ringable(task.status)) return@attempt Step(Result.GONE)
            if (!task.plain) return@attempt Step(Result.HANDOFF)
            Step(Result.WRITTEN, Frontmatter.donePatch(text, today))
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

    private class Step(val result: Result, val text: String? = null)

    private fun attempt(api: FileApi, itemId: String, configId: String?, change: (String, Int) -> Step): Result {
        repeat(2) {
            val format = try { Config.format(api.download(configId ?: return Result.REFUSED).first) } catch (e: FileApi.NotFound) { null } ?: return Result.REFUSED
            if (format > Config.KNOWN_FORMAT) return Result.NEWER
            val (text, version) = try { api.download(itemId) } catch (e: FileApi.NotFound) { return Result.GONE }
            val s = change(text, format)
            if (s.result != Result.WRITTEN) return s.result
            if (s.text == null) return Result.REFUSED
            if (s.text == text) return Result.WRITTEN
            try { api.upload(itemId, s.text, version); return Result.WRITTEN }
            catch (e: FileApi.PreconditionFailed) { /* changed elsewhere: read again */ }
            catch (e: FileApi.NotFound) { return Result.GONE }
        }
        return Result.CONFLICT
    }
}
