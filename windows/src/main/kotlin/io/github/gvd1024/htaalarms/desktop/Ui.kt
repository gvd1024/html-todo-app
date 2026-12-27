package io.github.gvd1024.htaalarms.desktop

import io.github.gvd1024.htaalarms.core.Remind
import io.github.gvd1024.htaalarms.core.Waiting
import java.awt.BasicStroke
import java.awt.Color
import java.awt.Component
import java.awt.Cursor
import java.awt.Dimension
import java.awt.FlowLayout
import java.awt.Font
import java.awt.Graphics
import java.awt.Graphics2D
import java.awt.GridLayout
import java.awt.Rectangle
import java.awt.RenderingHints
import java.awt.event.ComponentAdapter
import java.awt.event.ComponentEvent
import java.awt.image.BufferedImage
import java.nio.file.Files
import java.nio.file.Path
import java.time.Instant
import java.time.LocalDateTime
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Date
import java.util.Locale
import javax.imageio.ImageIO
import javax.swing.BorderFactory
import javax.swing.Box
import javax.swing.BoxLayout
import javax.swing.JButton
import javax.swing.JCheckBox
import javax.swing.JComponent
import javax.swing.JDialog
import javax.swing.JFileChooser
import javax.swing.JFrame
import javax.swing.JPanel
import javax.swing.JScrollPane
import javax.swing.JSpinner
import javax.swing.JTextArea
import javax.swing.JTextField
import javax.swing.Scrollable
import javax.swing.SpinnerDateModel
import javax.swing.SwingUtilities
import javax.swing.WindowConstants

/** HTA's colours, and the few widgets the two windows use. */
object Look {
    val BG = Color(0x161b22); val CARD = Color(0x222a34); val LINE = Color(0x39434f); val TEXT = Color(0xe6edf3); val MUTED = Color(0x8b97a6)
    val BLUE = Color(0x2f6fe4); val WARN = Color(0xf5b545); val RED = Color(0xff6b6b); val GREEN = Color(0x3ecf8e)
    private val family = if (Windows.isWindows) "Segoe UI" else Font.SANS_SERIF
    /** Through StyleContext: this way Java falls back to other fonts for what Segoe UI lacks (symbols, emoji, other scripts in a title). */
    fun font(size: Int, bold: Boolean = false): Font = javax.swing.text.StyleContext.getDefaultStyleContext().getFont(family, if (bold) Font.BOLD else Font.PLAIN, size)

    /** Wrapping text that isn't HTML: a task's title is shown exactly as it is. */
    fun text(s: String, size: Int = 14, color: Color = TEXT, bold: Boolean = false): JTextArea = object : JTextArea(s) {
        override fun getMaximumSize() = Dimension(Int.MAX_VALUE, preferredSize.height)
    }.apply { isEditable = false; isFocusable = false; lineWrap = true; wrapStyleWord = true; isOpaque = false; border = BorderFactory.createEmptyBorder(0, 0, 0, 12); font = font(size, bold); foreground = color; alignmentX = Component.LEFT_ALIGNMENT; highlighter = null }

    fun button(label: String, primary: Boolean = false, enabled: Boolean = true, fn: () -> Unit): JButton = object : JButton(label) {
        override fun paintComponent(g: Graphics) {
            val g2 = g.create() as Graphics2D; g2.setRenderingHint(RenderingHints.KEY_ANTIALIASING, RenderingHints.VALUE_ANTIALIAS_ON)
            g2.color = if (primary) BLUE else if (model.isRollover && isEnabled) CARD.brighter() else CARD; g2.fillRoundRect(0, 0, width - 1, height - 1, 10, 10)
            g2.color = if (isFocusOwner) TEXT else LINE; g2.drawRoundRect(0, 0, width - 1, height - 1, 10, 10); g2.dispose(); super.paintComponent(g)
        }
    }.apply { isContentAreaFilled = false; isBorderPainted = false; isFocusPainted = false; isOpaque = false; font = font(14); foreground = if (enabled) TEXT else MUTED; isEnabled = enabled
        cursor = Cursor.getPredefinedCursor(Cursor.HAND_CURSOR); border = BorderFactory.createEmptyBorder(9, 12, 9, 12); addActionListener { fn() } }

    class Column : JPanel(), Scrollable {
        init { layout = BoxLayout(this, BoxLayout.Y_AXIS); background = BG; border = BorderFactory.createEmptyBorder(16, 20, 20, 20) }
        override fun getPreferredScrollableViewportSize(): Dimension = preferredSize
        override fun getScrollableUnitIncrement(r: Rectangle, o: Int, d: Int) = 24
        override fun getScrollableBlockIncrement(r: Rectangle, o: Int, d: Int) = r.height - 40
        override fun getScrollableTracksViewportWidth() = true
        override fun getScrollableTracksViewportHeight() = false
    }
    fun grid(items: List<JComponent>, columns: Int = 2) = JPanel(GridLayout(0, columns, 8, 8)).apply { isOpaque = false; alignmentX = Component.LEFT_ALIGNMENT; items.forEach { add(it) }; maximumSize = Dimension(Int.MAX_VALUE, preferredSize.height) }
    fun gap(h: Int): Component = Box.createVerticalStrut(h)

    /** Lays wrapped text out for a width, so heights are right before the window shows. */
    fun fit(c: Column, width: Int): Int { val inner = width - 40; c.components.filterIsInstance<JTextArea>().forEach { it.setSize(inner, Short.MAX_VALUE.toInt()) }; c.invalidate(); return c.components.sumOf { it.preferredSize.height } + 36 }

    fun icon(waiting: Boolean, size: Int): BufferedImage {
        val s = size.coerceAtLeast(16); val img = BufferedImage(s, s, BufferedImage.TYPE_INT_ARGB); val g = img.createGraphics(); val u = s / 16.0
        g.setRenderingHint(RenderingHints.KEY_ANTIALIASING, RenderingHints.VALUE_ANTIALIAS_ON); g.scale(u, u)
        g.color = if (waiting) WARN else Color(0x5b9bff); g.fillArc(3, 2, 10, 11, 0, 180); g.fillRect(3, 7, 10, 4); g.fillRoundRect(1, 10, 14, 2, 2, 2); g.fillOval(6, 12, 4, 3)
        if (waiting) { g.color = RED; g.fillOval(10, 0, 6, 6) }; g.stroke = BasicStroke(1f); g.dispose(); return img
    }
    fun icons(w: Boolean) = listOf(16, 32, 48, 256).map { icon(w, it) }

    private val NICE = DateTimeFormatter.ofPattern("EEE, MMM d, h:mm a", Locale.US)
    fun nice(entry: String) = Remind.parse(entry)?.format(NICE) ?: entry
    fun nice(ms: Long): String = if (ms <= 0) "not yet" else LocalDateTime.ofInstant(Instant.ofEpochMilli(ms), ZoneId.systemDefault()).format(NICE)
}

/**
 * The popup: centered, always on top, every waiting reminder with its buttons. It never takes the keyboard when it
 * appears, so what you're typing can't press a button. ✕ hides it until the next round or a click on the tray icon; the
 * reminders stay unanswered.
 */
class PopupWindow(private val app: App?) {
    val frame = JFrame("HTA reminder")
    private val col = Look.Column()
    private val message = Look.text("", 13, Look.WARN)
    var shown: List<Pair<String, Waiting>> = emptyList(); private set
    private var last: List<Engine.Popup> = emptyList()

    init {
        frame.isAlwaysOnTop = true; frame.defaultCloseOperation = WindowConstants.HIDE_ON_CLOSE; frame.setAutoRequestFocus(false)
        frame.contentPane = JScrollPane(col).apply { border = BorderFactory.createLineBorder(Look.WARN, 2); viewport.background = Look.BG }; frame.iconImages = Look.icons(true)
        frame.addWindowListener(object : java.awt.event.WindowAdapter() { override fun windowClosing(e: java.awt.event.WindowEvent) { app?.mute(last.filter { it.waiting.speaks(System.currentTimeMillis()) }.map { it.key }) } })
    }

    fun show(q: List<Engine.Popup>, bring: Boolean) {
        val now = q.map { it.key to it.waiting }
        if (now != shown || q != last) { shown = now; last = q; if (q.isEmpty()) message.text = ""; draw(q) }
        if (q.isEmpty()) frame.isVisible = false else if (bring) bring()
    }

    fun bring() { place(); if (!frame.isVisible) frame.isVisible = true; frame.extendedState = JFrame.NORMAL; frame.isAlwaysOnTop = false; frame.isAlwaysOnTop = true; frame.toFront() }

    /** What came of a button. When the popup is gone there's nothing to say any more. */
    fun say(s: String) { if (last.isEmpty()) return; message.text = s; draw(last) }

    fun place(width: Int = 520) {
        val screen = frame.graphicsConfiguration.bounds; val h = Look.fit(col, width) + 52
        frame.setSize(width, h.coerceIn(200, screen.height * 85 / 100)); frame.setLocationRelativeTo(null)
    }

    private fun draw(q: List<Engine.Popup>) {
        col.removeAll()
        col.add(Look.text("HTA reminder" + if (q.size > 1) "s (${q.size})" else "", 13, Look.MUTED))
        for (r in q) {
            col.add(Look.gap(10)); col.add(Look.text(r.text, 24, bold = true)); if (r.title != r.text) col.add(Look.text(r.title, 14, Look.MUTED))
            val sub = listOfNotNull(r.entry.ifEmpty { null }?.let { Look.nice(it) }, if (r.waiting.late) "late" else null, if (r.waiting.silent) "silent" else null).joinToString(" · ")
            if (sub.isNotEmpty()) col.add(Look.text(sub, 14, if (r.waiting.late) Look.WARN else Look.MUTED)); col.add(Look.gap(8))
            fun b(label: String, kind: String) = Look.button(label) { app?.answer(r.key, kind) }
            col.add(Look.grid(listOfNotNull(
                Look.button("Done", primary = true) { app?.done(r.key) }, b("Dismiss", "dismiss"), b("Snooze 10 min", "10m"), b("Snooze 1 hour", "1h"), b("Tomorrow", "tomorrow"),
                Look.button("Snooze until…") { Pick.time(frame)?.let { app?.answer(r.key, "at", it) } }, Look.button("Reschedule…") { Pick.dateTime(frame, r.entry)?.let { app?.answer(r.key, "at", it) } },
                if (r.waiting.silent) null else Look.button(if (r.waiting.muted) "Muted" else "Mute", enabled = !r.waiting.muted) { app?.mute(listOf(r.key)) })))
        }
        if (message.text.isNotEmpty()) { col.add(Look.gap(10)); col.add(message) }
        col.revalidate(); col.repaint(); if (frame.isVisible) place()
    }
}

/** A date and time, typed or with the arrows. → "YYYY-MM-DD HH:MM", or null. */
object Pick {
    private val zone get() = ZoneId.systemDefault()
    private fun ask(owner: JFrame, title: String, start: LocalDateTime, withDate: Boolean): LocalDateTime? {
        val from = Date.from(start.atZone(zone).toInstant()); var ok = false
        fun spin(pattern: String, field: Int) = JSpinner(SpinnerDateModel(from, null, null, field)).apply { editor = JSpinner.DateEditor(this, pattern); font = Look.font(18) }
        val d = spin("EEE, MMM d, yyyy", java.util.Calendar.DAY_OF_MONTH); val t = spin("h:mm a", java.util.Calendar.MINUTE)
        val dlg = JDialog(owner, title, true); val col = Look.Column()
        if (withDate) { col.add(Look.text("Date", 13, Look.MUTED)); col.add(d); col.add(Look.gap(8)) }; col.add(Look.text("Time", 13, Look.MUTED)); col.add(t); col.add(Look.gap(14)); d.alignmentX = 0f; t.alignmentX = 0f
        col.add(Look.grid(listOf(Look.button("Cancel") { dlg.dispose() }, Look.button("OK", primary = true) { try { d.commitEdit(); t.commitEdit(); ok = true; dlg.dispose() } catch (e: java.text.ParseException) { } })))
        dlg.contentPane = col; dlg.isAlwaysOnTop = true; dlg.pack(); dlg.setSize(maxOf(340, dlg.width), dlg.height); dlg.setLocationRelativeTo(owner); dlg.isVisible = true
        if (!ok) return null
        fun at(s: JSpinner) = LocalDateTime.ofInstant((s.value as Date).toInstant(), zone)
        return LocalDateTime.of((if (withDate) at(d) else start).toLocalDate(), at(t).toLocalTime().withSecond(0).withNano(0))
    }
    /** Today at that time, or tomorrow when it has passed. */
    fun time(owner: JFrame): String? { val n = LocalDateTime.now(); return ask(owner, "Snooze until…", n.plusMinutes(30), false)?.let { x -> Remind.format(LocalDateTime.of(n.toLocalDate(), x.toLocalTime()).let { if (it.isAfter(LocalDateTime.now())) it else it.plusDays(1) }) } }
    fun dateTime(owner: JFrame, entry: String): String? = ask(owner, "Reschedule…", Remind.parse(entry)?.takeIf { it.isAfter(LocalDateTime.now()) } ?: LocalDateTime.now().plusHours(1).withMinute(0), true)?.let { Remind.format(it) }
}

/** The status window, like the phone's: folder, last check, upcoming and unanswered reminders, settings. */
class StatusWindow(private val app: App?) {
    val frame = JFrame("HTA Alarms")
    private val col = Look.Column()
    private var last: Engine.Status? = null
    @Volatile var voiceProblem = ""

    init {
        frame.defaultCloseOperation = WindowConstants.HIDE_ON_CLOSE; frame.iconImages = Look.icons(false); frame.setSize(560, 720); frame.setLocationRelativeTo(null)
        frame.contentPane = JScrollPane(col).apply { border = null; viewport.background = Look.BG }
        frame.addComponentListener(object : ComponentAdapter() { override fun componentResized(e: ComponentEvent) { Look.fit(col, frame.width - 30); col.revalidate() } })
    }

    fun open() { last?.let { draw(it) }; frame.isVisible = true; frame.extendedState = JFrame.NORMAL; frame.toFront() }
    fun show(s: Engine.Status) { last = s; if (frame.isVisible) draw(s) }

    fun draw(s: Engine.Status) {
        col.removeAll()
        fun line(t: String, c: Color = Look.TEXT) { col.add(Look.text(t, 14, c)); col.add(Look.gap(2)) }
        fun head(t: String) { col.add(Look.gap(14)); col.add(Look.text(t, 17, bold = true)); col.add(Look.gap(4)) }
        col.add(Look.text("HTA Alarms", 24, bold = true)); line("Pops up and speaks your HTA reminders on this PC, also when HTA is closed. ${version()}", Look.MUTED)
        head("Task folder"); line(s.folder.ifEmpty { "None yet" }); if (s.error.isNotEmpty()) line(s.error, Look.RED)
        if (s.format > io.github.gvd1024.htaalarms.core.Config.KNOWN_FORMAT) line("This folder was updated by a newer HTA (format ${s.format}). Reminders still ring, but the task files aren't changed. Update HTA Alarms.", Look.RED)
        line("Last check: ${Look.nice(s.lastCheck)}" + if (s.ok) " (${s.tasks} tasks)" else "")
        if (voiceProblem.isNotEmpty()) line(voiceProblem, Look.RED)
        col.add(Look.gap(8)); col.add(Look.grid(listOf(Look.button("Check now") { app?.checkNow() }, Look.button("Test alarm in 1 min") { app?.testAlarm(); note("A test reminder pops up in about a minute.") }, Look.button("Settings…") { settings() }, Look.button("Unanswered popup", enabled = s.popups.isNotEmpty()) { app?.openPopups() })))
        if (s.unanswered.isNotEmpty()) { head("Not answered"); for (r in s.unanswered) row(r, Look.WARN) }
        head("Upcoming"); if (s.upcoming.isEmpty()) line("None. Set them in HTA (Remind, in a task's editor).", Look.MUTED); for (r in s.upcoming.take(50)) row(r, Look.MUTED)
        head("Good to know"); line("• It rings only while this PC is on and HTA Alarms runs (see the tray icon). What came due during sleep rings on waking, marked late; more than a day old is only listed here.\n• Changes made on the phone arrive when OneDrive has synced them to this PC.\n• Done on a repeating task, or one with open subtasks or checklist lines, opens it in HTA: finish it there.\n• Closing this window leaves HTA Alarms running. Quit is in the tray icon's menu.", Look.MUTED)
        Look.fit(col, frame.width - 30); col.revalidate(); col.repaint()
    }
    private fun version() = System.getProperty("hta.version")?.let { "v$it" } ?: ""
    private fun note(s: String) = javax.swing.JOptionPane.showMessageDialog(frame, s, "HTA Alarms", javax.swing.JOptionPane.PLAIN_MESSAGE)

    private fun row(r: Engine.Upcoming, c: Color) {
        val b = Look.text(r.text, 15, bold = true); val sub = Look.text(listOfNotNull((if (r.snoozed) "snoozed to " else "") + Look.nice(r.at), if (r.text != r.title) r.title else null, if (r.silent) "silent" else null, if (r.repeats) "repeats" else null).joinToString(" · "), 13, c)
        for (x in listOf(b, sub)) { x.cursor = Cursor.getPredefinedCursor(Cursor.HAND_CURSOR); x.toolTipText = "Done, dismiss, snooze…"; x.addMouseListener(object : java.awt.event.MouseAdapter() { override fun mouseClicked(e: java.awt.event.MouseEvent) = menu(r, e) }); col.add(x) }
        col.add(Look.gap(8))
    }
    private fun menu(r: Engine.Upcoming, e: java.awt.event.MouseEvent) {
        val m = javax.swing.JPopupMenu(); fun item(l: String, fn: () -> Unit) = m.add(javax.swing.JMenuItem(l).apply { font = Look.font(14); addActionListener { fn() } })
        item("Done") { app?.done(r.key) }; item("Dismiss") { app?.answer(r.key, "dismiss") }; item("Snooze 10 min") { app?.answer(r.key, "10m") }; item("Snooze 1 hour") { app?.answer(r.key, "1h") }; item("Tomorrow") { app?.answer(r.key, "tomorrow") }
        item("Snooze until…") { Pick.time(frame)?.let { app?.answer(r.key, "at", it) } }; item("Reschedule…") { Pick.dateTime(frame, r.entry)?.let { app?.answer(r.key, "at", it) } }
        m.show(e.component, e.x, e.y)
    }

    private fun settings() {
        val d = JDialog(frame, "Settings", true); val c = Look.Column()
        fun field(v: String) = JTextField(v).apply { font = Look.font(14); alignmentX = 0f; maximumSize = Dimension(Int.MAX_VALUE, preferredSize.height) }
        val folder = field(app?.folder ?: ""); val url = field(app?.htaUrl ?: ""); val err = Look.text(" ", 13, Look.RED); val auto = Windows.startsWithWindows()
        c.add(Look.text("Task folder on this PC (for OneDrive: the synced folder, e.g. C:\\Users\\you\\OneDrive\\HTA-Data)", 13, Look.MUTED)); c.add(folder)
        c.add(Look.gap(6)); c.add(Look.grid(listOf(Look.button("Choose…") { val fc = JFileChooser(folder.text.ifEmpty { System.getProperty("user.home") }); fc.fileSelectionMode = JFileChooser.DIRECTORIES_ONLY; if (fc.showOpenDialog(d) == JFileChooser.APPROVE_OPTION) folder.text = fc.selectedFile.path }, JPanel(FlowLayout()).apply { isOpaque = false })))
        c.add(Look.gap(12)); c.add(Look.text("HTA's address (opened for a Done that HTA has to finish; empty = the normal one)", 13, Look.MUTED)); c.add(url)
        val box = JCheckBox("Start with Windows", auto == true).apply { isOpaque = false; foreground = Look.TEXT; font = Look.font(14); isEnabled = auto != null; alignmentX = 0f }
        c.add(Look.gap(10)); c.add(box); c.add(Look.gap(8)); c.add(err)
        c.add(Look.grid(listOf(Look.button("Cancel") { d.dispose() }, Look.button("Save", primary = true) {
            app?.configure(folder.text, url.text) { e -> if (e.isNotEmpty()) err.text = e else { if (auto != null && box.isSelected != auto && !Windows.setStartWithWindows(box.isSelected)) err.text = "Windows didn't allow changing “Start with Windows”." else d.dispose() } } })))
        d.contentPane = c; d.pack(); d.setSize(560, Look.fit(c, 560) + 60); d.setLocationRelativeTo(frame); d.isVisible = true
    }
}

/** `--screenshots <folder>`: the two windows drawn with made-up tasks, for a look at them (also proves the packaged app starts). */
object Screenshots {
    fun make(out: Path) = SwingUtilities.invokeAndWait {
        Files.createDirectories(out); val now = System.currentTimeMillis()
        val q = listOf(Engine.Popup("a", "Take the bread out of the oven ✓ 🍞 日本", "Bake bread", Remind.format(LocalDateTime.now()), false, Waiting(now)), Engine.Popup("b", "Water plants", "Water plants", Remind.format(LocalDateTime.now().minusHours(3)), true, Waiting(now, late = true, muted = true)))
        val p = PopupWindow(null); p.show(q, false); p.frame.addNotify(); p.place(); save(p.frame, out.resolve("popup.png"))
        val s = StatusWindow(null); s.frame.addNotify()
        s.draw(Engine.Status("C:\\Users\\you\\Tasks", true, "", now, 6, 42, listOf(Engine.Upcoming("c", "Call the vet", "Dog's check-up", Remind.format(LocalDateTime.now().plusDays(1)), now + 86_400_000, false, false, false)), listOf(Engine.Upcoming("b", "Water plants", "Water plants", Remind.format(LocalDateTime.now()), now - 10_000_000, false, false, true)), q)); save(s.frame, out.resolve("status.png"))
    }
    private fun save(f: JFrame, file: Path) {
        f.validate(); val c = f.contentPane; val img = BufferedImage(c.width * 2, c.height * 2, BufferedImage.TYPE_INT_RGB); val g = img.createGraphics(); g.scale(2.0, 2.0); c.printAll(g); g.dispose(); ImageIO.write(img, "png", file.toFile())
    }
}
