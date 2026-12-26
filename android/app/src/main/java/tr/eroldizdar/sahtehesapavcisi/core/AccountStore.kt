package tr.eroldizdar.sahtehesapavcisi.core

import org.json.JSONArray
import org.json.JSONObject
import tr.eroldizdar.sahtehesapavcisi.model.AccountStatus
import tr.eroldizdar.sahtehesapavcisi.model.DetectedAccount
import tr.eroldizdar.sahtehesapavcisi.model.ScannerConfig
import java.io.File
import java.io.FileOutputStream
import java.net.URI
import java.net.URLDecoder
import java.nio.file.AtomicMoveNotSupportedException
import java.nio.file.Files
import java.nio.file.StandardCopyOption
import java.time.Instant
import java.util.Locale

class AccountStore(private val baseDir: File) {
    private val configFile = File(baseDir, "config.json")
    private val dbFile = File(baseDir, "database.json")

    @Volatile
    var config: ScannerConfig = ScannerConfig()
        private set

    @Volatile
    var lastScanId: String? = null
        private set

    private val accounts = LinkedHashMap<String, DetectedAccount>()

    init {
        baseDir.mkdirs()
        // Önce veritabanını yükle; böylece config.json ilk kez oluşturulurken mevcut database.json asla ezilmez
        loadDatabase()
        loadConfig()
    }

    @Synchronized
    fun isLegitimate(url: String): Boolean {
        val canon = canonicalizeUrl(url)
        if (canon.isBlank()) return false
        return config.legitimateUrls.any { legit ->
            val trimmed = legit.trim()
            trimmed.lowercase(Locale.ROOT).startsWith("http") && canonicalizeUrl(trimmed) == canon
        }
    }

    @Synchronized
    fun startScan(scanId: String = Instant.now().toString()): String {
        lastScanId = scanId
        saveDatabase()
        return scanId
    }

    @Synchronized
    fun addOrUpdate(
        platform: String,
        username: String,
        url: String,
        displayName: String = "",
        bio: String = "",
        source: String = "direct_scan",
        scanId: String? = null
    ): Pair<Boolean, DetectedAccount> {
        val cleanPlatform = platform.trim()
        val cleanUser = username.trim('@', '/', ' ')
        val key = "${cleanPlatform.lowercase(Locale.ROOT)}:${cleanUser.lowercase(Locale.ROOT)}"
        val now = Instant.now().toString()
        val isLegit = isLegitimate(url)
        val existing = accounts[key]

        if (existing != null) {
            val updated = existing.copy(
                url = existing.url.ifBlank { url },
                lastSeenAt = now,
                lastScanId = scanId ?: existing.lastScanId,
                displayName = existing.displayName.ifBlank { displayName },
                bio = existing.bio.ifBlank { bio }
            )
            // Kullanıcı tarafından işaretlenen kararlar asla ezilmez
            if (existing.userMarked) {
                accounts[key] = updated
                saveDatabase()
                return false to updated
            }
            if (isLegit && existing.status != AccountStatus.WHITELISTED) {
                val whitelisted = updated.copy(status = AccountStatus.WHITELISTED)
                accounts[key] = whitelisted
                saveDatabase()
                return false to whitelisted
            }
            if (existing.status == AccountStatus.TAKEN_DOWN && !isLegit) {
                val reactivated = updated.copy(
                    status = AccountStatus.NEW,
                    notes = "Daha önce kapatılmış hesap yeniden aktif oldu!"
                )
                accounts[key] = reactivated
                saveDatabase()
                return true to reactivated
            }
            accounts[key] = updated
            saveDatabase()
            return false to updated
        }

        val initialStatus = if (isLegit) AccountStatus.WHITELISTED else AccountStatus.NEW
        val created = DetectedAccount(
            key = key,
            platform = cleanPlatform,
            username = cleanUser,
            url = url,
            displayName = displayName,
            bio = bio,
            firstDetectedAt = now,
            lastSeenAt = now,
            lastScanId = scanId,
            status = initialStatus,
            userMarked = false,
            source = source
        )
        accounts[key] = created
        saveDatabase()
        return (initialStatus != AccountStatus.WHITELISTED) to created
    }

    @Synchronized
    fun updateStatus(
        key: String,
        status: String,
        notes: String = "",
        userMarked: Boolean? = null
    ) {
        val existing = accounts[key] ?: return
        // Kullanıcı kilidi (userMarked = true) yalnızca açık bir kullanıcı işlemiyle (userMarked == true) değiştirilebilir
        if (existing.userMarked && userMarked != true) {
            return
        }
        accounts[key] = existing.copy(
            status = status,
            notes = notes.ifBlank { existing.notes },
            userMarked = userMarked ?: existing.userMarked
        )
        if (userMarked == true && status == AccountStatus.WHITELISTED && existing.url.isNotBlank()) {
            val targetCanon = canonicalizeUrl(existing.url)
            if (targetCanon.isNotBlank()) {
                val exists = config.legitimateUrls.any { canonicalizeUrl(it) == targetCanon }
                if (!exists) {
                    config = config.copy(legitimateUrls = config.legitimateUrls + existing.url)
                    writeConfigFile(config)
                }
            }
        }
        saveDatabase()
    }

    @Synchronized
    fun getAll(): List<DetectedAccount> = accounts.values.toList()

    @Synchronized
    fun saveConfig(newConfig: ScannerConfig) {
        config = newConfig
        for ((k, acc) in accounts) {
            if (isLegitimate(acc.url)) {
                accounts[k] = acc.copy(status = AccountStatus.WHITELISTED)
            } else if (acc.status == AccountStatus.WHITELISTED && !acc.userMarked) {
                accounts[k] = acc.copy(status = AccountStatus.NEW)
            }
        }
        writeConfigFile(newConfig)
        saveDatabase()
    }

    private fun writeConfigFile(cfg: ScannerConfig) {
        val obj = JSONObject().apply {
            put("full_names", JSONArray(cfg.fullNames))
            put("base_handles", JSONArray(cfg.baseHandles))
            put("context_keywords", JSONArray(cfg.contextKeywords))
            put("legitimate_urls", JSONArray(cfg.legitimateUrls))
            put("google_alerts_rss_urls", JSONArray(cfg.googleAlertsRssUrls))
            put("enable_instagram", cfg.enableInstagram)
            put("enable_facebook", cfg.enableFacebook)
            put("enable_tiktok", cfg.enableTikTok)
            put("auto_evening_scan", cfg.autoEveningScan)
            put("depth", cfg.depth)
        }
        atomicWriteText(configFile, obj.toString(2))
    }

    private fun loadConfig() {
        if (!configFile.exists()) {
            config = ScannerConfig()
            writeConfigFile(config)
            return
        }
        try {
            val obj = JSONObject(configFile.readText(Charsets.UTF_8))
            config = ScannerConfig(
                fullNames = obj.optJSONArray("full_names").toStringList(),
                baseHandles = obj.optJSONArray("base_handles").toStringList(),
                contextKeywords = obj.optJSONArray("context_keywords").toStringList(),
                legitimateUrls = obj.optJSONArray("legitimate_urls").toStringList(),
                googleAlertsRssUrls = obj.optJSONArray("google_alerts_rss_urls").toStringList(),
                enableInstagram = obj.optBoolean("enable_instagram", true),
                enableFacebook = obj.optBoolean("enable_facebook", true),
                enableTikTok = obj.optBoolean("enable_tiktok", true),
                autoEveningScan = obj.optBoolean("auto_evening_scan", true),
                depth = obj.optString("depth", "standard").ifBlank { "standard" }
            )
        } catch (_: Exception) {
            config = ScannerConfig()
        }
    }

    private fun loadDatabase() {
        if (!dbFile.exists()) return
        try {
            val obj = JSONObject(dbFile.readText(Charsets.UTF_8))
            lastScanId = obj.optString("last_scan_id").takeIf { it.isNotBlank() && it != "null" }
            val det = obj.optJSONObject("detected_accounts") ?: return
            for (key in det.keys()) {
                val a = det.getJSONObject(key)
                accounts[key] = DetectedAccount(
                    key = key,
                    platform = a.optString("platform"),
                    username = a.optString("username"),
                    url = a.optString("url"),
                    displayName = a.optString("display_name"),
                    bio = a.optString("bio"),
                    firstDetectedAt = a.optString("first_detected_at"),
                    lastSeenAt = a.optString("last_seen_at"),
                    lastScanId = a.optString("last_scan_id").takeIf { it.isNotBlank() && it != "null" },
                    status = a.optString("status", AccountStatus.NEW),
                    userMarked = a.optBoolean("user_marked", false),
                    source = a.optString("source", "direct_scan"),
                    notes = a.optString("notes")
                )
            }
        } catch (_: Exception) {
        }
    }

    private fun saveDatabase() {
        val det = JSONObject()
        for ((k, a) in accounts) {
            det.put(k, JSONObject().apply {
                put("platform", a.platform)
                put("username", a.username)
                put("url", a.url)
                put("display_name", a.displayName)
                put("bio", a.bio)
                put("first_detected_at", a.firstDetectedAt)
                put("last_seen_at", a.lastSeenAt)
                put("last_scan_id", a.lastScanId ?: JSONObject.NULL)
                put("status", a.status)
                put("user_marked", a.userMarked)
                put("source", a.source)
                put("notes", a.notes)
            })
        }
        val root = JSONObject().apply {
            put("last_scan_id", lastScanId ?: JSONObject.NULL)
            put("detected_accounts", det)
        }
        atomicWriteText(dbFile, root.toString(2))
    }

    private fun atomicWriteText(target: File, content: String) {
        val parent = target.parentFile ?: baseDir
        parent.mkdirs()
        val tmp = File(parent, "${target.name}.${Thread.currentThread().id}.${System.nanoTime()}.tmp")
        try {
            FileOutputStream(tmp).use { fos ->
                fos.write(content.toByteArray(Charsets.UTF_8))
                fos.flush()
                try {
                    fos.fd.sync()
                } catch (_: Exception) {
                }
            }
            var lastErr: Exception? = null
            for (attempt in 0 until 3) {
                try {
                    try {
                        Files.move(
                            tmp.toPath(),
                            target.toPath(),
                            StandardCopyOption.REPLACE_EXISTING,
                            StandardCopyOption.ATOMIC_MOVE
                        )
                    } catch (_: AtomicMoveNotSupportedException) {
                        Files.move(
                            tmp.toPath(),
                            target.toPath(),
                            StandardCopyOption.REPLACE_EXISTING
                        )
                    }
                    return
                } catch (e: Exception) {
                    lastErr = e
                    if (attempt < 2) {
                        Thread.sleep(25L)
                    }
                }
            }
            throw lastErr ?: IllegalStateException("Atomic write failed for ${target.name}")
        } catch (e: Exception) {
            tmp.delete()
            throw e
        }
    }

    fun buildEvidenceReportText(list: List<DetectedAccount>): String {
        val sb = StringBuilder()
        sb.appendLine("SAHTE HESAP AVCISI - KANIT DÖKÜMÜ")
        sb.appendLine("Tarih: ${Instant.now()}")
        sb.appendLine("Toplam Kayıt: ${list.size}")
        sb.appendLine("========================================")
        list.forEachIndexed { idx, acc ->
            val handleLabel = if (acc.username.lowercase(Locale.ROOT).startsWith("profile.php")) {
                acc.username
            } else {
                "@${acc.username}"
            }
            sb.appendLine("${idx + 1}. [${acc.platform}] $handleLabel")
            sb.appendLine("   Durum: ${AccountStatus.displayLabel(acc.status)}")
            sb.appendLine("   URL: ${acc.url}")
            sb.appendLine("   Görünen Ad: ${acc.displayName.ifBlank { "-" }}")
            sb.appendLine("   Biyografi: ${acc.bio.replace("\n", " ").ifBlank { "-" }}")
            sb.appendLine("   İlk Tespit: ${acc.firstDetectedAt}")
            sb.appendLine("   Not: ${acc.notes.ifBlank { "-" }}")
            sb.appendLine("----------------------------------------")
        }
        return sb.toString()
    }

    private fun JSONArray?.toStringList(): List<String> {
        if (this == null) return emptyList()
        return (0 until length()).mapNotNull { optString(it).takeIf(String::isNotBlank) }
    }

    companion object {
        private val instances = HashMap<String, AccountStore>()

        fun getInstance(baseDir: File): AccountStore {
            val canonicalKey = try {
                baseDir.canonicalPath
            } catch (_: Exception) {
                baseDir.absolutePath
            }
            return synchronized(instances) {
                instances.getOrPut(canonicalKey) { AccountStore(baseDir) }
            }
        }

        fun extractQueryParam(rawQuery: String?, paramName: String): String? {
            if (rawQuery.isNullOrBlank()) return null
            val targetName = paramName.lowercase(Locale.ROOT)
            for (pair in rawQuery.split('&')) {
                val eqIdx = pair.indexOf('=')
                if (eqIdx <= 0) continue
                val key = pair.substring(0, eqIdx).trim().lowercase(Locale.ROOT)
                if (key == targetName) {
                    val rawVal = pair.substring(eqIdx + 1).trim()
                    if (rawVal.isBlank()) continue
                    val decoded = try {
                        URLDecoder.decode(rawVal, "UTF-8").trim()
                    } catch (_: Exception) {
                        rawVal
                    }
                    if (decoded.isNotBlank()) return decoded
                }
            }
            return null
        }

        fun canonicalizeUrl(raw: String): String {
            return try {
                val trimmed = raw.trim()
                if (trimmed.isBlank()) return ""
                val uri = URI(trimmed)
                val scheme = (uri.scheme ?: "").lowercase(Locale.ROOT)
                if (scheme != "http" && scheme != "https") return ""

                var host = (uri.host ?: "").lowercase(Locale.ROOT)
                if (host.isBlank()) return ""
                if (host.startsWith("www.")) host = host.removePrefix("www.")
                if (host == "fb.com") host = "facebook.com"
                for (prefix in listOf("m.", "mobile.", "mbasic.", "web.")) {
                    if (host.startsWith(prefix)) {
                        val stripped = host.removePrefix(prefix)
                        if (stripped in setOf("instagram.com", "facebook.com", "tiktok.com")) {
                            host = stripped
                            break
                        }
                    }
                }

                val path = (uri.path ?: "").trimEnd('/').lowercase(Locale.ROOT)
                if (host == "facebook.com" && path == "/profile.php") {
                    val idParam = extractQueryParam(uri.rawQuery, "id")?.lowercase(Locale.ROOT)
                    return if (idParam.isNullOrBlank()) "" else "$host/profile.php?id=$idParam"
                }

                "$host$path"
            } catch (_: Exception) {
                ""
            }
        }
    }
}
