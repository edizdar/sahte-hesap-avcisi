package tr.eroldizdar.sahtehesapavcisi.ui

import android.Manifest
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.view.View
import android.widget.AdapterView
import android.widget.ArrayAdapter
import android.widget.EditText
import android.widget.ProgressBar
import android.widget.ScrollView
import android.widget.Spinner
import android.widget.TextView
import android.widget.Toast
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.lifecycle.lifecycleScope
import androidx.recyclerview.widget.LinearLayoutManager
import androidx.recyclerview.widget.RecyclerView
import com.google.android.material.bottomnavigation.BottomNavigationView
import com.google.android.material.button.MaterialButton
import com.google.android.material.switchmaterial.SwitchMaterial
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.async
import kotlinx.coroutines.awaitAll
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Semaphore
import kotlinx.coroutines.sync.withPermit
import kotlinx.coroutines.withContext
import tr.eroldizdar.sahtehesapavcisi.BuildConfig
import tr.eroldizdar.sahtehesapavcisi.R
import tr.eroldizdar.sahtehesapavcisi.core.AccountStore
import tr.eroldizdar.sahtehesapavcisi.core.NameMatcher
import tr.eroldizdar.sahtehesapavcisi.core.NotificationHelper
import tr.eroldizdar.sahtehesapavcisi.core.OsintSearcher
import tr.eroldizdar.sahtehesapavcisi.core.PlatformChecker
import tr.eroldizdar.sahtehesapavcisi.core.UsernameGenerator
import tr.eroldizdar.sahtehesapavcisi.model.AccountStatus
import tr.eroldizdar.sahtehesapavcisi.model.DetectedAccount
import tr.eroldizdar.sahtehesapavcisi.worker.EveningScanWorker
import java.util.Locale
import java.util.concurrent.atomic.AtomicInteger

class MainActivity : AppCompatActivity() {

    private lateinit var store: AccountStore
    private lateinit var adapter: AccountsAdapter

    private lateinit var tvAppTitle: TextView
    private lateinit var tvStats: TextView
    private lateinit var tvLog: TextView
    private lateinit var scrollLog: ScrollView
    private lateinit var progressScan: ProgressBar
    private lateinit var btnStartScan: MaterialButton
    private lateinit var btnCleanup: MaterialButton
    private lateinit var spFilter: Spinner
    private lateinit var tvEmptyAccounts: TextView
    private lateinit var bottomNav: BottomNavigationView

    private lateinit var etFullNames: EditText
    private lateinit var etBaseHandles: EditText
    private lateinit var etKeywords: EditText
    private lateinit var etWhitelistUrls: EditText
    private lateinit var etRssUrls: EditText
    private lateinit var swEnableInstagram: SwitchMaterial
    private lateinit var swEnableFacebook: SwitchMaterial
    private lateinit var swEnableTikTok: SwitchMaterial
    private lateinit var spDepth: Spinner

    private var activeJob: Job? = null
    private var pendingTestNotify: Boolean = false

    private val filterOptions = listOf(
        "Son Tarama (Şüpheliler)",
        "Tüm Şüpheliler (Eski + Yeni)",
        "İsim Benzerliği (Masum)",
        "Bana Ait (Beyaz Liste)",
        "Şikayet Edilenler",
        "Kapatılanlar",
        "Tüm Hesaplar"
    )

    private val depthLabels = listOf(
        "Hızlı (quick)",
        "Standart (standard)",
        "Derin (deep)"
    )

    private val depthValues = listOf("quick", "standard", "deep")

    private val requestNotifPerm = registerForActivityResult(
        ActivityResultContracts.RequestPermission()
    ) { granted ->
        if (pendingTestNotify) {
            pendingTestNotify = false
            if (granted) {
                val sent = NotificationHelper.sendTest(this)
                Toast.makeText(
                    this,
                    if (sent) "Test bildirimi gönderildi" else "Bildirimler sistem ayarlarından kapalı.",
                    Toast.LENGTH_SHORT
                ).show()
            } else {
                Toast.makeText(
                    this,
                    "Bildirim izni verilmediği için test bildirimi gönderilemedi.",
                    Toast.LENGTH_LONG
                ).show()
            }
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)

        store = AccountStore.getInstance(filesDir)
        NotificationHelper.ensureChannel(this)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU && !NotificationHelper.hasNotificationPermission(this)) {
            requestNotifPerm.launch(Manifest.permission.POST_NOTIFICATIONS)
        }

        bindViews()
        setupBottomNav()
        setupAccountsList()
        setupTargetsForm()
        setupPhotoLinks()

        EveningScanWorker.schedule(this, store.config.autoEveningScan)

        if (savedInstanceState != null) {
            val savedFilter = savedInstanceState.getInt(KEY_FILTER_POS, 0)
            if (savedFilter in filterOptions.indices) {
                spFilter.setSelection(savedFilter)
            }
            val savedTab = savedInstanceState.getInt(KEY_NAV_TAB, R.id.nav_scan)
            bottomNav.selectedItemId = savedTab
        }

        refreshStatsAndList()
    }

    override fun onResume() {
        super.onResume()
        refreshStatsAndList()
    }

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        outState.putInt(KEY_NAV_TAB, bottomNav.selectedItemId)
        outState.putInt(KEY_FILTER_POS, spFilter.selectedItemPosition)
    }

    override fun onDestroy() {
        activeJob?.cancel()
        activeJob = null
        super.onDestroy()
    }

    private fun bindViews() {
        tvAppTitle = findViewById(R.id.tvAppTitle)
        tvAppTitle.text = "Sahte Hesap Avcısı v${BuildConfig.VERSION_NAME}"
        tvStats = findViewById(R.id.tvStats)
        tvLog = findViewById(R.id.tvLog)
        scrollLog = findViewById(R.id.scrollLog)
        progressScan = findViewById(R.id.progressScan)
        btnStartScan = findViewById(R.id.btnStartScan)
        btnCleanup = findViewById(R.id.btnCleanup)
        spFilter = findViewById(R.id.spFilter)
        tvEmptyAccounts = findViewById(R.id.tvEmptyAccounts)
        bottomNav = findViewById(R.id.bottomNav)

        etFullNames = findViewById(R.id.etFullNames)
        etBaseHandles = findViewById(R.id.etBaseHandles)
        etKeywords = findViewById(R.id.etKeywords)
        etWhitelistUrls = findViewById(R.id.etWhitelistUrls)
        etRssUrls = findViewById(R.id.etRssUrls)
        swEnableInstagram = findViewById(R.id.swEnableInstagram)
        swEnableFacebook = findViewById(R.id.swEnableFacebook)
        swEnableTikTok = findViewById(R.id.swEnableTikTok)
        spDepth = findViewById(R.id.spDepth)

        btnStartScan.setOnClickListener { runFullScan() }
        btnCleanup.setOnClickListener { runCleanupOnly() }
        findViewById<MaterialButton>(R.id.btnTestNotify).setOnClickListener {
            handleTestNotification()
        }

        val swAuto = findViewById<SwitchMaterial>(R.id.swAutoScan)
        swAuto.isChecked = store.config.autoEveningScan
        swAuto.setOnCheckedChangeListener { _, checked ->
            store.saveConfig(store.config.copy(autoEveningScan = checked))
            EveningScanWorker.schedule(this, checked)
            Toast.makeText(
                this,
                if (checked) "Otomatik arka plan taraması açıldı" else "Otomatik tarama kapatıldı",
                Toast.LENGTH_SHORT
            ).show()
        }

        findViewById<MaterialButton>(R.id.btnShareEvidence).setOnClickListener {
            shareEvidence()
        }
    }

    private fun handleTestNotification() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU && !NotificationHelper.hasNotificationPermission(this)) {
            pendingTestNotify = true
            Toast.makeText(this, "Bildirim izni gerekli. Lütfen açılan pencereden onaylayın.", Toast.LENGTH_LONG).show()
            requestNotifPerm.launch(Manifest.permission.POST_NOTIFICATIONS)
            return
        }
        val sent = NotificationHelper.sendTest(this)
        if (sent) {
            Toast.makeText(this, "Test bildirimi gönderildi", Toast.LENGTH_SHORT).show()
        } else {
            Toast.makeText(
                this,
                "Bildirim gönderilemedi: Sistem ayarlarından bildirimleri açın.",
                Toast.LENGTH_LONG
            ).show()
        }
    }

    private fun setupBottomNav() {
        val pageScan = findViewById<View>(R.id.pageScan)
        val pageAccounts = findViewById<View>(R.id.pageAccounts)
        val pageTargets = findViewById<View>(R.id.pageTargets)
        val pagePhoto = findViewById<View>(R.id.pagePhoto)

        bottomNav.setOnItemSelectedListener { item ->
            pageScan.visibility = if (item.itemId == R.id.nav_scan) View.VISIBLE else View.GONE
            pageAccounts.visibility = if (item.itemId == R.id.nav_accounts) View.VISIBLE else View.GONE
            pageTargets.visibility = if (item.itemId == R.id.nav_targets) View.VISIBLE else View.GONE
            pagePhoto.visibility = if (item.itemId == R.id.nav_photo) View.VISIBLE else View.GONE
            if (item.itemId == R.id.nav_accounts) refreshStatsAndList()
            true
        }
    }

    private fun createDarkSpinnerAdapter(items: List<String>): ArrayAdapter<String> {
        return ArrayAdapter(this, R.layout.spinner_item_dark, items).apply {
            setDropDownViewResource(R.layout.spinner_dropdown_item_dark)
        }
    }

    private fun setupAccountsList() {
        val rv = findViewById<RecyclerView>(R.id.rvAccounts)
        rv.layoutManager = LinearLayoutManager(this)
        adapter = AccountsAdapter(
            items = emptyList(),
            onOpen = { openUrl(it.url) },
            onReportForm = { openUrl(reportUrlFor(it.platform)) },
            onStatusChange = { acc, newStatus ->
                store.updateStatus(acc.key, newStatus, userMarked = true)
                refreshStatsAndList()
                if (newStatus == AccountStatus.WHITELISTED) {
                    loadTargetsForm()
                }
                Toast.makeText(
                    this,
                    "${formatHandle(acc.username)} -> ${AccountStatus.displayLabel(newStatus)}",
                    Toast.LENGTH_SHORT
                ).show()
            }
        )
        rv.adapter = adapter

        spFilter.adapter = createDarkSpinnerAdapter(filterOptions)
        spFilter.onItemSelectedListener = object : AdapterView.OnItemSelectedListener {
            override fun onItemSelected(parent: AdapterView<*>?, view: View?, position: Int, id: Long) {
                refreshStatsAndList()
            }
            override fun onNothingSelected(parent: AdapterView<*>?) {}
        }
    }

    private fun setupTargetsForm() {
        spDepth.adapter = createDarkSpinnerAdapter(depthLabels)
        loadTargetsForm()

        findViewById<MaterialButton>(R.id.btnSaveTargets).setOnClickListener {
            val names = etFullNames.text.toString().split(',').map { it.trim() }.filter { it.isNotBlank() }
            val handles = etBaseHandles.text.toString().split(',').map { it.trim().trimStart('@') }.filter { it.isNotBlank() }
            val keywords = etKeywords.text.toString().split(',').map { it.trim() }.filter { it.isNotBlank() }
            val whitelist = etWhitelistUrls.text.toString().split('\n', ',').map { it.trim() }.filter { it.isNotBlank() }
            val rss = etRssUrls.text.toString().split('\n', ',').map { it.trim() }.filter { it.isNotBlank() }
            val enableIg = swEnableInstagram.isChecked
            val enableFb = swEnableFacebook.isChecked
            val enableTt = swEnableTikTok.isChecked
            val depthIdx = spDepth.selectedItemPosition.coerceIn(0, depthValues.lastIndex)
            val depth = depthValues[depthIdx]

            if (handles.isEmpty() && names.isEmpty()) {
                Toast.makeText(this, "En az bir ad soyad veya kullanıcı adı girin", Toast.LENGTH_SHORT).show()
                return@setOnClickListener
            }

            if (!enableIg && !enableFb && !enableTt && rss.isEmpty()) {
                Toast.makeText(this, "En az bir platform seçin veya RSS linki ekleyin", Toast.LENGTH_SHORT).show()
                return@setOnClickListener
            }

            val invalidWhitelist = whitelist.filter { AccountStore.canonicalizeUrl(it).isBlank() }
            if (invalidWhitelist.isNotEmpty()) {
                Toast.makeText(
                    this,
                    "Beyaz listede geçersiz URL var (http/https ile tam profil linki girin)",
                    Toast.LENGTH_LONG
                ).show()
                return@setOnClickListener
            }

            store.saveConfig(
                store.config.copy(
                    fullNames = names,
                    baseHandles = handles,
                    contextKeywords = keywords,
                    legitimateUrls = whitelist,
                    googleAlertsRssUrls = rss,
                    enableInstagram = enableIg,
                    enableFacebook = enableFb,
                    enableTikTok = enableTt,
                    depth = depth
                )
            )
            refreshStatsAndList()
            Toast.makeText(this, "Hedef bilgileri, platformlar ve beyaz liste kaydedildi", Toast.LENGTH_SHORT).show()
        }
    }

    private fun loadTargetsForm() {
        val c = store.config
        etFullNames.setText(c.fullNames.joinToString(", "))
        etBaseHandles.setText(c.baseHandles.joinToString(", "))
        etKeywords.setText(c.contextKeywords.joinToString(", "))
        etWhitelistUrls.setText(c.legitimateUrls.joinToString("\n"))
        etRssUrls.setText(c.googleAlertsRssUrls.joinToString("\n"))
        swEnableInstagram.isChecked = c.enableInstagram
        swEnableFacebook.isChecked = c.enableFacebook
        swEnableTikTok.isChecked = c.enableTikTok
        val idx = depthValues.indexOf(c.depth.lowercase(Locale.ROOT).trim()).takeIf { it >= 0 } ?: 1
        spDepth.setSelection(idx)
    }

    private fun setupPhotoLinks() {
        findViewById<MaterialButton>(R.id.btnFaceCheck).setOnClickListener { openUrl("https://facecheck.id/") }
        findViewById<MaterialButton>(R.id.btnPimEyes).setOnClickListener { openUrl("https://pimeyes.com/") }
        findViewById<MaterialButton>(R.id.btnYandex).setOnClickListener { openUrl("https://yandex.com/images/") }
        findViewById<MaterialButton>(R.id.btnLens).setOnClickListener { openUrl("https://lens.google.com/") }
        findViewById<MaterialButton>(R.id.btnReportIg).setOnClickListener { openUrl(reportUrlFor("Instagram")) }
        findViewById<MaterialButton>(R.id.btnReportFb).setOnClickListener { openUrl(reportUrlFor("Facebook")) }
        findViewById<MaterialButton>(R.id.btnReportTt).setOnClickListener { openUrl(reportUrlFor("TikTok")) }
    }

    private fun currentFilteredAccounts(): List<DetectedAccount> {
        val all = store.getAll()
        val lastScan = store.lastScanId
        val selected = spFilter.selectedItem?.toString() ?: filterOptions.first()
        val filtered = when (selected) {
            "Son Tarama (Şüpheliler)" -> all.filter {
                it.status in setOf(AccountStatus.NEW, AccountStatus.SUSPICIOUS) &&
                    (lastScan == null || it.lastScanId == lastScan)
            }
            "Tüm Şüpheliler (Eski + Yeni)" -> all.filter {
                it.status in setOf(AccountStatus.NEW, AccountStatus.SUSPICIOUS)
            }
            "İsim Benzerliği (Masum)" -> all.filter { it.status == AccountStatus.IGNORED_INNOCENT }
            "Bana Ait (Beyaz Liste)" -> all.filter { it.status == AccountStatus.WHITELISTED }
            "Şikayet Edilenler" -> all.filter { it.status == AccountStatus.REPORTED }
            "Kapatılanlar" -> all.filter { it.status == AccountStatus.TAKEN_DOWN }
            else -> all
        }
        return filtered.sortedByDescending { it.lastSeenAt }
    }

    private fun refreshStatsAndList() {
        if (isFinishing || isDestroyed) return
        val all = store.getAll()
        val susp = all.count { it.status in setOf(AccountStatus.NEW, AccountStatus.SUSPICIOUS) }
        val closed = all.count { it.status == AccountStatus.TAKEN_DOWN }
        tvStats.text = "Kayıtlı: ${all.size} | Şüpheli: $susp | Kapatıldı: $closed"

        val filtered = currentFilteredAccounts()
        adapter.submitList(filtered)
        tvEmptyAccounts.visibility = if (filtered.isEmpty()) View.VISIBLE else View.GONE
    }

    private fun appendLog(line: String) {
        if (isFinishing || isDestroyed) return
        if (tvLog.length() > MAX_LOG_CHARS) {
            val tail = tvLog.text.takeLast(MAX_LOG_CHARS / 2)
            tvLog.text = tail
        }
        tvLog.append("$line\n")
        scrollLog.post {
            if (!isFinishing && !isDestroyed) {
                scrollLog.fullScroll(View.FOCUS_DOWN)
            }
        }
    }

    private fun setBusyUi(busy: Boolean, indeterminate: Boolean = false) {
        if (isFinishing || isDestroyed) return
        btnStartScan.isEnabled = !busy
        btnCleanup.isEnabled = !busy
        progressScan.visibility = if (busy) View.VISIBLE else View.GONE
        progressScan.isIndeterminate = indeterminate
        if (busy && !indeterminate) {
            progressScan.progress = 0
        }
    }

    private fun runCleanupOnly() {
        if (activeJob?.isActive == true) {
            Toast.makeText(this, "Devam eden bir işlem var, lütfen bekleyin.", Toast.LENGTH_SHORT).show()
            return
        }
        setBusyUi(busy = true, indeterminate = true)
        appendLog("[Temizlik] Mevcut şüpheli/raporlu hesaplar kontrol ediliyor...")

        activeJob = lifecycleScope.launch {
            try {
                val checker = PlatformChecker()
                val closed = cleanupClosed(checker)
                appendLog("[Temizlik] Tamamlandı. $closed kapatılmış hesap düşürüldü.")
                refreshStatsAndList()
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                appendLog("[Temizlik Hata] ${e.message ?: "Bilinmeyen hata"}")
            } finally {
                activeJob = null
                setBusyUi(busy = false)
            }
        }
    }

    private suspend fun cleanupClosed(checker: PlatformChecker): Int = coroutineScope {
        val targets = withContext(Dispatchers.IO) {
            store.getAll().filter {
                !it.userMarked && it.status in setOf(AccountStatus.NEW, AccountStatus.SUSPICIOUS, AccountStatus.REPORTED)
            }
        }
        val sem = Semaphore(8)
        val closedCount = AtomicInteger(0)
        targets.map { acc ->
            async(Dispatchers.IO) {
                sem.withPermit {
                    val res = checker.checkByPlatform(acc.platform, acc.username, acc.url)
                    if (res != null && !res.exists && res.confirmedMissing) {
                        store.updateStatus(
                            acc.key,
                            AccountStatus.TAKEN_DOWN,
                            "Hesap kapatılmış (otomatik)",
                            userMarked = false
                        )
                        closedCount.incrementAndGet()
                    }
                }
            }
        }.awaitAll()
        closedCount.get()
    }

    private fun runFullScan() {
        if (activeJob?.isActive == true) {
            Toast.makeText(this, "Tarama zaten devam ediyor.", Toast.LENGTH_SHORT).show()
            return
        }
        val cfg = store.config
        val hasAnyPlatform = cfg.enableInstagram || cfg.enableFacebook || cfg.enableTikTok
        if ((!hasAnyPlatform || (cfg.baseHandles.isEmpty() && cfg.fullNames.isEmpty())) && cfg.googleAlertsRssUrls.isEmpty()) {
            Toast.makeText(this, "Hedefler sekmesinden en az bir hedef ve platform seçin.", Toast.LENGTH_LONG).show()
            return
        }

        setBusyUi(busy = true, indeterminate = false)
        appendLog("=== Yeni tarama başlatıldı ===")

        activeJob = lifecycleScope.launch {
            try {
                val scanId = withContext(Dispatchers.IO) { store.startScan() }
                val checker = PlatformChecker()
                val matcher = NameMatcher(cfg.fullNames, cfg.baseHandles, cfg.contextKeywords)
                val osint = OsintSearcher()
                val newlyFound = mutableListOf<DetectedAccount>()

                val closed = cleanupClosed(checker)
                appendLog("Kapanan hesap kontrolü: $closed hesap kapatıldı işaretlendi.")

                appendLog("1. Aşama: Google Alerts RSS & DuckDuckGo OSINT...")
                val hits = osint.fetchGoogleAlertsRss(cfg.googleAlertsRssUrls) +
                    if (hasAnyPlatform && cfg.fullNames.isNotEmpty()) {
                        osint.searchDuckDuckGo(cfg.fullNames, cfg.enableInstagram, cfg.enableFacebook, cfg.enableTikTok)
                    } else {
                        emptyList()
                    }
                appendLog("OSINT sonuç: ${hits.size}" + if (osint.rateLimited) " (DuckDuckGo hız limiti!)" else "")

                withContext(Dispatchers.IO) {
                    for (h in hits) {
                        val (isNew, acc) = store.addOrUpdate(
                            h.platform, h.username, h.url, h.displayName, h.bio, h.source, scanId
                        )
                        if (isNew && !acc.userMarked) {
                            val (st, reason) = matcher.evaluate(acc.username, acc.displayName, acc.bio)
                            val finalNote = if (acc.notes.isNotBlank()) "${acc.notes} | $reason" else reason
                            store.updateStatus(acc.key, st, finalNote)
                            if (st != AccountStatus.IGNORED_INNOCENT) {
                                synchronized(newlyFound) {
                                    newlyFound.add(acc.copy(status = st, notes = finalNote))
                                }
                            }
                        }
                    }
                }

                if (hasAnyPlatform) {
                    val variations = withContext(Dispatchers.Default) {
                        UsernameGenerator.generate(cfg.baseHandles, cfg.fullNames, cfg.contextKeywords, cfg.depth)
                    }
                    appendLog("2. Aşama: ${variations.size} varyasyon (${cfg.depth}) taranıyor...")
                    val total = variations.size.coerceAtLeast(1)
                    val done = AtomicInteger(0)
                    val sem = Semaphore(8)

                    coroutineScope {
                        variations.chunked(25).forEach { batch ->
                            batch.map { candidate ->
                                async(Dispatchers.IO) {
                                    sem.withPermit {
                                        val checks = buildList {
                                            if (cfg.enableInstagram) add(checker.checkInstagram(candidate))
                                            if (cfg.enableFacebook) add(checker.checkFacebook(candidate))
                                            if (cfg.enableTikTok) add(checker.checkTikTok(candidate))
                                        }
                                        for (res in checks.filter { it.exists }) {
                                            val (isNew, acc) = store.addOrUpdate(
                                                res.platform, res.username, res.url, res.displayName, res.bio, "direct_scan", scanId
                                            )
                                            if (isNew && !acc.userMarked) {
                                                val (st, reason) = matcher.evaluate(acc.username, acc.displayName, acc.bio)
                                                val finalNote = if (acc.notes.isNotBlank()) "${acc.notes} | $reason" else reason
                                                store.updateStatus(acc.key, st, finalNote)
                                                if (st != AccountStatus.IGNORED_INNOCENT) {
                                                    synchronized(newlyFound) {
                                                        newlyFound.add(acc.copy(status = st, notes = finalNote))
                                                    }
                                                    withContext(Dispatchers.Main) {
                                                        appendLog("YENİ ŞÜPHELİ: [${res.platform}] ${formatHandle(res.username)}")
                                                    }
                                                }
                                            }
                                        }
                                        val p = (done.incrementAndGet() * 100) / total
                                        withContext(Dispatchers.Main) {
                                            if (!isFinishing && !isDestroyed) {
                                                progressScan.progress = p
                                            }
                                        }
                                    }
                                }
                            }.awaitAll()
                        }
                    }
                }

                appendLog("=== Tarama bitti. Yeni şüpheli: ${newlyFound.size} ===")
                if (newlyFound.isNotEmpty()) {
                    NotificationHelper.notifyNewAccounts(this@MainActivity, newlyFound)
                }
                refreshStatsAndList()
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                appendLog("[Tarama Hata] ${e.message ?: "Beklenmeyen hata"}")
            } finally {
                activeJob = null
                setBusyUi(busy = false)
            }
        }
    }

    private fun shareEvidence() {
        val list = currentFilteredAccounts()
        if (list.isEmpty()) {
            Toast.makeText(this, "Paylaşılacak hesap yok", Toast.LENGTH_SHORT).show()
            return
        }
        val text = store.buildEvidenceReportText(list)
        val intent = Intent(Intent.ACTION_SEND).apply {
            type = "text/plain"
            putExtra(Intent.EXTRA_SUBJECT, "Sahte Hesap Avcısı - Kanıt Dökümü")
            putExtra(Intent.EXTRA_TEXT, text)
        }
        startActivity(Intent.createChooser(intent, "Kanıt Dökümünü Paylaş"))
    }

    private fun openUrl(url: String) {
        val trimmed = url.trim()
        if (trimmed.isBlank()) {
            Toast.makeText(this, "Geçersiz bağlantı adresi", Toast.LENGTH_SHORT).show()
            return
        }
        val parsed = try {
            Uri.parse(trimmed)
        } catch (_: Exception) {
            null
        }
        val scheme = parsed?.scheme?.lowercase(Locale.ROOT)
        if (parsed == null || (scheme != "http" && scheme != "https") || parsed.host.isNullOrBlank()) {
            Toast.makeText(this, "Geçersiz bağlantı adresi: $trimmed", Toast.LENGTH_SHORT).show()
            return
        }
        try {
            startActivity(Intent(Intent.ACTION_VIEW, parsed))
        } catch (_: Exception) {
            Toast.makeText(this, "Bağlantı açılamadı: $trimmed", Toast.LENGTH_SHORT).show()
        }
    }

    private fun formatHandle(username: String): String =
        if (username.lowercase(Locale.ROOT).startsWith("profile.php")) username else "@$username"

    private fun reportUrlFor(platform: String): String = when (platform.lowercase(Locale.ROOT).trim()) {
        "instagram" -> "https://help.instagram.com/contact/636276399721841"
        "facebook" -> "https://www.facebook.com/help/contact/295309487309948"
        "tiktok" -> "https://www.tiktok.com/legal/report/feedback"
        else -> "https://help.instagram.com/contact/636276399721841"
    }

    companion object {
        private const val KEY_NAV_TAB = "selected_nav_tab"
        private const val KEY_FILTER_POS = "selected_filter_pos"
        private const val MAX_LOG_CHARS = 16_000
    }
}
