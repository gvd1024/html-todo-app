package io.github.gvd1024.htaalarms.core

import org.json.JSONObject

/** Reading Microsoft Graph's driveItem JSON (org.json: part of Android, a plain jar in the JVM tests). */
object GraphJson {
    data class DeltaPage(val items: List<DeltaState.Item>, val nextLink: String?, val deltaLink: String?)

    fun item(o: JSONObject) = DeltaState.Item(
        id = o.getString("id"),
        name = o.optString("name", "").ifEmpty { null },
        parentId = o.optJSONObject("parentReference")?.optString("id", "")?.ifEmpty { null },
        isFolder = o.has("folder"),
        deleted = o.has("deleted"),
        eTag = o.optString("eTag", ""),
        cTag = o.optString("cTag", "").ifEmpty { o.optString("eTag", "") },
    )

    /** The task folder itself, looked up by its id (R3-8): its path from the top of OneDrive now, or null when it was deleted. */
    fun rootPath(o: JSONObject): String? {
        if (o.has("deleted") || !o.has("folder")) return null
        val parent = java.net.URLDecoder.decode((o.optJSONObject("parentReference")?.optString("path", "") ?: "").replace("+", "%2B"), "UTF-8")
        return (parent.substringAfter("root:", "").trim('/') + "/" + o.getString("name")).trim('/')
    }

    fun deltaPage(json: String): DeltaPage {
        val o = JSONObject(json)
        val arr = o.optJSONArray("value")
        val items = (0 until (arr?.length() ?: 0)).map { item(arr!!.getJSONObject(it)) }
        return DeltaPage(items, o.optString("@odata.nextLink", "").ifEmpty { null }, o.optString("@odata.deltaLink", "").ifEmpty { null })
    }
}
