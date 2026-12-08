package com.shahdaplus.app

import android.content.Intent
import android.webkit.JavascriptInterface
import android.webkit.WebView
import org.json.JSONArray
import org.json.JSONObject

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
    fun play(url: String, title: String) {
        if (!url.startsWith("https://") && !url.startsWith("http://")) return
        activity.runOnUiThread {
            activity.startActivity(
                Intent(activity, PlayerActivity::class.java)
                    .putExtra("url", url)
                    .putExtra("title", title)
            )
        }
    }
}
