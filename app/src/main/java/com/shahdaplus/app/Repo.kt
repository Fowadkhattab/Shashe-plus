package com.shahdaplus.app

import android.content.Context
import java.io.File
import java.net.HttpURLConnection
import java.net.URL

object Repo {
    data class Ch(val cat: String, val name: String, val url: String, val logo: String)

    private const val BASE = "https://iptv-org.github.io/iptv/"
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
        val connection = URL(url).openConnection() as HttpURLConnection
        connection.connectTimeout = 15000
        connection.readTimeout = 30000
        connection.setRequestProperty("User-Agent", "Mozilla/5.0 ShashePlus")
        connection.inputStream.bufferedReader().use { it.readText() }
    } catch (_: Exception) {
        null
    }

    fun parse(text: String, category: String): List<Ch> {
        val result = ArrayList<Ch>()
        var info: String? = null
        for (raw in text.lineSequence()) {
            val line = raw.trim()
            if (line.startsWith("#EXTINF")) {
                info = line
            } else if (line.isNotEmpty() && !line.startsWith("#") && info != null) {
                if (!BLOCK.containsMatchIn(info + " " + line)) {
                    val name = info.substringAfterLast(",").trim().replace("\\t", " ")
                    val logo = Regex("tvg-logo=\"([^\"]*)\"").find(info)?.groupValues?.get(1) ?: ""
                    if (name.isNotEmpty() && (line.startsWith("https://") || line.startsWith("http://"))) {
                        result.add(Ch(category, name, line, logo))
                    }
                }
                info = null
            }
        }
        return result
    }

    private fun dataFile(context: Context) = File(context.filesDir, "shashe_channels.tsv")

    fun load(context: Context): List<Ch> {
        val file = dataFile(context)
        if (!file.exists()) return emptyList()
        return file.readLines().mapNotNull { row ->
            val parts = row.split("\\t", limit = 4)
            if (parts.size >= 4) Ch(parts[0], parts[1], parts[2], parts.drop(3).joinToString("\\t")) else null
        }
    }

    fun refresh(context: Context): List<String> {
        val oldUrls = load(context).map { it.url }.toSet()
        val unique = LinkedHashMap<String, Ch>()
        for ((category, sourceUrl) in SOURCES) {
            val content = fetch(sourceUrl) ?: continue
            for (channel in parse(content, category)) unique.putIfAbsent(channel.url, channel)
        }
        if (unique.isEmpty()) return emptyList()
        dataFile(context).writeText(
            unique.values.joinToString("\\n") { listOf(it.cat, it.name, it.url, it.logo).joinToString("\\t") }
        )
        if (oldUrls.isEmpty()) return emptyList()
        return unique.values.filter { it.url !in oldUrls }.map { it.name }.take(30)
    }
}
