package com.shahdaplus.app

import android.content.Context
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import java.util.Locale

/**
 * M3U repository shared by the automatic library and the in-app player.
 * The source list mirrors the public playlists configured in Tv-plus.
 */
object Repo {
    data class Ch(val cat: String, val name: String, val url: String, val logo: String)

    private const val BASE = "https://iptv-org.github.io/iptv/"

    // Automatic source catalog imported from Fowadkhattab/Tv-plus.
    val SOURCES = listOf(
        "عربي" to BASE + "languages/ara.m3u",
        "عربي" to BASE + "countries/sy.m3u",
        "أفلام" to BASE + "categories/movies.m3u",
        "مسلسلات" to BASE + "categories/series.m3u",
        "عالمي" to BASE + "categories/news.m3u",
        "عالمي" to BASE + "categories/entertainment.m3u",
        "عالمي" to BASE + "categories/sports.m3u",
        "عالمي" to BASE + "categories/documentary.m3u",
        "عالمي" to BASE + "categories/music.m3u",
        "عالمي" to BASE + "categories/kids.m3u"
    )

    private val BLOCK = Regex(
        "kurd|كورد|كردي|rudaw|kurdsat|iran|persian|farsi|ایران|فارسی|\\.ir\\b|press ?tv|irib|ifilm|manoto|gem tv|payam",
        RegexOption.IGNORE_CASE
    )

    private fun fetch(url: String): String? = try {
        val connection = (URL(url).openConnection() as HttpURLConnection).apply {
            connectTimeout = 15000
            readTimeout = 30000
            instanceFollowRedirects = true
            setRequestProperty("User-Agent", "Mozilla/5.0 ShashePlus")
            setRequestProperty("Accept", "audio/x-mpegurl, application/vnd.apple.mpegurl, text/plain, */*")
        }
        try {
            if (connection.responseCode !in 200..299) return null
            connection.inputStream.bufferedReader(Charsets.UTF_8).use { it.readText() }
        } finally {
            connection.disconnect()
        }
    } catch (_: Exception) {
        null
    }

    private fun attribute(line: String, key: String): String {
        val match = Regex("""(?:^|\s)${Regex.escape(key)}=(?:"([^"]*)"|'([^']*)'|([^\s,]*))""", RegexOption.IGNORE_CASE)
            .find(line) ?: return ""
        return match.groupValues.drop(1).firstOrNull { it.isNotEmpty() }.orEmpty()
    }

    private fun classify(fallback: String, group: String): String {
        val value = group.lowercase(Locale.ROOT)
        return when {
            listOf("movie", "movies", "film", "cinema", "أفلام", "فيلم").any { value.contains(it) } -> "أفلام"
            listOf("series", "serial", "drama", "مسلسل", "مسلسلات", "دراما").any { value.contains(it) } -> "مسلسلات"
            // IPTV-org movie/series category playlists contain live TV channels, not VOD files.
            group.isBlank() && fallback == "أفلام" -> "قنوات أفلام"
            group.isBlank() && fallback == "مسلسلات" -> "قنوات مسلسلات"
            else -> fallback
        }
    }

    /** Parse standard M3U/M3U8 EXTINF records, including VLC/Kodi/TiviMate metadata. */
    fun parse(text: String, fallbackCategory: String): List<Ch> {
        val result = ArrayList<Ch>()
        var info: String? = null
        var explicitGroup = ""

        for (raw in text.removePrefix("\uFEFF").lineSequence()) {
            val line = raw.trim()
            when {
                line.startsWith("#EXTINF", ignoreCase = true) -> {
                    info = line
                    explicitGroup = ""
                }
                line.startsWith("#EXTGRP:", ignoreCase = true) -> {
                    explicitGroup = line.substringAfter(':').trim()
                }
                line.isEmpty() || line.startsWith("#") -> Unit
                info != null -> {
                    if ((line.startsWith("https://", true) || line.startsWith("http://", true)) &&
                        !BLOCK.containsMatchIn(info + " " + line)
                    ) {
                        val metadataGroup = attribute(info.orEmpty(), "group-title").ifBlank { explicitGroup }
                        val category = classify(fallbackCategory, metadataGroup)
                        val name = attribute(info.orEmpty(), "tvg-name")
                            .ifBlank { info.orEmpty().substringAfter(',', "").trim() }
                            .ifBlank { "بث مباشر" }
                            .replace("\t", " ")
                        val logo = attribute(info.orEmpty(), "tvg-logo")
                        result.add(Ch(category, name, line, logo))
                    }
                    info = null
                    explicitGroup = ""
                }
            }
        }
        return result
    }

    private fun dataFile(context: Context) = File(context.filesDir, "shashe_channels.tsv")

    fun load(context: Context): List<Ch> {
        val file = dataFile(context)
        if (!file.exists()) return emptyList()
        return file.readLines().mapNotNull { row ->
            val parts = row.split("\t", limit = 4)
            if (parts.size >= 4) Ch(parts[0], parts[1], parts[2], parts[3]) else null
        }
    }

    fun refresh(context: Context): List<String> {
        val oldUrls = load(context).map { it.url }.toSet()
        val unique = LinkedHashMap<String, Ch>()
        for ((category, sourceUrl) in SOURCES) {
            val content = fetch(sourceUrl) ?: continue
            for (channel in parse(content, category)) unique.putIfAbsent(channel.url, channel)
        }
        // Never erase a previously working library when every source is temporarily offline.
        if (unique.isEmpty()) return emptyList()

        dataFile(context).writeText(
            unique.values.joinToString("\n") {
                listOf(it.cat, it.name.replace("\t", " "), it.url, it.logo.replace("\t", " ")).joinToString("\t")
            }
        )
        if (oldUrls.isEmpty()) return emptyList()
        return unique.values.filter { it.url !in oldUrls && (it.cat == "أفلام" || it.cat == "مسلسلات") }
            .map { it.name }.take(30)
    }
}
