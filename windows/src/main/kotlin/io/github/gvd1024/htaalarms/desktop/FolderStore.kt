package io.github.gvd1024.htaalarms.desktop

import io.github.gvd1024.htaalarms.core.Config
import io.github.gvd1024.htaalarms.core.DeltaState
import io.github.gvd1024.htaalarms.core.FileApi
import io.github.gvd1024.htaalarms.core.Frontmatter
import io.github.gvd1024.htaalarms.core.IndexEntry
import java.io.IOException
import java.nio.ByteBuffer
import java.nio.charset.CharacterCodingException
import java.nio.charset.CodingErrorAction
import java.nio.file.AtomicMoveNotSupportedException
import java.nio.file.Files
import java.nio.file.NoSuchFileException
import java.nio.file.Path
import java.nio.file.StandardCopyOption
import java.security.MessageDigest

/**
 * The task folder on this PC. A file's id is its path in the folder ("Real Todo/b.md"), its version the hash of its bytes.
 * Reading and rewriting existing files is all it does: it never creates, moves or deletes a task file, and never creates
 * the folder. [tempDir] is outside the task folder.
 */
class FolderStore(val root: Path, private val tempDir: Path) : FileApi {
    class FolderMissing(val root: Path) : IOException("The task folder isn't there: $root")

    private fun file(id: String): Path {
        require(id == CONFIG || DeltaState.isTaskPath(id)) { "not a task file: $id" }
        val p = root.resolve(id).normalize()
        require(p.startsWith(root.normalize())) { "outside the folder: $id" }
        return p
    }

    private fun bytes(id: String): ByteArray = try { Files.readAllBytes(file(id)) } catch (e: NoSuchFileException) { if (!Files.isDirectory(root)) throw FolderMissing(root); throw FileApi.NotFound() }

    /** Strict UTF-8 (a BOM stays in the text): a file in another encoding is never written back. */
    private fun text(b: ByteArray): String = try {
        Charsets.UTF_8.newDecoder().onMalformedInput(CodingErrorAction.REPORT).onUnmappableCharacter(CodingErrorAction.REPORT).decode(ByteBuffer.wrap(b)).toString()
    } catch (e: CharacterCodingException) { throw IOException("The file isn't UTF-8 text.") }

    override fun download(itemId: String): Pair<String, String> { val b = bytes(itemId); return text(b) to hash(b) }

    override fun upload(itemId: String, text: String, ifMatch: String): String {
        val target = file(itemId); val out = text.toByteArray(Charsets.UTF_8)
        fun unchanged() { if (hash(bytes(itemId)) != ifMatch) throw FileApi.PreconditionFailed() }
        unchanged()
        Files.createDirectories(tempDir)
        var tmp = Files.createTempFile(tempDir, "write", ".tmp")
        try {
            Files.write(tmp, out)
            unchanged()                                                        // right before replacing it
            try { Files.move(tmp, target, StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING) }
            catch (e: AtomicMoveNotSupportedException) {                       // the folder is on another drive: the temporary file has to be next to the target (HTA ignores names that start with a dot)
                Files.deleteIfExists(tmp); tmp = Files.createTempFile(target.parent, ".~hta-alarms", ".tmp")
                Files.write(tmp, out); unchanged()
                Files.move(tmp, target, StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING)
            }
        } finally { Files.deleteIfExists(tmp) }
        return hash(out)
    }

    data class Scan(val index: Map<String, IndexEntry>, val format: Int, val hasConfig: Boolean, val unreadable: Int)

    /** Every task file, at the top and one folder down. Files whose size and time didn't change since [old] aren't read again. */
    fun scan(old: Map<String, IndexEntry>): Scan {
        if (!Files.isDirectory(root)) throw FolderMissing(root)
        val index = mutableMapOf<String, IndexEntry>(); var bad = 0
        fun add(p: Path, id: String) {
            if (!DeltaState.isTaskPath(id) || !Files.isRegularFile(p)) return
            try {
                val tag = "${Files.getLastModifiedTime(p).toMillis()}-${Files.size(p)}"
                val was = old[id]
                index[id] = if (was != null && was.cTag == tag) was else IndexEntry(id, id, "", tag, Frontmatter.readTask(id, text(Files.readAllBytes(p))))
            } catch (e: Exception) { bad++; old[id]?.let { index[id] = it.copy(cTag = "") } }          // being written, or not text: keep what we knew, look again next time
        }
        list(root).forEach { p ->
            val name = p.fileName.toString()
            if (Files.isDirectory(p)) { if (DeltaState.folderOk(name)) list(p).forEach { add(it, name + "/" + it.fileName) } } else add(p, name)
        }
        val config = try { text(Files.readAllBytes(root.resolve(CONFIG))) } catch (e: IOException) { null }
        return Scan(index, config?.let { Config.format(it) } ?: 0, config != null, bad)
    }

    private fun list(dir: Path): List<Path> = try { Files.newDirectoryStream(dir).use { it.toList() } } catch (e: NoSuchFileException) { emptyList() }

    companion object {
        const val CONFIG = "_todo.json"
        fun hash(b: ByteArray): String = MessageDigest.getInstance("SHA-256").digest(b).joinToString("") { "%02x".format(it) }
    }
}
