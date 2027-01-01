package com.shahdaplus.app

import android.content.Context
import androidx.work.Constraints
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.ExistingWorkPolicy
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.NetworkType
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.Worker
import androidx.work.WorkerParameters
import java.util.concurrent.TimeUnit
import java.net.HttpURLConnection
import java.net.URL

class UpdateWorker(context: Context, params: WorkerParameters) : Worker(context, params) {
    override fun doWork(): Result {
        return try {
            // Refresh channel lists and VOD independently: a temporary channel-source
            // failure must never prevent the films/episodes catalogue from updating.
            try { Repo.refresh(applicationContext) } catch (_: Exception) { /* VOD refresh remains independent. */ }
            try { refreshVodCatalog(applicationContext) } catch (_: Exception) { /* Add-on refresh must still run. */ }
            try { NuvioAddonRepository.refresh(applicationContext) } catch (_: Exception) { /* Keep the last good add-on cache. */ }
            Result.success()
        } catch (_: Exception) {
            Result.retry()
        }
    }

    companion object {
        private const val VOD_CATALOG_URL =
            "https://raw.githubusercontent.com/Fowadkhattab/Shashe-plus/main/catalog/vod-catalog.json"

        // A one-time network-constrained refresh is queued whenever the app is opened.
        fun refreshNow(context: Context) {
            val request = OneTimeWorkRequestBuilder<UpdateWorker>()
                .setConstraints(
                    Constraints.Builder()
                        .setRequiredNetworkType(NetworkType.CONNECTED)
                        .build()
                )
                .build()
            WorkManager.getInstance(context).enqueueUniqueWork(
                "shashe_plus_refresh_on_open",
                ExistingWorkPolicy.REPLACE,
                request
            )
        }

        private fun refreshVodCatalog(context: Context) {
            val connection = (URL(VOD_CATALOG_URL).openConnection() as HttpURLConnection).apply {
                connectTimeout = 15000
                readTimeout = 30000
                instanceFollowRedirects = true
                setRequestProperty("User-Agent", "ShashePlus/1.0")
                setRequestProperty("Accept", "application/json")
            }
            try {
                if (connection.responseCode !in 200..299) error("VOD catalogue HTTP ${connection.responseCode}")
                val temp = java.io.File(context.filesDir, "shashe_vod_catalog.json.tmp")
                connection.inputStream.use { input ->
                    temp.outputStream().use { output ->
                        val buffer = ByteArray(16384)
                        var total = 0
                        while (true) {
                            val count = input.read(buffer)
                            if (count < 0) break
                            total += count
                            if (total > 25 * 1024 * 1024) error("VOD catalogue too large")
                            output.write(buffer, 0, count)
                        }
                    }
                }
                val content = temp.readText(Charsets.UTF_8)
                org.json.JSONObject(content) // Validate before replacing the last good cache.
                val target = java.io.File(context.filesDir, "shashe_vod_catalog.json")
                if (!temp.renameTo(target)) {
                    target.writeText(content, Charsets.UTF_8)
                    temp.delete()
                }
            } finally {
                connection.disconnect()
            }
        }

        fun schedule(context: Context) {
            val request = PeriodicWorkRequestBuilder<UpdateWorker>(6, TimeUnit.HOURS)
                .setConstraints(
                    Constraints.Builder()
                        .setRequiredNetworkType(NetworkType.CONNECTED)
                        .build()
                )
                .build()
            WorkManager.getInstance(context).enqueueUniquePeriodicWork(
                "shashe_plus_channel_refresh",
                ExistingPeriodicWorkPolicy.UPDATE,
                request
            )
        }


    }
}
