package com.shahdaplus.app

import android.app.Activity
import android.os.Bundle
import android.webkit.WebChromeClient
import android.webkit.CookieManager
import android.webkit.WebView
import android.webkit.WebViewClient

class MainActivity : Activity() {
    private lateinit var web: WebView

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        val html = assets.open("index.html").bufferedReader(Charsets.UTF_8).use { it.readText() }

        web = WebView(this)
        web.settings.javaScriptEnabled = true
        web.settings.domStorageEnabled = true
        web.settings.mediaPlaybackRequiresUserGesture = true
        web.settings.javaScriptCanOpenWindowsAutomatically = true
        web.settings.setSupportMultipleWindows(false)
        CookieManager.getInstance().setAcceptCookie(true)
        CookieManager.getInstance().setAcceptThirdPartyCookies(web, true)
        web.settings.allowFileAccess = false
        web.settings.allowContentAccess = false
        web.webViewClient = object : WebViewClient() {
            // Keep Shahid, YouTube and their sign-in pages inside the app WebView.
            override fun shouldOverrideUrlLoading(view: WebView, url: String): Boolean = false
        }
        web.webChromeClient = WebChromeClient()
        setContentView(web)

        // Give the bundled page an HTTPS origin so the public Archive.org JSON APIs
        // can be requested without enabling the unsafe file-URL access settings.
        web.loadDataWithBaseURL(
            "https://archive.org/",
            html,
            "text/html",
            "UTF-8",
            null
        )
    }

    @Suppress("DEPRECATION")
    override fun onBackPressed() {
        if (::web.isInitialized && web.canGoBack()) {
            web.goBack()
        } else {
            super.onBackPressed()
        }
    }

    override fun onDestroy() {
        if (::web.isInitialized) web.destroy()
        super.onDestroy()
    }
}
