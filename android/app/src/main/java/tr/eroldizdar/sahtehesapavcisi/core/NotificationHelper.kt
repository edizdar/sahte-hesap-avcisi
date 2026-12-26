package tr.eroldizdar.sahtehesapavcisi.core

import android.Manifest
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.media.RingtoneManager
import android.os.Build
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat
import tr.eroldizdar.sahtehesapavcisi.model.DetectedAccount
import tr.eroldizdar.sahtehesapavcisi.ui.MainActivity
import java.util.Locale

object NotificationHelper {
    private const val CHANNEL_ID = "sahte_hesap_alerts"
    private const val CHANNEL_NAME = "Sahte Hesap Uyarıları"

    fun ensureChannel(context: Context) {
        val manager = context.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
        if (manager.getNotificationChannel(CHANNEL_ID) == null) {
            val channel = NotificationChannel(
                CHANNEL_ID,
                CHANNEL_NAME,
                NotificationManager.IMPORTANCE_HIGH
            ).apply {
                description = "Yeni taklit veya şüpheli hesap bulunduğunda anlık uyarı verir."
                enableVibration(true)
            }
            manager.createNotificationChannel(channel)
        }
    }

    fun hasNotificationPermission(context: Context): Boolean {
        return if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            ContextCompat.checkSelfPermission(
                context,
                Manifest.permission.POST_NOTIFICATIONS
            ) == PackageManager.PERMISSION_GRANTED
        } else {
            true
        }
    }

    fun canNotify(context: Context): Boolean {
        if (!hasNotificationPermission(context)) return false
        return NotificationManagerCompat.from(context).areNotificationsEnabled()
    }

    fun show(context: Context, title: String, message: String, id: Int = 1001): Boolean {
        ensureChannel(context)
        if (!canNotify(context)) return false

        val intent = Intent(context, MainActivity::class.java).apply {
            flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP
        }
        val pi = PendingIntent.getActivity(
            context,
            0,
            intent,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        )

        val soundUri = RingtoneManager.getDefaultUri(RingtoneManager.TYPE_NOTIFICATION)
        val notification = NotificationCompat.Builder(context, CHANNEL_ID)
            .setSmallIcon(android.R.drawable.ic_dialog_alert)
            .setContentTitle(title)
            .setContentText(message)
            .setStyle(NotificationCompat.BigTextStyle().bigText(message))
            .setPriority(NotificationCompat.PRIORITY_HIGH)
            .setSound(soundUri)
            .setAutoCancel(true)
            .setContentIntent(pi)
            .build()

        return try {
            NotificationManagerCompat.from(context).notify(id, notification)
            true
        } catch (_: SecurityException) {
            false
        }
    }

    fun notifyNewAccounts(context: Context, accounts: List<DetectedAccount>): Boolean {
        if (accounts.isEmpty()) return false
        val preview = accounts.take(3).joinToString(", ") {
            val handle = if (it.username.lowercase(Locale.ROOT).startsWith("profile.php")) {
                it.username
            } else {
                "@${it.username}"
            }
            "[${it.platform}] $handle"
        }
        val extra = if (accounts.size > 3) " (+${accounts.size - 3} daha)" else ""
        return show(
            context,
            "Sahte Hesap Avcısı: ${accounts.size} Yeni Şüpheli!",
            "$preview$extra\nDetayları görmek için dokunun.",
            id = 2001
        )
    }

    fun sendTest(context: Context): Boolean {
        return show(
            context,
            "Sahte Hesap Avcısı Test Bildirimi",
            "Android bildirimleri aktif. Yeni şüpheli hesap bulunduğunda burada uyarı alacaksınız.",
            id = 1000
        )
    }
}
