package io.github.gvd1024.htaalarms.desktop

import io.github.gvd1024.htaalarms.core.FileApi
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import java.nio.file.Files
import java.nio.file.Path
import java.nio.file.attribute.FileTime
import java.time.LocalDateTime
import java.time.ZoneId

class EngineTest {
    @get:Rule val tmp = TemporaryFolder()
    private val zone = ZoneId.of("America/New_York")
    private var now = ms("2026-12-28T16:59")
    private lateinit var root: Path; private lateinit var data: Path
    private fun ms(s: String) = LocalDateTime.parse(s).atZone(zone).toInstant().toEpochMilli()
    private val m = 60_000L

    private fun task(id: String, extra: String, body: String = "Notes\r\n") = "\uFEFF---\r\nid: $id\r\ntitle: Task é $id\r\nstatus: open\r\n${extra}odd key: \"kept\" # c\r\n---\r\n$body"
    private var stamp = 1_000_000L
    private fun put(path: String, text: String) { val p = root.resolve(path); Files.createDirectories(p.parent); Files.write(p, text.toByteArray()); stamp += 5000; Files.setLastModifiedTime(p, FileTime.fromMillis(stamp)) }
    private fun get(path: String) = String(Files.readAllBytes(root.resolve(path)))
    private fun files() = Files.walk(root).use { s -> s.filter { Files.isRegularFile(it) }.map { root.relativize(it).toString().replace('\\', '/') }.sorted().toList() }
    private fun engine() = Engine(Memory(data.resolve("state.json")), data.resolve("tmp"), { zone }, { now })
    private fun started(): Engine { val e = engine(); assertEquals(null, e.configure(root.toString(), "")); return e }

    @Before fun setUp() { root = tmp.newFolder("tasks").toPath(); data = tmp.newFolder("data").toPath(); put("_todo.json", "{\n  \"format\": 6,\n  \"folders\": []\n}\n") }

    @Test fun ringsWaitsAndIsAnswered() {
        put("Home/a.md", task("t-a", "remind: 2026-12-28 17:00\r\n")); val e = started()
        assertEquals(listOf("Task é t-a"), e.status().upcoming.map { it.text }); assertFalse(e.tick())
        now += m; assertTrue(e.tick()); val k = e.popups().single().key; assertFalse(e.popups()[0].waiting.late)
        assertFalse("rings once", e.tick()); assertEquals(1, e.speaking().size)
        now += 5 * m; assertEquals("quiet between rounds", 0, e.speaking().size); now += 5 * m; assertEquals("again after 10 minutes", 1, e.speaking().size)
        e.mute(listOf(k)); assertEquals(0, e.speaking().size); now += 10 * m; assertEquals("muted for good", 0, e.speaking().size); assertEquals("the popup stays", 1, e.popups().size)
        val e2 = engine(); e2.check(); assertEquals("…also after a restart", true, e2.popups().single().waiting.muted)
        val a = e2.answer(k, "10m"); assertTrue(a.message, a.answered)
        assertEquals(task("t-a", "remind: 2026-12-28 17:30\r\n"), get("Home/a.md")); assertEquals(0, e2.popups().size)
        now = ms("2026-12-28T17:30"); assertTrue(e2.tick()); e2.answer(e2.popups()[0].key, "dismiss")
        assertEquals("Dismiss leaves the date", task("t-a", "remind: 2026-12-28\r\n"), get("Home/a.md"))
        assertEquals("nothing else in the folder", listOf("Home/a.md", "_todo.json"), files())
    }

    @Test fun afterSleep() {
        put("a.md", task("t-a", "remind: 2026-12-28 17:00\r\n")); put("b.md", task("t-b", "remind: 2026-12-28 18:00 silent\r\n")); put("old.md", task("t-o", "remind: 2026-12-26 09:00\r\n")); val e = started()
        now = ms("2026-12-28T20:00"); assertTrue(e.tick())
        assertEquals("both that came due while asleep, late; not the two-day-old one", listOf(true, true), e.popups().map { it.waiting.late }); assertEquals("a silent one has no voice", 1, e.speaking().size)
        assertEquals(setOf("Task é t-a", "Task é t-b", "Task é t-o"), e.status().unanswered.map { it.text }.toSet())
    }

    @Test fun answeredElsewhere() {
        put("a.md", task("t-a", "remind: 2026-12-28 17:00\r\n")); val e = started(); now += m; e.tick(); assertEquals(1, e.popups().size)
        put("a.md", task("t-a", "remind: 2026-12-28\r\n")); e.check(); assertEquals("the popup closes", 0, e.popups().size)
        put("a.md", task("t-a", "remind: 2026-12-28 17:05\r\n")); e.check(); now += 5 * m; e.tick()
        put("a.md", task("t-a", "remind: 2026-12-28 17:05\r\n").replace("status: open", "status: done")); val before = get("a.md")
        val r = e.answer(e.popups()[0].key, "dismiss"); assertTrue(r.answered); assertEquals("done elsewhere: not touched", before, get("a.md"))
    }

    @Test fun done() {
        put("a.md", task("t-a", "remind: 2026-12-28 17:00\r\n")); put("r.md", task("t-r", "due: 2026-12-28\r\nremind: 2026-12-28 17:00 due+0@17:00\r\nrepeat: weekly\r\n"))
        put("p.md", task("t-p", "remind: 2026-12-28 17:00\r\n")); put("c.md", task("t-c", "parent: t-p\r\n")); put("l.md", task("t-l", "remind: 2026-12-28 17:00\r\n", "- [ ] open\r\n"))
        val e = started(); now += m; e.tick(); val all = files().associateWith { get(it) }; val by = e.popups().associateBy { it.title }
        assertTrue(e.done(by["Task é t-a"]!!.key).answered); assertEquals(task("t-a", "completed: 2026-12-28\r\n").replace("status: open", "status: done"), get("a.md"))
        for (id in listOf("t-r", "t-p", "t-l")) { val r = e.done(by["Task é $id"]!!.key); assertEquals("$id: HTA finishes it", id, r.openTask); assertFalse(r.answered) }
        for (f in listOf("r.md", "p.md", "c.md", "l.md", "_todo.json")) assertEquals(all[f], get(f)); assertEquals("those popups stay", 3, e.popups().size); assertEquals("…without the voice", 0, e.speaking().size)
    }

    /** The way a day goes in a format 5 folder next to today's HTA, which moves the reminders itself when the task is checked off. */
    @Test fun dailyRoutineInFormat5() {
        put("_todo.json", "{\"format\": 5}"); 
        fun pills(d: Int) = task("t-a", "due: 2026-12-$d\r\nremind: 2026-12-$d 17:00\r\nrepeat: daily\r\n")
        put("a.md", pills(28)); val e = started()
        for (d in 28..31) {
            now = ms("2026-12-${d}T17:00"); assertTrue("rings on Dec $d", e.tick()); val k = e.popups().single().key
            assertEquals("Snoozed on this PC.", e.answer(k, "10m").message); now += 9 * m; assertFalse(e.tick()); now += m; assertTrue("…again after the snooze", e.tick())
            assertTrue(e.answer(k, "dismiss").message.startsWith("Dismissed")); now += 60 * m; assertFalse("dismissed = quiet", e.tick())
            assertEquals("the file is left alone", pills(d), get("a.md")); assertEquals("{\"format\": 5}", get("_todo.json"))
            if (d < 31) { put("a.md", pills(d + 1)); e.check() }          // checked off in HTA
        }
    }

    @Test fun newerFolder() {
        put("a.md", task("t-a", "remind: 2026-12-28 17:00\r\n")); put("_todo.json", "{\"format\": 7}"); val e = started(); now += m; assertTrue("it still rings", e.tick())
        val before = get("a.md"); val r = e.done(e.popups()[0].key); assertFalse(r.answered); assertTrue(r.message, r.message.contains("newer HTA")); assertEquals(1, e.popups().size)
        val s = e.answer(e.popups()[0].key, "10m"); assertTrue(s.message.contains("On this PC only")); assertEquals(before, get("a.md")); assertEquals("{\"format\": 7}", get("_todo.json"))
        now += 9 * m; assertFalse(e.tick()); now += 2 * m; assertTrue("the snooze kept here rings", e.tick())
    }

    @Test fun folderGone() {
        put("a.md", task("t-a", "remind: 2026-12-28 17:00\r\n")); val e = started(); val moved = root.resolveSibling("renamed"); Files.move(root, moved)
        e.check(); assertTrue(e.status().error, e.status().error.contains("is gone")); now += m; assertTrue("what it knew still rings", e.tick())
        assertFalse(e.done(e.popups()[0].key).answered); e.answer(e.popups()[0].key, "dismiss"); assertFalse("never created", Files.exists(root)); assertTrue(get2(moved, "a.md").contains("17:00"))
        assertTrue(e.configure(root.toString(), "")!!.contains("isn't there")); assertEquals(null, e.configure(moved.toString(), "")); assertEquals("", e.status().error)
        assertTrue(e.configure(moved.toString(), "javascript:alert(1)") != null)
    }
    private fun get2(r: Path, p: String) = String(Files.readAllBytes(r.resolve(p)))

    @Test fun storeWritesOnlyWhatItRead() {
        put("a.md", task("t-a", "")); val s = FolderStore(root, data.resolve("tmp")); val (t, v) = s.download("a.md"); assertTrue("the BOM is kept", t.startsWith("\uFEFF"))
        s.upload("a.md", t + "x", v); assertEquals(t + "x", get("a.md"))
        put("a.md", task("t-a", "due: 2027-01-01\r\n")); val b = Files.readAllBytes(root.resolve("a.md"))
        try { s.upload("a.md", t, v); fail("changed since") } catch (e: FileApi.PreconditionFailed) { }
        assertArrayEquals(b, Files.readAllBytes(root.resolve("a.md")))
        try { s.upload("new.md", t, v); fail("doesn't exist") } catch (e: FileApi.NotFound) { }
        for (bad in listOf("../x.md", "a/b/c.md", ".trash/a.md", "README.md", "x.txt")) try { s.download(bad); fail(bad) } catch (e: IllegalArgumentException) { }
        Files.write(root.resolve("latin.md"), "---\nid: t-l\ntitle: caf\u00e9\n---\n".toByteArray(Charsets.ISO_8859_1)); assertEquals(1, s.scan(emptyMap()).unreadable)
        assertEquals("nothing left behind", 0L, Files.list(data.resolve("tmp")).use { it.count() }); assertEquals(listOf("_todo.json", "a.md", "latin.md"), files())
    }
}
