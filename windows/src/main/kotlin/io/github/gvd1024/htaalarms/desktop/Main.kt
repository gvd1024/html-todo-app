package io.github.gvd1024.htaalarms.desktop

import java.awt.AWTException
import java.awt.CheckboxMenuItem
import java.awt.MenuItem
import java.awt.PopupMenu
import java.awt.SystemTray
import java.awt.TrayIcon
import java.nio.channels.FileChannel
import java.nio.file.FileSystems
import java.nio.file.Files
import java.nio.file.Path
import java.nio.file.StandardOpenOption
import java.nio.file.StandardWatchEventKinds
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import javax.swing.SwingUtilities
import kotlin.concurrent.thread
import kotlin.system.exitProcess

private var lock: java.nio.channels.FileLock? = null       // held (and referenced) for as long as the program runs

/**
 * HTA Alarms for Windows (R3-7): popups that wait, spoken with the Windows voice, from the task folder on this PC. Works
 * with HTA closed. `--tray` = start without the window (used by "Start with Windows").
 */
fun main(args: Array<String>) {
    System.setProperty("sun.awt.noerasebackground", "true")
    val data = System.getenv("HTA_ALARMS_DATA")?.let { Path.of(it) } ?: Path.of(System.getenv("LOCALAPPDATA") ?: System.getProperty("user.home"), "HTA Alarms")
    if (args.firstOrNull() == "--screenshots") { Screenshots.make(Path.of(args[1])); exitProcess(0) }
    if (args.firstOrNull() == "--start-with-windows") exitProcess(if (Windows.setStartWithWindows(args.getOrNull(1) == "on")) 0 else 1)
    Files.createDirectories(data)
    // one copy at a time: a second start asks the first one to show its window
    lock = try { FileChannel.open(data.resolve("lock"), StandardOpenOption.CREATE, StandardOpenOption.WRITE).tryLock() } catch (e: Exception) { null }
    if (lock == null) { Files.writeString(data.resolve("show"), "1"); exitProcess(0) }
    App(data).start(showWindow = "--tray" !in args)
}

class App(private val data: Path) {
    private val engine = Engine(Memory(data.resolve("state.json")), data.resolve("tmp"))
    private val voice = Voice()
    private val work = Executors.newSingleThreadScheduledExecutor { r -> Thread(r, "work").apply { isDaemon = true } }     // the folder is read and written here, never on the screen's thread
    private val popup = PopupWindow(this)
    private val status = StatusWindow(this)
    private var tray: TrayIcon? = null
    @Volatile private var speakers = emptyList<String>()
    @Volatile private var watched = ""

    fun start(showWindow: Boolean) {
        installTray()
        if (showWindow || engine.folder.isEmpty()) status.open()
        run { engine.check() }
        work.scheduleWithFixedDelay({ guard { every() } }, 300, 1000, TimeUnit.MILLISECONDS)
        work.scheduleWithFixedDelay({ guard { engine.check(); changed() } }, 5, 5, TimeUnit.MINUTES)             // the safety net under the watcher
        thread(isDaemon = true, name = "voice") { while (true) { speakRound(); Thread.sleep(500) } }
        thread(isDaemon = true, name = "watch") { while (true) { try { watch() } catch (e: Exception) { log("watch", e) }; Thread.sleep(3000) } }
    }

    private fun every() {
        val show = data.resolve("show"); if (Files.deleteIfExists(show)) SwingUtilities.invokeLater { status.open() }
        var bring = engine.tick()
        var now = engine.speaking().map { it.key }
        if (now.any { it !in speakers }) { engine.check(); now = engine.speaking().map { it.key }; bring = bring || now.isNotEmpty() }        // before each round: answered elsewhere?
        if (speakers.isNotEmpty() && now.toSet() != speakers.toSet()) voice.stop()
        speakers = now
        if (bring) changed(bring = true) else if (engine.popups().map { it.key to it.waiting } != popup.shown) changed()
    }

    private fun speakRound() {
        val say = engine.speaking().filter { it.key in speakers }.map { it.text }
        if (say.isEmpty()) return
        voice.say(say); if (voice.problem.isNotEmpty()) { if (status.voiceProblem != voice.problem) log("voice", Exception(voice.problem)); status.voiceProblem = voice.problem; Thread.sleep(20_000) } else status.voiceProblem = ""
        Thread.sleep(4000)
    }

    /** Waits for a change in the folder or one of its folders, then checks once things are quiet for a second. */
    private fun watch() {
        val root = engine.folder; if (root.isEmpty() || !Files.isDirectory(Path.of(root))) return
        watched = root
        FileSystems.getDefault().newWatchService().use { ws ->
            val kinds = arrayOf(StandardWatchEventKinds.ENTRY_CREATE, StandardWatchEventKinds.ENTRY_MODIFY, StandardWatchEventKinds.ENTRY_DELETE)
            Path.of(root).register(ws, *kinds)
            val dirs = Files.newDirectoryStream(Path.of(root)).use { d -> d.filter { Files.isDirectory(it) && !it.fileName.toString().startsWith(".") } }; dirs.forEach { it.register(ws, *kinds) }
            run { engine.check() }
            while (engine.folder == root) {
                val k = ws.poll(5, TimeUnit.SECONDS) ?: if (Files.isDirectory(Path.of(root))) continue else break
                k.pollEvents(); k.reset(); Thread.sleep(1000)
                while (true) { val more = ws.poll() ?: break; more.pollEvents(); more.reset() }
                run { engine.check() }
                val now = Files.newDirectoryStream(Path.of(root)).use { d -> d.filter { Files.isDirectory(it) && !it.fileName.toString().startsWith(".") } }
                if (now.toSet() != dirs.toSet()) break                         // a folder was made, renamed or deleted: watch the new set
            }
        }
    }

    /** Off the screen's thread, then the windows follow. */
    fun run(then: (String) -> Unit = {}, fn: () -> Any?) { work.execute { guard { val r = fn(); changed(); SwingUtilities.invokeLater { then(r as? String ?: "") } } } }
    private fun guard(fn: () -> Unit) { try { fn() } catch (e: Exception) { log("work", e) } }

    private fun changed(bring: Boolean = false) {
        val s = engine.status()
        SwingUtilities.invokeLater {
            popup.show(s.popups, bring); status.show(s)
            tray?.let { it.image = Look.icon(s.popups.isNotEmpty(), it.size.width.coerceAtLeast(16)); it.toolTip = if (s.popups.isEmpty()) "HTA Alarms" + (if (s.ok) "" else ": see the window") else "HTA Alarms: ${s.popups.size} waiting for an answer" }
        }
    }

    // --- what the windows call
    val htaUrl get() = engine.htaUrl
    val folder get() = engine.folder
    fun answer(key: String, kind: String, to: String? = null) { voice.stop(); run(popup::say) { engine.answer(key, kind, to).message } }
    fun done(key: String) { voice.stop(); run(popup::say) { val a = engine.done(key); a.message + if (a.openTask != null && !Windows.openTask(engine.htaUrl, a.openTask)) " (HTA couldn't be opened from here.)" else "" } }
    fun mute(keys: List<String>) { voice.stop(); run { engine.mute(keys) } }
    fun checkNow() = run { engine.check() }
    fun testAlarm() = run { engine.test() }
    fun configure(folder: String, url: String, done: (String) -> Unit) = run(done) { engine.configure(folder, url) }
    fun openPopups() { if (popup.shown.isNotEmpty()) popup.bring() else status.open() }
    fun quit() { voice.stop(); exitProcess(0) }

    private fun installTray() {
        if (!SystemTray.isSupported()) return
        val menu = PopupMenu()
        fun item(label: String, fn: () -> Unit) = menu.add(MenuItem(label).apply { addActionListener { fn() } })
        item("Open HTA Alarms") { status.open() }; item("Unanswered reminders") { openPopups() }
        Windows.startsWithWindows()?.let { on -> val c = CheckboxMenuItem("Start with Windows", on); c.addItemListener { val want = c.state; run { if (!Windows.setStartWithWindows(want)) SwingUtilities.invokeLater { c.state = !want } } }; menu.add(c) }
        menu.addSeparator(); item("Quit") { quit() }
        val t = TrayIcon(Look.icon(false, SystemTray.getSystemTray().trayIconSize.width), "HTA Alarms", menu); t.addActionListener { openPopups() }
        try { SystemTray.getSystemTray().add(t); tray = t } catch (e: AWTException) { log("tray", e) }
    }

    private fun log(where: String, e: Exception) { try { val f = data.resolve("log.txt"); if (Files.exists(f) && Files.size(f) > 200_000) Files.delete(f)
        Files.writeString(f, "${java.time.LocalDateTime.now().withNano(0)} $where: ${e.javaClass.simpleName} ${e.message}\n", StandardOpenOption.CREATE, StandardOpenOption.APPEND) } catch (x: Exception) { } }
}
