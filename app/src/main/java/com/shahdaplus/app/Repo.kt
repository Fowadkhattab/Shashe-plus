package com.shahdaplus.app

import android.content.Context
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import java.util.Locale
import java.util.concurrent.Callable
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit

/**
 * M3U repository shared by the automatic library and the in-app player.
 * The source list mirrors the public playlists configured in Tv-plus.
 */
object Repo {
    data class Ch(val cat: String, val name: String, val url: String, val logo: String, val country: String = "")

    private const val BASE = "https://iptv-org.github.io/iptv/"

    // Public channel playlists: Arabic language, Arab countries and useful global categories.
    private val COUNTRY_SOURCES = listOf(
        "سوريا" to "sy", "مصر" to "eg", "السعودية" to "sa", "الإمارات" to "ae",
        "لبنان" to "lb", "الأردن" to "jo", "العراق" to "iq", "فلسطين" to "ps",
        "قطر" to "qa", "الكويت" to "kw", "البحرين" to "bh", "عُمان" to "om",
        "اليمن" to "ye", "المغرب" to "ma", "الجزائر" to "dz", "تونس" to "tn",
        "ليبيا" to "ly", "السودان" to "sd", "موريتانيا" to "mr", "الصومال" to "so",
        "جيبوتي" to "dj", "جزر القمر" to "km"
    )
    private val SOURCES: List<Pair<String, String>> =
        listOf("القنوات العربية" to BASE + "languages/ara.m3u") +
            // Keep Syrian and Arab country playlists ahead of global feeds in the offline fallback.
            COUNTRY_SOURCES.map { (name, code) -> name to (BASE + "countries/" + code + ".m3u") } +
            listOf(
                "أخبار" to BASE + "categories/news.m3u",
                "رياضة" to BASE + "categories/sports.m3u",
                "أطفال" to BASE + "categories/kids.m3u",
                "وثائقي" to BASE + "categories/documentary.m3u",
                "ترفيه" to BASE + "categories/entertainment.m3u",
                "موسيقى" to BASE + "categories/music.m3u",
                "أفلام" to BASE + "categories/movies.m3u",
                "مسلسلات" to BASE + "categories/series.m3u",
                "قنوات عالمية مجانية — Free-TV" to "https://raw.githubusercontent.com/Free-TV/IPTV/master/playlist.m3u8",
                "تلفزيون إسبانيا والعالم — TDTChannels" to "https://www.tdtchannels.com/lists/tv.m3u",
                "إذاعات — TDTChannels" to "https://www.tdtchannels.com/lists/radio.m3u",
                "الأرجنتين — M3U.CL" to "https://m3u.cl/lista/AR.m3u",
                "بوليفيا — M3U.CL" to "https://m3u.cl/lista/BO.m3u",
                "البرازيل — M3U.CL" to "https://m3u.cl/lista/BR.m3u",
                "تشيلي — M3U.CL" to "https://m3u.cl/lista/CL.m3u",
                "كولومبيا — M3U.CL" to "https://m3u.cl/lista/CO.m3u",
                "كوستاريكا — M3U.CL" to "https://m3u.cl/lista/CR.m3u",
                "جمهورية الدومينيكان — M3U.CL" to "https://m3u.cl/lista/DO.m3u",
                "الإكوادور — M3U.CL" to "https://m3u.cl/lista/EC.m3u",
                "إسبانيا — M3U.CL" to "https://m3u.cl/lista/ES.m3u",
                "أمريكا اللاتينية — M3U.CL" to "https://m3u.cl/lista/LATAM.m3u",
                "المكسيك — M3U.CL" to "https://m3u.cl/lista/MX.m3u",
                "بيرو — M3U.CL" to "https://m3u.cl/lista/PE.m3u",
                "باراغواي — M3U.CL" to "https://m3u.cl/lista/PY.m3u",
                "أوروغواي — M3U.CL" to "https://m3u.cl/lista/UY.m3u",
                "فنزويلا — M3U.CL" to "https://m3u.cl/lista/VE.m3u",
                "القنوات الأكثر مشاهدة — M3U.CL" to "https://m3u.cl/lista/top.m3u",
                "قنوات الموسيقى — M3U.CL" to "https://m3u.cl/lista/musica.m3u",
                "القنوات الدينية — M3U.CL" to "https://m3u.cl/lista/religiosos.m3u"
            )

    private val BLOCK = Regex(
        "kurd|كورد|كردي|rudaw|kurdsat|iran|persian|farsi|ایران|فارسی|\\.ir\\b|press ?tv|irib|ifilm|manoto|gem tv|payam",
        RegexOption.IGNORE_CASE
    )

    private fun fetch(url: String): String? = try {
        val connection = (URL(url).openConnection() as HttpURLConnection).apply {
            connectTimeout = 8000
            readTimeout = 18000
            instanceFollowRedirects = true
            setRequestProperty("User-Agent", "Mozilla/5.0 ShashePlus")
            setRequestProperty("Accept", "audio/x-mpegurl, application/vnd.apple.mpegurl, text/plain, */*")
        }
        try {
            if (connection.responseCode !in 200..299) null
            else connection.inputStream.bufferedReader(Charsets.UTF_8).use { it.readText() }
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

    private fun classify(fallback: String, group: String, url: String, name: String): String {
        val path = url.substringBefore('?').lowercase(Locale.ROOT)
        val value = group.lowercase(Locale.ROOT)
        val videoFile = Regex("""\.(mp4|mkv|avi|mov|m4v|webm)$""").containsMatchIn(path)
        return when {
            Regex("""/series/""").containsMatchIn(path) -> "مسلسلات"
            Regex("""/movie/""").containsMatchIn(path) -> "أفلام"
            videoFile && (listOf("series", "مسلسل").any { value.contains(it) } ||
                Regex("""(?i)(s\d{1,2}e\d{1,2}|\d{1,2}x\d{1,2}|الحلقة\s*\d+)""").containsMatchIn(name)) -> "مسلسلات"
            videoFile && listOf("vod", "video on demand", "حسب الطلب", "movie", "film", "أفلام", "فيلم").any { value.contains(it) } -> "أفلام"
            fallback == "القنوات العربية" -> "قنوات عربية"
            fallback == "أفلام" || fallback == "مسلسلات" -> "قنوات $fallback"
            else -> "قنوات $fallback"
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
                        val name = attribute(info.orEmpty(), "tvg-name")
                            .ifBlank { info.orEmpty().substringAfter(',', "").trim() }
                            .ifBlank { "بث مباشر" }
                            .replace("\t", " ")
                        val category = classify(fallbackCategory, metadataGroup, line, name)
                        val logo = attribute(info.orEmpty(), "tvg-logo")
                        val country = COUNTRY_SOURCES.firstOrNull { it.first == fallbackCategory }?.second.orEmpty()
                        result.add(Ch(category, name, line, logo, country))
                    }
                    info = null
                    explicitGroup = ""
                }
            }
        }
        return result
    }

    private fun dataFile(context: Context) = File(context.filesDir, "shashe_channels.tsv")

    @Synchronized
    fun load(context: Context): List<Ch> {
        val file = dataFile(context)
        if (!file.exists()) return emptyList()
        return try {
            file.readLines().mapNotNull { row ->
                // The cache stores five TSV columns: category, name, URL, logo and country.
                val parts = row.split("\t", limit = 5)
                if (parts.size >= 4 && (parts[2].startsWith("https://") || parts[2].startsWith("http://"))) {
                    Ch(parts[0], parts[1], parts[2], parts[3], parts.getOrNull(4).orEmpty())
                } else null
            }
        } catch (_: Exception) {
            emptyList()
        }
    }

    private fun writeCache(context: Context, channels: List<Ch>) {
        val target = dataFile(context)
        val temp = File(context.filesDir, "shashe_channels.tsv.tmp")
        temp.writeText(
            channels.joinToString("\n") {
                listOf(it.cat, it.name.replace("\\t", " "), it.url, it.logo.replace("\\t", " "), it.country.replace("\\t", " "))
                    .joinToString("\t")
            },
            Charsets.UTF_8
        )
        if (!temp.renameTo(target)) {
            target.writeText(temp.readText(Charsets.UTF_8), Charsets.UTF_8)
            temp.delete()
        }
    }

    private const val REMOTE_CATALOG =
        "https://raw.githubusercontent.com/Fowadkhattab/Shashe-plus/main/catalog/live-channels.json"

    private fun fetchRemoteCatalog(context: Context): List<Ch> {
        val body = try {
            val connection = (URL(REMOTE_CATALOG).openConnection() as HttpURLConnection).apply {
                connectTimeout = 10000
                readTimeout = 20000
                instanceFollowRedirects = true
                setRequestProperty("User-Agent", "ShashePlus/1.0")
                setRequestProperty("Accept", "application/json")
            }
            try {
                if (connection.responseCode !in 200..299) throw IllegalStateException("Remote channel catalogue unavailable")
                connection.inputStream.bufferedReader(Charsets.UTF_8).use { it.readText() }
            } finally {
                connection.disconnect()
            }
        } catch (_: Exception) {
            // The catalogue is bundled into the APK, so first launch also works offline
            // and is not dependent on GitHub being reachable from the user's network.
            try {
                context.assets.open("live-channels.json").bufferedReader(Charsets.UTF_8).use { it.readText() }
            } catch (_: Exception) {
                return emptyList()
            }
        }

        return try {
            val items = org.json.JSONObject(body).optJSONArray("items") ?: return emptyList()
            val result = ArrayList<Ch>()
            for (i in 0 until items.length()) {
                val item = items.optJSONObject(i) ?: continue
                val url = item.optString("url")
                if (!url.startsWith("https://") && !url.startsWith("http://")) continue
                val name = item.optString("name").ifBlank { "بث مباشر" }
                val group = item.optString("group").ifBlank { "قنوات متنوعة" }
                val logo = item.optString("logo")
                val tvgId = item.optString("tvgId")
                val sourceName = item.optString("source")
                val tvgCountry = tvgId.substringAfterLast('.', "").substringBefore('@')
                    .takeIf { it.length in 2..3 }.orEmpty()
                val sourceCountry = COUNTRY_SOURCES.firstOrNull { (countryName, _) ->
                    sourceName.contains(countryName, ignoreCase = true)
                }?.second.orEmpty()
                val country = item.optString("country").ifBlank { tvgCountry }.ifBlank { sourceCountry }
                result.add(Ch("قنوات مباشرة • $group", name, url, logo, country))
            }
            result
        } catch (_: Exception) {
            emptyList()
        }
    }

    @Synchronized
    fun refresh(context: Context): List<String> {
        val oldUrls = load(context).map { it.url }.toSet()

        // Prefer the server-generated catalogue. The phone only downloads the compact result;
        // source collection, parsing and de-duplication run in GitHub Actions in the background.
        val remote = fetchRemoteCatalog(context).distinctBy { it.url }.take(10000)
        if (remote.isNotEmpty()) {
            writeCache(context, remote)
            if (oldUrls.isEmpty()) return emptyList()
            return remote.filter { it.url !in oldUrls }.map { it.name }.take(30)
        }

        // Temporary fallback keeps the current library usable if the cloud collector is unavailable.
        val unique = LinkedHashMap<String, Ch>()
        val executor = Executors.newFixedThreadPool(6)
        try {
            val tasks = SOURCES.map { (category, sourceUrl) ->
                Callable { fetch(sourceUrl)?.let { parse(it, category) } ?: emptyList() }
            }
            val futures = executor.invokeAll(tasks, 30, TimeUnit.SECONDS)
            for (future in futures) {
                try {
                    for (channel in future.get()) {
                        if (unique.size < 3000) unique.putIfAbsent(channel.url, channel)
                    }
                } catch (_: Exception) {
                    // One unavailable playlist must not block the other sources.
                }
            }
        } catch (_: Exception) {
            // Keep the last working cache if the source network is temporarily unavailable.
        } finally {
            executor.shutdownNow()
        }
        if (unique.isEmpty()) return emptyList()
        writeCache(context, unique.values.toList())
        if (oldUrls.isEmpty()) return emptyList()
        return unique.values.filter { it.url !in oldUrls }.map { it.name }.take(30)
    }
}
