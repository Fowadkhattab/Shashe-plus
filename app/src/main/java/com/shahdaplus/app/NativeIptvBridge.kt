package com.shahdaplus.app

import android.content.Intent
import android.webkit.JavascriptInterface
import android.webkit.WebView
import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL

class NativeIptvBridge(
    private val activity: MainActivity,
    private val webView: WebView
) {
    @JavascriptInterface
    fun refresh() {
        Thread {
            Repo.refresh(activity)
            val payload = JSONArray()
            Repo.load(activity).forEach { channel ->
                val kind = when (channel.cat) {
                    "أفلام" -> "movie"
                    "مسلسلات" -> "series"
                    else -> "live"
                }
                payload.put(
                    JSONObject()
                        .put("name", channel.name)
                        .put("group", channel.cat)
                        .put("url", channel.url)
                        .put("logo", channel.logo)
                        .put("kind", kind)
                        .put("source", "native")
                )
            }
            activity.runOnUiThread {
                webView.evaluateJavascript(
                    "window.onNativeIptvSources && window.onNativeIptvSources($payload);",
                    null
                )
            }
        }.start()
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
    fun play(url: String, title: String) {
        startPlayer(url, title, "")
    }

    @JavascriptInterface
    fun playWithCredit(url: String, title: String, credit: String) {
        startPlayer(url, title, credit)
    }

    private fun startPlayer(url: String, title: String, credit: String) {
        if (!url.startsWith("https://", true) && !url.startsWith("http://", true)) return
        activity.runOnUiThread {
            activity.startActivity(
                Intent(activity, PlayerActivity::class.java)
                    .putExtra("url", url)
                    .putExtra("title", title)
                    .putExtra("credit", credit)
            )
        }
    }
}
