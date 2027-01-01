package com.shahdaplus.app

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.InetAddress
import java.net.URL
import java.net.URLEncoder

/**
 * Background reader for Nuvio/Stremio HTTP catalogs and explicitly approved direct streams.
 * No remote code is executed. Playback hosts and file types are allowlisted.
 */
object NuvioAddonRepository {
    private const val REGISTRY_URL =
        "https://raw.githubusercontent.com/Fowadkhattab/Shashe-plus/feature/nuvio-http-addon-compatibility/catalog/nuvio-addons.json"
    private const val CACHE_FILE = "shashe_nuvio_catalog.json"
    private const val MAX_BYTES = 4 * 1024 * 1024

    fun refresh(context: Context) {
        val registry = fetchJson(REGISTRY_URL)
        val approved = registry.optJSONArray("addons") ?: JSONArray()
        val movies = JSONArray()
        val series = JSONArray()

        for (index in 0 until approved.length().coerceAtMost(10)) {
            val entry = approved.optJSONObject(index) ?: continue
            if (!entry.optBoolean("approved") ||
                !entry.optBoolean("rightsVerified") ||
                !entry.optBoolean("streamingAllowed")
            ) continue

            val manifestUrl = entry.optString("manifestUrl")
            try {
                val manifest = fetchJson(manifestUrl)
                val addonId = manifest.optString("id")
                val addonName = manifest.optString("name")
                if (addonId.isBlank() || addonName.isBlank() ||
                    manifest.optString("version").isBlank()
                ) continue

                val types = manifest.optJSONArray("types") ?: JSONArray()
                val resources = manifest.optJSONArray("resources") ?: JSONArray()
                val catalogs = manifest.optJSONArray("catalogs") ?: JSONArray()

                for (catalogIndex in 0 until catalogs.length()) {
                    val catalog = catalogs.optJSONObject(catalogIndex) ?: continue
                    val kind = catalog.optString("type")
                    val catalogId = catalog.optString("id")
                    if (kind !in listOf("movie", "series") || catalogId.isBlank()) continue
                    if (!supportsCatalog(resources, types, kind)) continue

                    val response = fetchJson(resourceUrl(manifestUrl, "catalog/$kind/${URLEncoder.encode(catalogId, "UTF-8")}.json"))
                    val metas = response.optJSONArray("metas") ?: JSONArray()
                    for (metaIndex in 0 until metas.length()) {
                        val item = metas.optJSONObject(metaIndex) ?: continue
                        val itemId = item.optString("id")
                        val title = item.optString("name")
                        if (itemId.isBlank() || title.isBlank()) continue
                        val itemType = item.optString("type", kind)
                        if (itemType != kind) continue

                        val itemGenres = item.optJSONArray("genres") ?: JSONArray()
                        val normalized = JSONObject()
                            .put("id", "nuvio:$addonId:$itemId")
                            .put("name", title)
                            .put("title", title)
                            .put("kind", kind)
                            .put("poster", item.optString("poster"))
                            .put("logo", item.optString("poster"))
                            .put("backdrop", item.optString("background"))
                            .put("description", item.optString("description"))
                            .put("year", item.optString("releaseInfo"))
                            .put("genres", itemGenres)
                            .put("genre", (0 until itemGenres.length()).joinToString(" • ") { itemGenres.optString(it) })
                            .put("country", item.optString("country"))
                            .put("group", if (kind == "movie") "أفلام" else "مسلسلات")
                            .put("source", "nuvio-catalog")
                            .put("sourceName", addonName)
                            .put("sourceUrl", manifestUrl)
                            .put("catalogOnly", true)
                            .put("playbackVerified", false)
                            .put("addedAt", item.optString("addedAt", item.optString("dateAdded")))
                        if (item.optBoolean("rightsVerified") &&
                            item.optString("licenseUrl").isNotBlank() &&
                            supportsResource(resources, "stream", kind)
                        ) {
                            try {
                                val streamResponse = fetchJson(resourceUrl(manifestUrl, "stream/$kind/${URLEncoder.encode(itemId, "UTF-8")}.json"))
                                val streams = streamResponse.optJSONArray("streams") ?: JSONArray()
                                for (streamIndex in 0 until streams.length()) {
                                    val stream = streams.optJSONObject(streamIndex) ?: continue
                                    val directUrl = stream.optString("url")
                                    if (!isApprovedDirectMediaUrl(directUrl)) continue
                                    normalized.put("source", "archive")
                                        .put("sourceName", addonName)
                                        .put("video", directUrl)
                                        .put("url", directUrl)
                                        .put("license", item.optString("license", "Public Domain Mark 1.0"))
                                        .put("licenseUrl", item.optString("licenseUrl", entry.optString("rightsUrl", "https://archive.org/details/night-of-the-living-dead-1968_202508")))
                                        .put("creator", item.optString("creator", "Internet Archive"))
                                        .put("playbackVerified", true)
                                        .put("catalogOnly", false)
                                    break
                                }
                            } catch (_: Exception) {
                                // Metadata stays visible but never receives a fake play button.
                            }
                        }
                        if (kind == "movie") movies.put(normalized) else series.put(normalized)
                    }
                }
            } catch (_: Exception) {
                // A failed add-on is isolated; other approved add-ons still refresh.
            }
        }

        val output = JSONObject()
            .put("movies", movies)
            .put("series", series)
            .put("updatedAt", System.currentTimeMillis())
        val temp = java.io.File(context.filesDir, "$CACHE_FILE.tmp")
        temp.writeText(output.toString(), Charsets.UTF_8)
        val target = java.io.File(context.filesDir, CACHE_FILE)
        if (!temp.renameTo(target)) {
            target.writeText(output.toString(), Charsets.UTF_8)
            temp.delete()
        }
    }

    fun readCache(context: Context): String {
        return try {
            val file = java.io.File(context.filesDir, CACHE_FILE)
            if (file.isFile && file.length() in 1..(MAX_BYTES * 4L)) file.readText(Charsets.UTF_8) else ""
        } catch (_: Exception) {
            ""
        }
    }

    private fun supportsResource(resources: JSONArray, resourceName: String, kind: String): Boolean {
        for (index in 0 until resources.length()) {
            val resource = resources.opt(index)
            val name: String
            val types: JSONArray
            if (resource is String) {
                name = resource
                types = JSONArray().put("movie").put("series")
            } else if (resource is JSONObject) {
                name = resource.optString("name")
                types = resource.optJSONArray("types") ?: JSONArray().put("movie").put("series")
            } else continue
            if (name == resourceName) {
                for (typeIndex in 0 until types.length()) {
                    if (types.optString(typeIndex) == kind) return true
                }
            }
        }
        return false
    }

    private fun isApprovedDirectMediaUrl(value: String): Boolean {
        return try {
            val url = URL(value)
            val host = url.host.lowercase()
            url.protocol.equals("https", true) &&
                (host == "archive.org" || host.endsWith(".archive.org")) &&
                url.path.lowercase().endsWith(".mp4") &&
                url.userInfo == null
        } catch (_: Exception) {
            false
        }
    }

    private fun supportsCatalog(resources: JSONArray, manifestTypes: JSONArray, kind: String): Boolean {
        for (index in 0 until resources.length()) {
            val resource = resources.opt(index)
            val name: String
            val types: JSONArray
            if (resource is String) {
                name = resource
                types = manifestTypes
            } else if (resource is JSONObject) {
                name = resource.optString("name")
                types = resource.optJSONArray("types") ?: manifestTypes
            } else continue
            if (name == "catalog") {
                for (typeIndex in 0 until types.length()) {
                    if (types.optString(typeIndex) == kind) return true
                }
            }
        }
        return false
    }

    private fun resourceUrl(manifestUrl: String, path: String): String {
        val manifest = URL(manifestUrl)
        require(manifest.protocol.equals("https", true) && manifest.path.endsWith("/manifest.json"))
        val base = manifestUrl.substringBefore("?").substringBeforeLast("/") + "/"
        val query = manifest.query?.takeIf { it.isNotBlank() }?.let { "?$it" } ?: ""
        val target = URL(base + path + query)
        require(target.protocol == "https" && target.host.equals(manifest.host, true))
        return target.toString()
    }

    private fun fetchJson(value: String): JSONObject {
        val parsed = URL(value)
        val host = parsed.host.lowercase()
        require(parsed.protocol.equals("https", true) && parsed.userInfo == null &&
            host.isNotBlank() && host != "localhost" && !host.endsWith(".local"))
        val addresses = InetAddress.getAllByName(host)
        require(addresses.isNotEmpty() && addresses.all { address ->
            val bytes = address.address
            val ipv6UniqueLocal = bytes.size == 16 && (bytes[0].toInt() and 0xfe) == 0xfc
            !address.isAnyLocalAddress && !address.isLoopbackAddress &&
                !address.isLinkLocalAddress && !address.isSiteLocalAddress &&
                !address.isMulticastAddress && !ipv6UniqueLocal
        })

        val connection = (parsed.openConnection() as HttpURLConnection).apply {
            connectTimeout = 12000
            readTimeout = 20000
            instanceFollowRedirects = false
            requestMethod = "GET"
            setRequestProperty("Accept", "application/json, application/*+json")
            setRequestProperty("User-Agent", "ShashePlus/1.0")
        }
        try {
            require(connection.responseCode in 200..299) { "HTTP ${connection.responseCode}" }
            val contentType = connection.contentType.orEmpty().substringBefore(";").trim().lowercase()
            val githubRawJson = parsed.host.equals("raw.githubusercontent.com", true) &&
                parsed.path.lowercase().endsWith(".json") && contentType == "text/plain"
            require(contentType.isBlank() || contentType == "application/json" ||
                contentType == "text/json" || contentType.endsWith("+json") || githubRawJson)
            val output = java.io.ByteArrayOutputStream()
            connection.inputStream.use { input ->
                val buffer = ByteArray(8192)
                var total = 0
                while (true) {
                    val count = input.read(buffer)
                    if (count < 0) break
                    total += count
                    require(total <= MAX_BYTES) { "JSON response too large" }
                    output.write(buffer, 0, count)
                }
            }
            return JSONObject(output.toString(Charsets.UTF_8.name()).removePrefix("\uFEFF"))
        } finally {
            connection.disconnect()
        }
    }
}
