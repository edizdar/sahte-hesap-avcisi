package tr.eroldizdar.sahtehesapavcisi.model

object AccountStatus {
    const val NEW = "NEW"
    const val SUSPICIOUS = "SUSPICIOUS"
    const val IGNORED_INNOCENT = "IGNORED_INNOCENT"
    const val WHITELISTED = "WHITELISTED"
    const val REPORTED = "REPORTED"
    const val TAKEN_DOWN = "TAKEN_DOWN"

    fun displayLabel(status: String): String = when (status) {
        NEW -> "Yeni İnceleme"
        SUSPICIOUS -> "Şüpheli / Taklit"
        IGNORED_INNOCENT -> "İsim Benzerliği (Masum)"
        WHITELISTED -> "Bana Ait (Orijinal)"
        REPORTED -> "Şikayet Edildi"
        TAKEN_DOWN -> "Kapatıldı"
        else -> status
    }
}

data class DetectedAccount(
    val key: String,
    val platform: String,
    val username: String,
    val url: String,
    val displayName: String = "",
    val bio: String = "",
    val firstDetectedAt: String = "",
    val lastSeenAt: String = "",
    val lastScanId: String? = null,
    val status: String = AccountStatus.NEW,
    val userMarked: Boolean = false,
    val source: String = "direct_scan",
    val notes: String = ""
)

data class ScannerConfig(
    val fullNames: List<String> = emptyList(),
    val baseHandles: List<String> = emptyList(),
    val contextKeywords: List<String> = emptyList(),
    val legitimateUrls: List<String> = emptyList(),
    val googleAlertsRssUrls: List<String> = emptyList(),
    val enableInstagram: Boolean = true,
    val enableFacebook: Boolean = true,
    val enableTikTok: Boolean = true,
    val autoEveningScan: Boolean = true,
    val depth: String = "standard"
)
