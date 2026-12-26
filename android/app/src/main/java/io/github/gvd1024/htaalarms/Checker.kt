package io.github.gvd1024.htaalarms

import android.content.Context
import android.util.Log
import io.github.gvd1024.htaalarms.core.Config
import io.github.gvd1024.htaalarms.core.DeltaState
import io.github.gvd1024.htaalarms.core.Frontmatter
import io.github.gvd1024.htaalarms.core.IndexEntry
import org.json.JSONObject

/**
 * One check (R2-22): arm the next quarter-hour check first (so a failure never breaks the chain), then read the task
 * folder's change feed, download only the task files that changed, update the index, and re-plan every alarm.
 * Offline or signed out, the alarms already planned stay and ring.
 */
object Checker {
    private const val TAG = "HTAAlarms"
    private val running = Any()

    /**
     * [budgetMs]: how long downloads may take. A broadcast has ~25 s, so a big first read (every task file) is done in
     * parts: progress is saved, and a follow-up check is set for a minute later. A file is read again only when its
     * cTag (content tag) differs from the one in the index, so nothing seen but unread is ever skipped.
     */
    fun check(ctx: Context, reason: String, budgetMs: Long = 18_000): String = synchronized(running) {
        Scheduler.armNextCheck(ctx)
        val settings = Settings(ctx)
        val now = System.currentTimeMillis()
        var result: String
        var more = false
        try {
            val graph = Graph { Auth.token(ctx) }
            var st = State.load(ctx)
            if (st.folder != settings.folder) {          // another folder: start from scratch (the alarms are re-planned below)
                st = State().also { it.rung.putAll(st.rung); it.waiting.putAll(st.waiting); it.snoozed.putAll(st.snoozed); it.ids.putAll(st.ids); it.tests.putAll(st.tests) }
                st.folder = settings.folder
            }
            // R3-8: the folder is remembered by its id; its name is only used to find it the first time
            if (st.delta.rootId == null) { st.delta = DeltaState(graph.folderId(settings.folder)); st.deltaLink = null }
            else {
                val path = graph.folderPath(st.delta.rootId!!)
                if (path == null) {
                    val other = try { graph.folderId(settings.folder) } catch (e: Graph.HttpError) { if (e.code == 404) "" else throw e }
                    throw FolderGone(settings.folder, other)
                }
                if (path != st.folder) { Notify.folderRenamed(ctx, st.folder, path); settings.folder = path; st.folder = path; Log.i(TAG, "task folder renamed or moved") }
            }
            st.goneOther = null
            val page = try { graph.delta(st.delta.rootId!!, st.deltaLink) } catch (e: Graph.HttpError) {
                if (e.code != 410) throw e
                st.delta = DeltaState(st.delta.rootId); graph.delta(st.delta.rootId!!, null)   // feed reset: list the folder again (files already read aren't downloaded again)
            }
            val (changed, _) = st.delta.apply(page.items)
            st.deltaLink = page.deltaLink ?: st.deltaLink
            // the index follows the feed: drop what's gone or out of reach, re-path renamed folders, list what to read
            val toRead = mutableListOf<Pair<String, String>>()
            st.index.keys.retainAll(st.delta.files.keys)
            for ((id, f) in st.delta.files) {
                val path = st.delta.pathOf(id)
                if (path == "_todo.json") { st.configId = id; if (id in changed || st.folderFormat == 0) readFormat(graph, id, st); continue }
                if (path == null || !DeltaState.isTaskPath(path)) { st.index.remove(id); continue }
                val old = st.index[id]
                if (old != null && old.cTag == f.cTag) { if (old.path != path) st.index[id] = old.copy(path = path); continue }
                toRead.add(id to path)
            }
            val deadline = System.currentTimeMillis() + budgetMs
            val files = st.delta.files.toMap()
            val pool = java.util.concurrent.Executors.newFixedThreadPool(4)
            val read = java.util.concurrent.ConcurrentHashMap<String, IndexEntry>()
            try {
                val jobs = toRead.map { (id, path) -> pool.submit(Runnable {
                    if (System.currentTimeMillis() > deadline) return@Runnable
                    val f = files[id] ?: return@Runnable
                    try { read[id] = IndexEntry(id, path, f.eTag, f.cTag, Frontmatter.readTask(path, graph.content(id))) }
                    catch (e: Exception) { Log.w(TAG, "read failed: ${e.javaClass.simpleName}") }
                }) }
                jobs.forEach { try { it.get() } catch (e: Exception) { } }
            } finally { pool.shutdownNow() }
            st.index.putAll(read)
            more = read.size < toRead.size
            st.lastOk = now; st.lastError = if (more) "Still reading: ${toRead.size - read.size} task files left" else ""; st.signInNeeded = false
            st.lastCheck = now
            State.edit(ctx) { cur -> mergeInto(cur, st) }
            result = "ok ($reason): ${page.items.size} changes, ${read.size} read" + if (more) ", ${toRead.size - read.size} left" else ""
        } catch (e: Auth.SignInNeeded) {
            State.edit(ctx) { it.lastCheck = now; it.signInNeeded = true; it.lastError = "Sign-in needed: ${e.message}" }
            Notify.signInNeeded(ctx)
            result = "sign-in needed"
        } catch (e: FolderGone) {
            State.edit(ctx) { it.lastCheck = now; it.goneOther = e.other; it.lastError = e.message!! }
            result = e.message!!
        } catch (e: Exception) {
            val msg = if (e is Graph.HttpError) "OneDrive answered ${e.code}" else "No connection (${e.javaClass.simpleName})"
            State.edit(ctx) { it.lastCheck = now; it.lastError = msg }
            result = "failed: $msg"
        }
        Scheduler.replan(ctx)
        if (more) Scheduler.armFollowUp(ctx)
        Log.i(TAG, "check $result")
        result
    }

    /** Keep what other parts changed meanwhile (rung, waiting popups, snoozes, test alarms, ids); take the folder data from the check. */
    private fun mergeInto(cur: State, st: State) {
        cur.folder = st.folder; cur.deltaLink = st.deltaLink; cur.delta = st.delta
        cur.index.clear(); cur.index.putAll(st.index)
        cur.folderFormat = st.folderFormat; cur.configId = st.configId; cur.goneOther = st.goneOther; cur.lastOk = st.lastOk; cur.lastCheck = st.lastCheck
        cur.lastError = st.lastError; cur.signInNeeded = st.signInNeeded
    }

    private fun readFormat(graph: Graph, id: String, st: State) {
        try { st.folderFormat = JSONObject(graph.content(id)).optInt("format", 0) } catch (e: Exception) { }
    }

    /** The task folder's id is gone. [other] = the id of another folder with its name ("" = none): only used after asking. */
    class FolderGone(folder: String, val other: String) : Exception("The task folder “$folder” was deleted from your OneDrive. Alarms already set still ring; nothing was created in its place.")

    /** "Use the other folder": start over with that one. */
    fun useOther(ctx: Context) = State.edit(ctx) { val id = it.goneOther; if (!id.isNullOrEmpty()) { it.delta = DeltaState(id); it.deltaLink = null; it.index.clear(); it.goneOther = null; it.folderFormat = 0; it.configId = null } }

    /** HTA's format check: a folder from a newer HTA is never written to (alarms still ring). */
    const val KNOWN_FORMAT = Config.KNOWN_FORMAT
}
