package com.shahdaplus.app

import android.app.Activity
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.util.Log
import android.view.View
import android.view.WindowInsets
import android.view.WindowInsetsController
import android.view.WindowManager
import android.widget.LinearLayout
import android.widget.TextView
import androidx.media3.common.C
import androidx.media3.common.MediaItem
import androidx.media3.common.PlaybackException
import androidx.media3.common.Player
import androidx.media3.datasource.DefaultDataSource
import androidx.media3.datasource.DefaultHttpDataSource
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.exoplayer.source.DefaultMediaSourceFactory
import androidx.media3.ui.PlayerView
import androidx.media3.ui.TrackSelectionDialogBuilder

class PlayerActivity : Activity() {
    private var player: ExoPlayer? = null
    private lateinit var messageView: TextView

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        val url = intent.getStringExtra("url").orEmpty()
        val title = intent.getStringExtra("title").orEmpty()
        val credit = intent.getStringExtra("credit").orEmpty()
        val subtitleUrl = intent.getStringExtra("subtitleUrl").orEmpty()
        val isRtmp = url.startsWith("rtmp://", true)
        if (!url.startsWith("https://", true) && !url.startsWith("http://", true) && !isRtmp) {
            finish()
            return
        }
        val layout = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setBackgroundColor(android.graphics.Color.BLACK)
        }
        val playerView = PlayerView(this).apply {
            useController = true
            controllerShowTimeoutMs = 4500
            layoutParams = LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f
            )
        }
        messageView = TextView(this).apply {
            setTextColor(android.graphics.Color.WHITE)
            textSize = 14f
            setPadding(18, 14, 18, 14)
            setBackgroundColor(android.graphics.Color.rgb(24, 24, 24))
            visibility = View.GONE
        }
        layout.addView(playerView)
        val subtitleButton = TextView(this).apply {
            text = "CC  الترجمة"
            setTextColor(android.graphics.Color.WHITE)
            textSize = 14f
            setPadding(18, 12, 18, 12)
            setBackgroundColor(android.graphics.Color.rgb(24, 48, 38))
            visibility = if (subtitleUrl.isNotBlank()) View.VISIBLE else View.GONE
            setOnClickListener {
                player?.let { active ->
                    TrackSelectionDialogBuilder(this@PlayerActivity, "اختيار الترجمة", active, C.TRACK_TYPE_TEXT).build().show()
                }
            }
        }
        layout.addView(subtitleButton)
        if (title.isNotBlank() || credit.isNotBlank()) {
            val info = TextView(this).apply {
                text = listOf(title, credit).filter { it.isNotBlank() }.joinToString("\n")
                setTextColor(android.graphics.Color.LTGRAY)
                textSize = 12f
                setPadding(18, 8, 18, 8)
            }
            layout.addView(info)
        }
        layout.addView(messageView, LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT,
            LinearLayout.LayoutParams.WRAP_CONTENT
        ))
        setContentView(layout)
        hideSystemUi()
        try {
            val httpFactory = DefaultHttpDataSource.Factory()
                .setUserAgent("ShashePlus/1.0 (Android)")
                .setConnectTimeoutMs(20000)
                .setReadTimeoutMs(30000)
                .setAllowCrossProtocolRedirects(true)
            val mediaSourceFactory = if (isRtmp) {
                DefaultMediaSourceFactory(androidx.media3.datasource.rtmp.RtmpDataSource.Factory())
            } else {
                val dataSourceFactory = DefaultDataSource.Factory(this, httpFactory)
                DefaultMediaSourceFactory(dataSourceFactory)
            }
            val exoPlayer = ExoPlayer.Builder(this)
                .setMediaSourceFactory(mediaSourceFactory)
                .build()
            player = exoPlayer
            playerView.player = exoPlayer
            exoPlayer.addListener(object : Player.Listener {
                override fun onPlaybackStateChanged(playbackState: Int) {
                    Log.i("ShashePlayback", "state=$playbackState host=${Uri.parse(url).host.orEmpty()}")
                    if (playbackState == Player.STATE_BUFFERING) {
                        showMessage("جارٍ تحميل البث…")
                    } else if (playbackState == Player.STATE_READY) {
                        messageView.visibility = View.GONE
                    }
                }
                override fun onRenderedFirstFrame() {
                    Log.i("ShashePlayback", "renderedFirstFrame host=${Uri.parse(url).host.orEmpty()}")
                }
                override fun onPlayerError(error: PlaybackException) {
                    Log.e("ShashePlayback", "error=${error.errorCodeName} message=${error.message}", error)
                    showMessage("تعذر تشغيل هذا البث. قد يكون الرابط متوقفاً أو يحتاج بيانات دخول أو صيغة غير مدعومة. ارجع للتطبيق وحاول بمصدر آخر.")
                }
            })
            val uri = Uri.parse(url)
            val lowerPath = (uri.path ?: "").lowercase()
            val mediaItemBuilder = when {
                lowerPath.endsWith(".mpd") -> MediaItem.Builder().setUri(uri)
                    .setMimeType(androidx.media3.common.MimeTypes.APPLICATION_MPD).build()
                lowerPath.endsWith(".ts") -> MediaItem.Builder().setUri(uri)
                    .setMimeType(androidx.media3.common.MimeTypes.VIDEO_MP2T).build()
                lowerPath.endsWith(".m3u8") -> MediaItem.Builder().setUri(uri)
                    .setMimeType(androidx.media3.common.MimeTypes.APPLICATION_M3U8).build()
                else -> MediaItem.fromUri(uri)
            }
            if (subtitleUrl.isNotBlank() && (subtitleUrl.startsWith("https://", true) || subtitleUrl.startsWith("http://", true))) {
                val lowerSubtitle = subtitleUrl.substringBefore("?").lowercase()
                val subtitleMime = if (lowerSubtitle.endsWith(".srt")) androidx.media3.common.MimeTypes.APPLICATION_SUBRIP else androidx.media3.common.MimeTypes.TEXT_VTT
                mediaItemBuilder.setSubtitleConfigurations(listOf(
                    MediaItem.SubtitleConfiguration.Builder(Uri.parse(subtitleUrl))
                        .setMimeType(subtitleMime).setLanguage("ar")
                        .setSelectionFlags(C.SELECTION_FLAG_DEFAULT).build()
                ))
            }
            exoPlayer.setMediaItem(mediaItemBuilder)
            exoPlayer.prepare()
            exoPlayer.playWhenReady = true
        } catch (_: Exception) {
            showMessage("حدث خطأ أثناء فتح مشغّل الفيديو. ارجع للتطبيق وحاول مرة أخرى.")
        }
    }

    private fun showMessage(message: String) {
        if (::messageView.isInitialized) {
            messageView.text = message
            messageView.visibility = View.VISIBLE
        }
    }

    @Suppress("DEPRECATION")
    private fun hideSystemUi() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            window.setDecorFitsSystemWindows(false)
            window.insetsController?.let { controller ->
                controller.hide(WindowInsets.Type.statusBars() or WindowInsets.Type.navigationBars())
                controller.systemBarsBehavior =
                    WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
            }
        } else {
            window.decorView.systemUiVisibility = (
                View.SYSTEM_UI_FLAG_FULLSCREEN
                    or View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                    or View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY
                    or View.SYSTEM_UI_FLAG_LAYOUT_STABLE
                    or View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN
                    or View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION
                )
        }
    }

    override fun onWindowFocusChanged(hasFocus: Boolean) {
        super.onWindowFocusChanged(hasFocus)
        if (hasFocus) hideSystemUi()
    }

    override fun onDestroy() {
        player?.release()
        player = null
        super.onDestroy()
    }
}
