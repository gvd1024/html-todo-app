package io.github.gvd1024.htaalarms.core

import org.junit.Assert.assertEquals
import org.junit.Test

class WriteBackTest {
    /** A strict fake: every upload must carry the current eTag (like OneDrive's If-Match → 412). */
    class Fake(var text: String) : FileApi {
        var config = "{\n  \"folders\": [\"format\"],\n  \"x\": {\"format\": 3},\n  \"format\": 5\n}\n"; var cn = 1; var order = ""
        var n = 1; var uploads = 0; var failNext = 0; var gone = false; var before: (() -> Unit)? = null
        override fun download(itemId: String): Pair<String, String> { if (itemId == "CFG") return config to "c$cn"; if (gone) throw FileApi.NotFound(); return text to "e$n" }
        override fun upload(itemId: String, text: String, ifMatch: String): String {
            if (itemId == "CFG") { if (ifMatch != "c$cn") throw FileApi.PreconditionFailed(); config = text; cn++; order += "C"; return "c$cn" }
            before?.invoke(); before = null
            if (gone) throw FileApi.NotFound()
            if (failNext > 0) { failNext--; n++; throw FileApi.PreconditionFailed() }
            if (ifMatch != "e$n") throw FileApi.PreconditionFailed()
            this.text = text; n++; uploads++; order += "T"; return "e$n"
        }
    }
    private val file = "---\r\nid: t-1\r\ntitle: Gate\r\nstatus: open\r\ndue: 2026-11-14\r\nremind: [2026-11-14 09:00, 2026-11-14 17:00]\r\nweird: [1, 2]\r\n---\r\nbody --- stays\r\n"

    @Test fun dismissAndSnooze() {
        val f = Fake(file)
        assertEquals(WriteBack.Result.WRITTEN, WriteBack.edit(f, "I", "gate.md", "2026-11-14 09:00", null, "CFG"))
        assertEquals(file.replace("[2026-11-14 09:00, 2026-11-14 17:00]", "2026-11-14 17:00"), f.text)
        assertEquals(WriteBack.Result.WRITTEN, WriteBack.edit(f, "I", "gate.md", "2026-11-14 17:00", "2026-11-14 17:10", "CFG"))
        assertEquals(file.replace("[2026-11-14 09:00, 2026-11-14 17:00]", "2026-11-14 17:10"), f.text)
    }

    @Test fun conflictRetriesOnce() {
        val f = Fake(file); f.failNext = 1
        assertEquals(WriteBack.Result.WRITTEN, WriteBack.edit(f, "I", "gate.md", "2026-11-14 09:00", null, "CFG"))
        val g = Fake(file); g.failNext = 2
        assertEquals(WriteBack.Result.CONFLICT, WriteBack.edit(g, "I", "gate.md", "2026-11-14 09:00", null, "CFG"))
        assertEquals(file, g.text)
    }

    @Test fun changedElsewhereMeanwhile() {
        val f = Fake(file)
        f.before = { f.text = file.replace("remind: [2026-11-14 09:00, 2026-11-14 17:00]", "remind: 2026-11-14 17:00"); f.n++ }   // HTA dismissed it first
        assertEquals(WriteBack.Result.GONE, WriteBack.edit(f, "I", "gate.md", "2026-11-14 09:00", null, "CFG"))
        assertEquals(0, f.uploads)
        val d = Fake(file.replace("status: open", "status: done"))
        assertEquals("a task checked off elsewhere: just stop", WriteBack.Result.GONE, WriteBack.edit(d, "I", "gate.md", "2026-11-14 09:00", null, "CFG"))
        val g = Fake(file); g.gone = true
        assertEquals("a task deleted while ringing", WriteBack.Result.GONE, WriteBack.edit(g, "I", "gate.md", "2026-11-14 09:00", null, "CFG"))
        val r = Fake(file.replace("weird:", "remind: 2026-11-15 10:00\r\nweird:"))
        assertEquals("two remind keys: never written", WriteBack.Result.REFUSED, WriteBack.edit(r, "I", "gate.md", "2026-11-14 09:00", null, "CFG"))
    }

    @Test fun format5And6() {
        val one = file.replace("[2026-11-14 09:00, 2026-11-14 17:00]", "2026-11-14 17:00")
        fun six(t: String) = Fake(t).also { it.config = it.config.replace("5", "6") }
        val f = six(one); val c = f.config; assertEquals(WriteBack.Result.WRITTEN, WriteBack.edit(f, "I", "gate.md", "2026-11-14 17:00", null, "CFG"))
        assertEquals("format 6: Dismiss leaves the date", one.replace("2026-11-14 17:00", "2026-11-14"), f.text); assertEquals(c, f.config)
        val g = Fake(one); assertEquals(WriteBack.Result.WRITTEN, WriteBack.edit(g, "I", "gate.md", "2026-11-14 17:00", null, "CFG"))
        assertEquals("format 5: Dismiss takes the entry out, as today's HTA does", one.replace("remind: 2026-11-14 17:00\r\n", ""), g.text); assertEquals("the folder's format is never raised", "T", g.order)
        val rep = one.replace("weird:", "repeat: daily\r\nweird:")
        for (to in listOf(null, "2026-11-14 17:10")) { val r = Fake(rep); assertEquals(WriteBack.Result.DEVICE, WriteBack.edit(r, "I", "gate.md", "2026-11-14 17:00", to, "CFG")); assertEquals("format 5: a repeating task keeps its schedule", rep, r.text) }
        val h = six(rep); assertEquals(WriteBack.Result.WRITTEN, WriteBack.edit(h, "I", "gate.md", "2026-11-14 17:00", "2026-11-14 17:10", "CFG")); assertEquals(rep.replace("17:00", "17:10"), h.text)
        val n = Fake(file).also { it.config = "{\"format\": 7}" }
        assertEquals(WriteBack.Result.NEWER, WriteBack.edit(n, "I", "gate.md", "2026-11-14 17:00", null, "CFG"))
        assertEquals(WriteBack.Result.NEWER, WriteBack.done(n, "I", "gate.md", false, "2026-11-14", "CFG")); assertEquals("", n.order)
        for (bad in listOf("", "[]", "{", "{\"format\": \"5\"}", "{\"format\": 5, \"format\": 6}")) assertEquals(bad, null, Config.format(bad))
        assertEquals(WriteBack.Result.REFUSED, WriteBack.edit(Fake(file), "I", "gate.md", "2026-11-14 17:00", null, null))
    }

    @Test fun sameMinuteTogether() {
        val f = Fake(file.replace("[2026-11-14 09:00, 2026-11-14 17:00]", "[2026-11-14 17:00 silent, 2026-11-14 17:00 due+0@17:00]"))
        val r = IndexEntry("I", "gate.md", "", "", Frontmatter.readTask("gate.md", f.text)).reminders()
        assertEquals(listOf("I|2026-11-14 17:00"), r.map { it.key }); assertEquals("one of them speaks", false, r[0].silent)
        assertEquals(WriteBack.Result.WRITTEN, WriteBack.edit(f, "I", "gate.md", r[0].entry, "2026-11-14 18:00", "CFG"))
        assertEquals(file.replace("[2026-11-14 09:00, 2026-11-14 17:00]", "[2026-11-14 18:00 due+0@17:00, 2026-11-14 18:00 silent]"), f.text)
    }

    @Test fun done() {
        val f = Fake(file)
        assertEquals(WriteBack.Result.WRITTEN, WriteBack.done(f, "I", "gate.md", false, "2026-11-14", "CFG"))
        assertEquals("---\r\nid: t-1\r\ntitle: Gate\r\nstatus: done\r\ndue: 2026-11-14\r\ncompleted: 2026-11-14\r\nweird: [1, 2]\r\n---\r\nbody --- stays\r\n", f.text)
        assertEquals("already done", WriteBack.Result.GONE, WriteBack.done(f, "I", "gate.md", false, "2026-11-14", "CFG"))
        for (t in listOf(file.replace("weird:", "repeat: weekly\r\nweird:"), file + "- [ ] still open\r\n")) { val g = Fake(t)
            assertEquals(WriteBack.Result.HANDOFF, WriteBack.done(g, "I", "gate.md", false, "2026-11-14", "CFG")); assertEquals(t, g.text) }
        assertEquals(WriteBack.Result.HANDOFF, WriteBack.done(Fake(file), "I", "gate.md", true, "2026-11-14", "CFG"))
        val h = Fake(file); h.before = { h.text = file + "- [ ] added meanwhile\r\n"; h.n++ }
        assertEquals("changed meanwhile: looked at again", WriteBack.Result.HANDOFF, WriteBack.done(h, "I", "gate.md", false, "2026-11-14", "CFG"))
    }

    @Test fun openSubtasksAtAnyLevel() {
        fun e(id: String, parent: String, status: String) = IndexEntry(id, "$id.md", "", "", Frontmatter.Task(id, id, status, "", emptyList(), "", "", parent))
        val idx = listOf(e("a", "", "open"), e("b", "a", "done"), e("c", "b", "active"), e("d", "", "open"), e("e", "d", "done"), e("x", "y", "open"), e("y", "x", "open"))
        assertEquals(true, WriteBack.openSubtasks(idx, "a")); assertEquals(false, WriteBack.openSubtasks(idx, "d")); assertEquals("a loop ends", true, WriteBack.openSubtasks(idx, "x"))
    }

    @Test fun stillThere() {
        val f = Fake(file)
        assertEquals(true, WriteBack.stillThere(f, "I", "gate.md", "2026-11-14 17:00"))
        f.text = file.replace("status: open", "status: done"); assertEquals(false, WriteBack.stillThere(f, "I", "gate.md", "2026-11-14 17:00"))
        f.text = file.replace(", 2026-11-14 17:00", ""); assertEquals(false, WriteBack.stillThere(f, "I", "gate.md", "2026-11-14 17:00"))
        f.gone = true; assertEquals(false, WriteBack.stillThere(f, "I", "gate.md", "2026-11-14 17:00"))
    }
}
