package com.shahdaplus.app

import android.app.NotificationChannel
import android.app.NotificationManager
import android.content.Context
import android.os.Build
import androidx.work.Constraints
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.NetworkType
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.Worker
import androidx.work.WorkerParameters
import java.util.concurrent.TimeUnit

class UpdateWorker(context: Context, params: WorkerParameters) : Worker(context, params) {
    override fun doWork(): Result {
        val fresh = Repo.refresh(applicationContext)
        if (fresh.isNotEmpty()) notifyNewChannels(applicationContext, fresh)
        return Result.success()
    }

    companion object {
        fun schedule(context: Context) {
            val request = PeriodicWorkRequestBuilder<UpdateWorker>(24, TimeUnit.HOURS)
                .setConstraints(
                    Constraints.Builder()
                        .setRequiredNetworkType(NetworkType.CONNECTED)
                        .build()
                )
                .build()
            WorkManager.getInstance(context).enqueueUniquePeriodicWork(
                "shashe_plus_channel_refresh",
                ExistingPeriodicWorkPolicy.KEEP,
                request
            )
        }

        private fun notifyNewChannels(context: Context, names: List<String>) {
            try {
                val manager = context.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
                if (Build.VERSION.SDK_INT >= 26) {
                    manager.createNotificationChannel(
                        NotificationChannel("shashe_updates", "تحديثات شاشة بلس", NotificationManager.IMPORTANCE_DEFAULT)
                    )
                }
                val notification = android.app.Notification.Builder(context)
                    .apply {
                        if (Build.VERSION.SDK_INT >= 26) setChannelId("shashe_updates")
                        setSmallIcon(android.R.drawable.stat_notify_more)
                        setContentTitle("قنوات جديدة متاحة (${names.size})")
                        setContentText(names.take(3).joinToString("، "))
                    }
                    .build()
                manager.notify(731, notification)
            } catch (_: Exception) {
                // Notifications are optional; refreshing the channel cache remains successful.
            }
        }
    }
}
