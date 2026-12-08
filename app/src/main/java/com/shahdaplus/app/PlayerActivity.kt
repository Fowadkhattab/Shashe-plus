package com.shahdaplus.app

import android.os.Bundle
import android.view.WindowManager
import android.widget.Toast
import androidx.appcompat.app.AppCompatActivity
import androidx.media3.common.MediaItem
import androidx.media3.common.PlaybackException
import androidx.media3.common.Player
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.ui.PlayerView

class PlayerActivity : AppCompatActivity() {
    private var player: ExoPlayer? = null

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        title = intent.getStringExtra("title") ?: "شاشة بلس"
        val playerView = PlayerView(this)
        setContentView(playerView)

        val url = intent.getStringExtra("url").orEmpty()
        if (!url.startsWith("https://") && !url.startsWith("http://")) {
            Toast.makeText(this, "رابط البث غير صالح", Toast.LENGTH_LONG).show()
            finish()
            return
        }

        val exoPlayer = ExoPlayer.Builder(this).build()
        playerView.player = exoPlayer
        exoPlayer.addListener(object : Player.Listener {
            override fun onPlayerError(error: PlaybackException) {
                Toast.makeText(this@PlayerActivity, "تعذر تشغيل البث. تحقق من الرابط أو صلاحية المصدر.", Toast.LENGTH_LONG).show()
            }
        })
        exoPlayer.setMediaItem(MediaItem.fromUri(url))
        exoPlayer.prepare()
        exoPlayer.playWhenReady = true
        player = exoPlayer
    }

    override fun onDestroy() {
        player?.release()
        player = null
        super.onDestroy()
    }
}
