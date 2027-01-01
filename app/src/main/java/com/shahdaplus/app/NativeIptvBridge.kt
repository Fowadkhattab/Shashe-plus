package com.shahdaplus.app

import android.content.Intent
import android.webkit.JavascriptInterface
import android.webkit.WebView
import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.net.InetAddress

class NativeIptvBridge(
    private val activity: MainActivity,
    private val webView: WebView
) {
    @JavascriptInterface
    fun refresh() {
        Thread {
            // Publish cached data immediately, then publish the refreshed cache.
            // Send small chunks: a single 5,000-channel evaluateJavascript payload can
            // exceed WebView/Binder transaction limits and leave the channel screen empty.
            publishChannels(Repo.load(activity))
            Repo.refresh(activity)
            publishChannels(Repo.load(activity))
        }.start()
    }

    private fun publishChannels(channels: List<Repo.Ch>) {
        val chunkSize = 250
        if (channels.isEmpty()) {
            activity.runOnUiThread {
                webView.evaluateJavascript(
                    "window.onNativeIptvSources && window.onNativeIptvSources([], false, true);",
                    null
                )
            }
            return
        }

        channels.chunked(chunkSize).forEachIndexed { index, batch ->
            val payload = JSONArray()
            batch.forEach { channel ->
                val kind = when (channel.cat) {
                    "أفلام" -> "movie"
                    "مسلسلات" -> "series"
                    else -> "live"
                }
                payload.put(
                    JSONObject()
                        .put("name", channel.name)
                        .put("group", channel.cat)
                        .put("country", channel.country)
                        .put("url", channel.url)
                        .put("logo", channel.logo)
                        .put("kind", kind)
                        .put("source", "native")
                )
            }
            val append = index > 0
            val complete = index == channels.chunked(chunkSize).lastIndex
            activity.runOnUiThread {
                webView.evaluateJavascript(
                    "window.onNativeIptvSources && window.onNativeIptvSources($payload, $append, $complete);",
                    null
                )
            }
        }
    }

    @JavascriptInterface
    fun getCachedVodCatalog(): String {
        return try {
            val cached = java.io.File(activity.filesDir, "shashe_vod_catalog.json")
            if (cached.isFile && cached.length() in 1..(25L * 1024L * 1024L)) {
                cached.readText(Charsets.UTF_8)
            } else {
                ""
            }
        } catch (_: Exception) {
            ""
        }
    }

    @JavascriptInterface
    fun fetchM3u(url: String, requestId: String) {
        Thread {
            var connection: HttpURLConnection? = null
            try {
                require(url.startsWith("https://", true) || url.startsWith("http://", true)) {
                    "يجب أن يبدأ الرابط بـ HTTP أو HTTPS."
                }
                connection = (URL(url).openConnection() as HttpURLConnection).apply {
                    connectTimeout = 15000
                    readTimeout = 20000
                    instanceFollowRedirects = true
                    requestMethod = "GET"
                    setRequestProperty("Accept", "audio/x-mpegurl, application/vnd.apple.mpegurl, text/plain, */*")
                    setRequestProperty("User-Agent", "ShashePlus/1.0")
                }
                val code = connection.responseCode
                if (code !in 200..299) error("فشل تحميل القائمة (HTTP $code).")
                val output = java.io.ByteArrayOutputStream()
                connection.inputStream.use { input ->
                    val buffer = ByteArray(8192)
                    var total = 0
                    while (true) {
                        val count = input.read(buffer)
                        if (count < 0) break
                        total += count
                        if (total > 4 * 1024 * 1024) error("حجم القائمة أكبر من 4 ميغابايت.")
                        output.write(buffer, 0, count)
                    }
                }
                val content = output.toString(Charsets.UTF_8.name()).removePrefix("\uFEFF")
                activity.runOnUiThread {
                    val js = "window.onNativeM3uLoaded && window.onNativeM3uLoaded(${JSONObject.quote(requestId)}, ${JSONObject.quote(content)}, null);"
                    webView.evaluateJavascript(js, null)
                }
            } catch (e: Exception) {
                val message = e.message ?: "تعذر تحميل قائمة M3U."
                activity.runOnUiThread {
                    val js = "window.onNativeM3uLoaded && window.onNativeM3uLoaded(${JSONObject.quote(requestId)}, null, ${JSONObject.quote(message)});"
                    webView.evaluateJavascript(js, null)
                }
            } finally {
                connection?.disconnect()
            }
        }.start()
    }

    @JavascriptInterface
    fun xtreamRequest(host: String, username: String, password: String, paramsJson: String, requestId: String) {
        Thread {
            var connection: HttpURLConnection? = null
            try {
                val base = URL(host)
                require(base.protocol.equals("https", true) || base.protocol.equals("http", true)) {
                    "عنوان خادم Xtream يجب أن يستخدم HTTP أو HTTPS."
                }
                require(base.userInfo == null && base.host.isNotBlank()) {
                    "عنوان خادم Xtream غير صالح."
                }
                val params = JSONObject(paramsJson)
                val query = ArrayList<String>()
                query.add("username=" + java.net.URLEncoder.encode(username, "UTF-8"))
                query.add("password=" + java.net.URLEncoder.encode(password, "UTF-8"))
                val keys = params.keys()
                while (keys.hasNext()) {
                    val key = keys.next()
                    val value = params.opt(key)
                    if (value != null && value != JSONObject.NULL) {
                        query.add(java.net.URLEncoder.encode(key, "UTF-8") + "=" +
                            java.net.URLEncoder.encode(value.toString(), "UTF-8"))
                    }
                }
                val path = base.path.trimEnd('/') + "/player_api.php"
                val endpoint = URL(base.protocol + "://" + base.authority + path + "?" + query.joinToString("&"))
                connection = (endpoint.openConnection() as HttpURLConnection).apply {
                    connectTimeout = 15000
                    readTimeout = 20000
                    instanceFollowRedirects = false
                    requestMethod = "GET"
                    setRequestProperty("Accept", "application/json")
                    setRequestProperty("User-Agent", "ShashePlus/1.0")
                }
                val code = connection.responseCode
                if (code !in 200..299) error("رفض خادم Xtream الطلب (HTTP $code).")
                val output = java.io.ByteArrayOutputStream()
                connection.inputStream.use { input ->
                    val buffer = ByteArray(8192)
                    var total = 0
                    while (true) {
                        val count = input.read(buffer)
                        if (count < 0) break
                        total += count
                        if (total > 8 * 1024 * 1024) error("استجابة Xtream أكبر من الحد المسموح.")
                        output.write(buffer, 0, count)
                    }
                }
                val content = output.toString(Charsets.UTF_8.name()).removePrefix("\uFEFF")
                val parsed = org.json.JSONTokener(content).nextValue()
                require(parsed is JSONObject || parsed is JSONArray) { "استجابة Xtream غير صالحة." }
                activity.runOnUiThread {
                    val js = "window.onNativeXtreamLoaded && window.onNativeXtreamLoaded(" +
                        "${JSONObject.quote(requestId)}, ${JSONObject.quote(content)}, null);"
                    webView.evaluateJavascript(js, null)
                }
            } catch (e: Exception) {
                val message = e.message ?: "تعذر الاتصال بخادم Xtream."
                activity.runOnUiThread {
                    val js = "window.onNativeXtreamLoaded && window.onNativeXtreamLoaded(" +
                        "${JSONObject.quote(requestId)}, null, ${JSONObject.quote(message)});"
                    webView.evaluateJavascript(js, null)
                }
            } finally {
                connection?.disconnect()
            }
        }.start()
    }

    @JavascriptInterface
    fun stalkerRequest(endpoint: String, mac: String, token: String, paramsJson: String, requestId: String) {
        Thread {
            var connection: HttpURLConnection? = null
            try {
                require(endpoint.startsWith("https://", true) || endpoint.startsWith("http://", true)) {
                    "رابط بوابة Stalker يجب أن يستخدم HTTP أو HTTPS."
                }
                require(Regex("^(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}$").matches(mac)) {
                    "صيغة MAC غير صحيحة."
                }
                val params = JSONObject(paramsJson)
                val query = ArrayList<String>()
                val keys = params.keys()
                while (keys.hasNext()) {
                    val key = keys.next()
                    val value = params.opt(key)
                    if (value != null && value != JSONObject.NULL) {
                        query.add(java.net.URLEncoder.encode(key, "UTF-8") + "=" +
                            java.net.URLEncoder.encode(value.toString(), "UTF-8"))
                    }
                }
                val separator = if (endpoint.contains("?")) "&" else "?"
                val requestUrl = URL(endpoint + separator + query.joinToString("&"))
                connection = (requestUrl.openConnection() as HttpURLConnection).apply {
                    connectTimeout = 15000
                    readTimeout = 25000
                    instanceFollowRedirects = true
                    requestMethod = "GET"
                    setRequestProperty("Accept", "application/json, text/plain, */*")
                    setRequestProperty("User-Agent", "Mozilla/5.0 (QtEmbedded; U; Linux; C) AppleWebKit/533.3 MAG254 stbapp")
                    setRequestProperty("X-User-Agent", "Model: MAG254; Link: Ethernet")
                    setRequestProperty("Cookie", "mac=" + mac + "; stb_lang=ara; timezone=Asia%2FDamascus")
                    setRequestProperty("Referer", endpoint.substringBeforeLast("/") + "/c/")
                    if (token.isNotBlank()) setRequestProperty("Authorization", "Bearer " + token)
                }
                val code = connection.responseCode
                val stream = if (code in 200..299) connection.inputStream else connection.errorStream
                val output = java.io.ByteArrayOutputStream()
                stream?.use { input ->
                    val buffer = ByteArray(8192)
                    var total = 0
                    while (true) {
                        val count = input.read(buffer)
                        if (count < 0) break
                        total += count
                        if (total > 8 * 1024 * 1024) error("استجابة بوابة Stalker أكبر من الحد المسموح.")
                        output.write(buffer, 0, count)
                    }
                }
                val content = output.toString(Charsets.UTF_8.name()).removePrefix("\uFEFF")
                if (code !in 200..299) error("رفضت بوابة Stalker الطلب (HTTP " + code + ").")
                val parsed = org.json.JSONTokener(content).nextValue()
                require(parsed is JSONObject || parsed is JSONArray) { "استجابة بوابة Stalker ليست JSON صالحاً." }
                activity.runOnUiThread {
                    val js = "window.onNativeStalkerLoaded && window.onNativeStalkerLoaded(" +
                        "${JSONObject.quote(requestId)}, ${JSONObject.quote(content)}, null);"
                    webView.evaluateJavascript(js, null)
                }
            } catch (e: Exception) {
                val message = e.message ?: "تعذر الاتصال ببوابة Stalker."
                activity.runOnUiThread {
                    val js = "window.onNativeStalkerLoaded && window.onNativeStalkerLoaded(" +
                        "${JSONObject.quote(requestId)}, null, ${JSONObject.quote(message)});"
                    webView.evaluateJavascript(js, null)
                }
            } finally {
                connection?.disconnect()
            }
        }.start()
    }

    @JavascriptInterface
    fun getCachedNuvioCatalog(): String = NuvioAddonRepository.readCache(activity)

    @JavascriptInterface
    fun fetchAddonJson(url: String, requestId: String) {
        Thread {
            var connection: HttpURLConnection? = null
            try {
                val parsed = URL(url)
                val host = parsed.host.lowercase()
                require(parsed.protocol.equals("https", true) && parsed.userInfo == null && host.isNotBlank()) {
                    "Addon manifests and resources must use HTTPS."
                }
                require(host != "localhost" && !host.endsWith(".local")) {
                    "Private and local addon hosts are not allowed."
                }
                val addresses = InetAddress.getAllByName(host)
                require(addresses.isNotEmpty() && addresses.all { address ->
                    val bytes = address.address
                    val ipv6UniqueLocal = bytes.size == 16 && (bytes[0].toInt() and 0xfe) == 0xfc
                    !address.isAnyLocalAddress && !address.isLoopbackAddress &&
                        !address.isLinkLocalAddress && !address.isSiteLocalAddress &&
                        !address.isMulticastAddress && !ipv6UniqueLocal
                }) { "Private and local addon hosts are not allowed." }
                connection = (parsed.openConnection() as HttpURLConnection).apply {
                    connectTimeout = 12000
                    readTimeout = 20000
                    instanceFollowRedirects = false
                    requestMethod = "GET"
                    setRequestProperty("Accept", "application/json, application/*+json")
                    setRequestProperty("User-Agent", "ShashePlus/1.0")
                }
                val code = connection.responseCode
                require(code in 200..299) { "Addon request failed (HTTP $code)." }
                val contentType = connection.contentType.orEmpty().substringBefore(";").trim().lowercase()
                require(contentType.isBlank() || contentType == "application/json" ||
                    contentType == "text/json" || contentType.endsWith("+json")) {
                    "Addon endpoint did not return JSON."
                }
                val output = java.io.ByteArrayOutputStream()
                connection.inputStream.use { input ->
                    val buffer = ByteArray(8192)
                    var total = 0
                    while (true) {
                        val count = input.read(buffer)
                        if (count < 0) break
                        total += count
                        require(total <= 4 * 1024 * 1024) { "Addon JSON exceeds the 4 MB limit." }
                        output.write(buffer, 0, count)
                    }
                }
                val content = output.toString(Charsets.UTF_8.name()).removePrefix("\uFEFF")
                val parsedJson = org.json.JSONTokener(content).nextValue()
                require(parsedJson is JSONObject || parsedJson is JSONArray) { "Addon response is not a JSON object or array." }
                activity.runOnUiThread {
                    webView.evaluateJavascript(
                        "window.onNativeAddonJsonLoaded && window.onNativeAddonJsonLoaded(" +
                            "${JSONObject.quote(requestId)}, ${JSONObject.quote(content)}, null);",
                        null
                    )
                }
            } catch (e: Exception) {
                val message = e.message ?: "Unable to retrieve add-on JSON."
                activity.runOnUiThread {
                    webView.evaluateJavascript(
                        "window.onNativeAddonJsonLoaded && window.onNativeAddonJsonLoaded(" +
                            "${JSONObject.quote(requestId)}, null, ${JSONObject.quote(message)});",
                        null
                    )
                }
            } finally {
                connection?.disconnect()
            }
        }.start()
    }

    @JavascriptInterface
    fun openMovizlandSearch(query: String) {
        val safeQuery = query.trim().take(180)
        if (safeQuery.isBlank()) return
        activity.runOnUiThread {
            try {
                activity.startActivity(
                    Intent(activity, MovizlandActivity::class.java)
                        .putExtra("query", safeQuery)
                )
            } catch (_: Exception) {
                webView.evaluateJavascript(
                    "window.onNativeMovizlandError && window.onNativeMovizlandError('تعذر فتح نافذة موفيز لاند.');",
                    null
                )
            }
        }
    }

    @JavascriptInterface
    fun play(url: String, title: String) {
        startPlayer(url, title, "", "")
    }

    @JavascriptInterface
    fun playWithCredit(url: String, title: String, credit: String) {
        startPlayer(url, title, credit, "")
    }

    @JavascriptInterface
    fun playWithSubtitle(url: String, title: String, credit: String, subtitleUrl: String) {
        startPlayer(url, title, credit, subtitleUrl)
    }

    private fun startPlayer(url: String, title: String, credit: String, subtitleUrl: String) {
        val scheme = try { URL(url).protocol.lowercase() } catch (_: Exception) { "" }
        if (scheme != "https" && scheme != "http" && scheme != "rtmp") {
            notifyPlayerLaunchError("رابط القناة غير صالح أو لا يستخدم HTTP/HTTPS.")
            return
        }
        activity.runOnUiThread {
            try {
                activity.startActivity(
                    Intent(activity, PlayerActivity::class.java)
                        .putExtra("url", url)
                        .putExtra("title", title)
                        .putExtra("credit", credit)
                        .putExtra("subtitleUrl", subtitleUrl)
                )
            } catch (_: Exception) {
                notifyPlayerLaunchError("تعذر فتح مشغّل الفيديو. لم يتم إغلاق التطبيق؛ حاول مرة أخرى.")
            }
        }
    }

    private fun notifyPlayerLaunchError(message: String) {
        activity.runOnUiThread {
            webView.evaluateJavascript(
                "window.onNativePlayerLaunchError && window.onNativePlayerLaunchError(" +
                    "${JSONObject.quote(message)});",
                null
            )
        }
    }
}
