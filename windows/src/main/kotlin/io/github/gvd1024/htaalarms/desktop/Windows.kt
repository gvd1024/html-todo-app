package io.github.gvd1024.htaalarms.desktop

import java.awt.Desktop
import java.net.URI
import java.nio.file.Files
import java.nio.file.Path
import java.util.concurrent.TimeUnit

/** The few things that are Windows' own: start at sign-in (this user only, no admin rights), and opening HTA. */
object Windows {
    val isWindows = System.getProperty("os.name").startsWith("Windows")
    private const val RUN = "HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run"
    private const val NAME = "HTA Alarms"

    /** The program's .exe (set by jpackage's launcher); null when run from the jar. */
    val exe: String? get() = System.getProperty("jpackage.app-path")

    private fun reg(vararg args: String): Pair<Int, String> {
        val p = ProcessBuilder("reg", *args).redirectErrorStream(true).start()
        val out = p.inputStream.bufferedReader().readText(); p.waitFor(10, TimeUnit.SECONDS); return p.exitValue() to out
    }

    /** null = can't be told or set here. */
    fun startsWithWindows(): Boolean? = if (!isWindows || exe == null) null else try { reg("query", RUN, "/v", NAME).let { it.first == 0 && it.second.contains(exe!!, ignoreCase = true) } } catch (e: Exception) { null }

    /** Java doesn't escape quotes inside an argument on Windows, hence the \\" (checked in the Actions run). */
    fun setStartWithWindows(on: Boolean): Boolean = try {
        (if (on) reg("add", RUN, "/v", NAME, "/t", "REG_SZ", "/d", "\\\"${exe!!}\\\" --tray", "/f") else reg("delete", RUN, "/v", NAME, "/f")).first == 0
    } catch (e: Exception) { false }

    /**
     * Opens one task in HTA; the link only opens it. A web address goes to Windows, which gives it to the installed HTA when
     * that one takes links, else to the default browser. A local file: Windows drops the part after #, so the browser is
     * started itself (Edge or Chrome: the ones that can open a local folder).
     */
    fun openTask(htaUrl: String, taskId: String): Boolean {
        if (!Regex("[A-Za-z0-9_-]{1,80}").matches(taskId)) return false
        val url = "$htaUrl#task=$taskId"
        return try {
            if (!htaUrl.startsWith("file:")) { Desktop.getDesktop().browse(URI(url)); true }
            else {
                val browser = listOf("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA").mapNotNull { System.getenv(it) }
                    .flatMap { listOf(Path.of(it, "Google", "Chrome", "Application", "chrome.exe"), Path.of(it, "Microsoft", "Edge", "Application", "msedge.exe")) }.firstOrNull { Files.exists(it) } ?: return false
                ProcessBuilder(browser.toString(), url).start(); true
            }
        } catch (e: Exception) { false }
    }
}
