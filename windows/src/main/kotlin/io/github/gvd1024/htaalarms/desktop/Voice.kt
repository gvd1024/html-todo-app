package io.github.gvd1024.htaalarms.desktop

import java.util.Base64
import java.util.concurrent.TimeUnit

/**
 * The Windows voice, through PowerShell's System.Speech (part of Windows). The script is fixed; the text goes in through
 * standard input as Base64, so nothing in a task can be run as a command. [say] blocks until it's spoken or stopped.
 */
class Voice {
    @Volatile private var process: Process? = null
    @Volatile var problem: String = ""; private set

    fun say(texts: List<String>): Boolean {
        val script = "\$ErrorActionPreference='Stop'; Add-Type -AssemblyName System.Speech; \$v=New-Object System.Speech.Synthesis.SpeechSynthesizer; \$v.SetOutputToDefaultAudioDevice(); " +
            "while((\$l=[Console]::In.ReadLine()) -ne \$null){ \$v.Speak([Text.Encoding]::UTF8.GetString([Convert]::FromBase64String(\$l))) }"
        try {
            val p = ProcessBuilder(System.getenv("SystemRoot")?.let { "$it\\System32\\WindowsPowerShell\\v1.0\\powershell.exe" } ?: "powershell", "-NoProfile", "-NonInteractive", "-Command", script).redirectErrorStream(true).start()
            process = p
            p.outputStream.bufferedWriter(Charsets.US_ASCII).use { w -> texts.forEach { w.write(Base64.getEncoder().encodeToString(it.take(600).toByteArray())); w.newLine() } }
            val out = p.inputStream.bufferedReader().readText()
            if (!p.waitFor(5, TimeUnit.SECONDS)) p.destroyForcibly()
            if (process !== p) return true                                            // stopped on purpose
            problem = if (p.exitValue() == 0) "" else "The Windows voice didn't work: " + out.lines().firstOrNull { it.isNotBlank() }.orEmpty().take(160)
        } catch (e: Exception) { if (process != null) problem = "The Windows voice didn't start: ${e.message}" } finally { process = null }
        return problem.isEmpty()
    }

    fun stop() { val p = process; process = null; p?.destroyForcibly() }
}
