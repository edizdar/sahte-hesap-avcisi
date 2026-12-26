package tr.eroldizdar.sahtehesapavcisi

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.async
import kotlinx.coroutines.awaitAll
import kotlinx.coroutines.runBlocking
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertSame
import org.junit.Assert.assertTrue
import org.junit.Test
import tr.eroldizdar.sahtehesapavcisi.core.AccountStore
import tr.eroldizdar.sahtehesapavcisi.core.HttpClientProvider
import tr.eroldizdar.sahtehesapavcisi.core.NameMatcher
import tr.eroldizdar.sahtehesapavcisi.core.OsintSearcher
import tr.eroldizdar.sahtehesapavcisi.core.PlatformChecker
import tr.eroldizdar.sahtehesapavcisi.core.UsernameGenerator
import tr.eroldizdar.sahtehesapavcisi.model.AccountStatus
import java.io.File
import java.nio.file.Files
import java.util.Locale

class CoreEngineTest {

    private inline fun <T> withLocale(locale: Locale, block: () -> T): T {
        val prev = Locale.getDefault()
        Locale.setDefault(locale)
        return try {
            block()
        } finally {
            Locale.setDefault(prev)
        }
    }

    @Test
    fun generatorTransliteratesPreservesUnderscoresStripsAtAndRejectsDoubleDots() {
        withLocale(Locale("tr", "TR")) {
            val list = UsernameGenerator.generate(
                baseHandles = listOf("@aysekaya", "çağla", "İBRAHİM.ISIK"),
                fullNames = listOf("Ayşe Kaya"),
                contextKeywords = listOf("ankara"),
                depth = "standard"
            )
            assertTrue(list.contains("_aysekaya"))
            assertTrue(list.contains("aysekaya_"))
            assertTrue(list.contains("_aysekaya_"))
            assertTrue(list.contains("aysekayaa"))
            assertTrue(list.contains("ayse.kaya.54"))
            assertTrue(list.contains("cagla"))
            assertTrue(list.contains("ibrahim.isik"))
            assertTrue(list.none { it.contains("..") })
            assertTrue(list.all { c -> c.all { it in 'a'..'z' || it in '0'..'9' || it == '.' || it == '_' } })

            val quick = UsernameGenerator.generate(
                baseHandles = listOf("ayilmaz"),
                fullNames = listOf("Ahmet Yılmaz"),
                depth = "quick"
            )
            val deep = UsernameGenerator.generate(
                baseHandles = listOf("ayilmaz"),
                fullNames = listOf("Ahmet Yılmaz"),
                depth = "DEEP"
            )
            assertTrue(deep.size > quick.size)
            assertTrue(deep.contains("ayilmaz_yedek"))
        }
    }

    @Test
    fun turkishLocaleSafetyAcrossStoreMatcherOsintAndPlatformHtml() {
        val trLocale = Locale("tr", "TR")
        val enLocale = Locale.US

        for (loc in listOf(trLocale, enLocale)) {
            withLocale(loc) {
                // 1. AccountStore key & URL canonicalization under tr_TR ("Instagram" must NOT become "ınstagram"!)
                val dir = Files.createTempDirectory("locale_store_test").toFile()
                try {
                    val store = AccountStore(dir)
                    store.saveConfig(
                        store.config.copy(
                            legitimateUrls = listOf(
                                "https://www.instagram.com/ahmetyilmaz06/",
                                "https://www.instagram.com/ayilmaz"
                            )
                        )
                    )
                    val (isNew, acc) = store.addOrUpdate(
                        platform = "Instagram",
                        username = "AYILMAZ_FAKE",
                        url = "HTTPS://WWW.INSTAGRAM.COM/AYILMAZ_FAKE/",
                        scanId = "scan-tr"
                    )
                    assertTrue(isNew)
                    assertEquals("instagram:ayilmaz_fake", acc.key)

                    val (_, ttAcc) = store.addOrUpdate(
                        platform = "TikTok",
                        username = "IG_TIKTOK_TEST",
                        url = "https://www.tiktok.com/@IG_TIKTOK_TEST"
                    )
                    assertEquals("tiktok:ig_tiktok_test", ttAcc.key)

                    assertTrue(store.isLegitimate("HTTPS://WWW.INSTAGRAM.COM/AHMETYILMAZ06/"))
                    assertTrue(store.isLegitimate("https://m.instagram.com/AYILMAZ"))
                } finally {
                    dir.deleteRecursively()
                }

                // 2. NameMatcher under both tr_TR and en_US: ASCII "I" and Turkish "İ"
                val matcher = NameMatcher(
                    fullNames = listOf("Ahmet Yılmaz", "Ayşe Kaya"),
                    baseHandles = listOf("ayilmaz", "ahmetyilmaz"),
                    contextKeywords = listOf("avukat", "ankara")
                )

                val (sAsciiCaps, _) = matcher.evaluate("random_user", "AHMET YILMAZ")
                assertEquals("Failed under $loc for ASCII caps AHMET YILMAZ", AccountStatus.SUSPICIOUS, sAsciiCaps)

                val (sTurkishCaps, _) = matcher.evaluate("random_user", "AHMET YILMAZ")
                assertEquals("Failed under $loc for Turkish caps AHMET YILMAZ", AccountStatus.SUSPICIOUS, sTurkishCaps)

                val (sHandleCaps, _) = matcher.evaluate("AYILMAZ_RESMI", "")
                assertEquals("Failed under $loc for AYILMAZ_RESMI", AccountStatus.SUSPICIOUS, sHandleCaps)

                val (sDefTurkish, _) = matcher.evaluate("hesap_99", "Haber", bio = "YILMAZ İFŞA")
                assertEquals("Failed under $loc for YILMAZ İFŞA", AccountStatus.SUSPICIOUS, sDefTurkish)

                val (sDefAscii, _) = matcher.evaluate("hesap_98", "Haber", bio = "YILMAZ IFSA")
                assertEquals("Failed under $loc for YILMAZ IFSA", AccountStatus.SUSPICIOUS, sDefAscii)

                // 3. OsintSearcher under tr_TR with uppercase INSTAGRAM / TIKTOK URLs
                assertEquals("Instagram", OsintSearcher.detectPlatform("HTTPS://WWW.INSTAGRAM.COM/AYILMAZ_FAKE/"))
                assertEquals("TikTok", OsintSearcher.detectPlatform("HTTPS://WWW.TIKTOK.COM/@AHMETYILMAZ"))
                assertTrue(OsintSearcher.isValidProfileUrl("Instagram", "HTTPS://WWW.INSTAGRAM.COM/AYILMAZ_FAKE/"))
                assertTrue(OsintSearcher.isValidProfileUrl("TikTok", "HTTPS://WWW.TIKTOK.COM/@AHMETYILMAZ"))

                // 4. PlatformChecker HTML parsers under tr_TR
                val igHtml = """
                    <html><head>
                    <meta property="og:title" content="AHMET YILMAZ (@IG_USER) • Instagram photos and videos" />
                    <meta property="og:description" content="Ankara resmi" />
                    </head><body></body></html>
                """.trimIndent()
                val igRes = PlatformChecker.parseInstagramHtml("ig_user", "https://www.instagram.com/ig_user/", igHtml)
                assertTrue("Instagram parser failed under $loc", igRes.exists)
                assertEquals("AHMET YILMAZ", igRes.displayName)
                assertEquals("Ankara resmi", igRes.bio)

                val fbLoginHtml = "<html><head><title>LOG IN | Facebook</title></head><body></body></html>"
                val fbLoginRes = PlatformChecker.parseFacebookHtml(
                    "someone",
                    "https://www.facebook.com/someone",
                    "https://www.facebook.com/someone",
                    fbLoginHtml
                )
                assertFalse("Facebook LOG IN page falsely marked existing under $loc", fbLoginRes.exists)

                val ttMissingHtml = """
                    <html><head><meta property="og:title" content="DISCOVER PROFILES on TikTok" /></head></html>
                """.trimIndent()
                val ttMissingRes = PlatformChecker.parseTikTokHtml("missing_user", "https://www.tiktok.com/@missing_user", ttMissingHtml)
                assertFalse(ttMissingRes.exists)
                assertTrue("TikTok DISCOVER PROFILES not marked confirmedMissing under $loc", ttMissingRes.confirmedMissing)

                val ttGenericHome = """
                    <html><head><meta property="og:title" content="TikTok - Make Your Day" /></head></html>
                """.trimIndent()
                val ttGenericRes = PlatformChecker.parseTikTokHtml("nobody_99", "https://www.tiktok.com/@nobody_99", ttGenericHome)
                assertFalse("TikTok generic homepage falsely marked existing under $loc", ttGenericRes.exists)

                val ttCurlyMissing = """
                    <html><head><meta property="og:title" content="Couldn’t find this account" /></head></html>
                """.trimIndent()
                val ttCurlyMissingRes = PlatformChecker.parseTikTokHtml("closed_tt", "https://www.tiktok.com/@closed_tt", ttCurlyMissing)
                assertFalse(ttCurlyMissingRes.exists)
                assertTrue("TikTok curly apostrophe missing marker failed under $loc", ttCurlyMissingRes.confirmedMissing)

                val ttCurlyVisit = """
                    <html><head><meta property="og:title" content="TikTok’u ziyaret edin" /></head></html>
                """.trimIndent()
                val ttCurlyVisitRes = PlatformChecker.parseTikTokHtml("visit_tt", "https://www.tiktok.com/@visit_tt", ttCurlyVisit)
                assertFalse(ttCurlyVisitRes.exists)
                assertFalse(ttCurlyVisitRes.confirmedMissing)
            }
        }
    }

    @Test
    fun nameMatcherDetectsBioDefamationTitlesAndHandleWithDifferentDisplayName() {
        val matcher = NameMatcher(
            fullNames = listOf("Ayşe Kaya", "Ahmet Yılmaz"),
            baseHandles = listOf("aysekaya", "ahmetyilmaz"),
            contextKeywords = listOf("ankara", "avukat")
        )

        val (s1, r1) = matcher.evaluate("rastgele99", "Gece", bio = "Ayşe Kaya resmi hesabı")
        assertEquals(AccountStatus.SUSPICIOUS, s1)
        assertTrue(r1.lowercase(Locale.ROOT).contains("biyografi"))

        val (s2, _) = matcher.evaluate("ifsa_99", "Hesap", bio = "Yılmaz ifşa")
        assertEquals(AccountStatus.SUSPICIOUS, s2)

        // Fake handle with generic 2-word displayName MUST still be caught as SUSPICIOUS!
        val (s3, _) = matcher.evaluate("ahmetyilmaz_fake", "Resmi Hesap")
        assertEquals(AccountStatus.SUSPICIOUS, s3)

        // Title + first name ("Avukat Ahmet", "T.C. Ahmet") must NOT be misclassified as different surname!
        val (s4, _) = matcher.evaluate("avukat_ahmet54", "Avukat Ahmet")
        assertEquals(AccountStatus.SUSPICIOUS, s4)

        val (s5, _) = matcher.evaluate("tc_ahmet54", "T.C. Ahmet")
        assertEquals(AccountStatus.SUSPICIOUS, s5)

        // Platform suffix "| Facebook" and TikTok OSINT titles must NOT be treated as surnames
        val (s6, _) = matcher.evaluate("ahmet_06", "Ahmet | Facebook")
        assertEquals(AccountStatus.SUSPICIOUS, s6)

        val (s6b, _) = matcher.evaluate("ahmet_06", "Ahmet (@ahmet_06) on TikTok")
        assertEquals(AccountStatus.SUSPICIOUS, s6b)

        val (s6c, _) = matcher.evaluate("ahmet_06", "Ahmet on TikTok")
        assertEquals(AccountStatus.SUSPICIOUS, s6c)

        val (s6d, _) = matcher.evaluate("ahmet_06", "TikTok’ta Ahmet")
        assertEquals(AccountStatus.SUSPICIOUS, s6d)

        // Genuine different surname without base handle match -> IGNORED_INNOCENT
        val (s7, _) = matcher.evaluate("ahmet_demir54", "Ahmet Demir")
        assertEquals(AccountStatus.IGNORED_INNOCENT, s7)

        // Genuine different first name with same surname -> IGNORED_INNOCENT
        val (s8, _) = matcher.evaluate("mehmet_yilmaz", "Mehmet Yılmaz")
        assertEquals(AccountStatus.IGNORED_INNOCENT, s8)
    }

    @Test
    fun facebookProfilePhpIdCanonicalizationDoesNotCollide() {
        withLocale(Locale("tr", "TR")) {
            val c1 = AccountStore.canonicalizeUrl("https://www.facebook.com/profile.php?id=1000111")
            val c2 = AccountStore.canonicalizeUrl("https://m.facebook.com/profile.php?sk=about&ID=1000111&ref=bookmarks")
            val c3 = AccountStore.canonicalizeUrl("https://www.facebook.com/profile.php?id=1000222")
            val cNoId = AccountStore.canonicalizeUrl("https://www.facebook.com/profile.php")
            val cFbShort = AccountStore.canonicalizeUrl("https://fb.com/ayilmaz/")
            val cFbWeb = AccountStore.canonicalizeUrl("https://web.facebook.com/ayilmaz?ref=123")

            assertEquals("facebook.com/profile.php?id=1000111", c1)
            assertEquals(c1, c2)
            assertEquals("facebook.com/profile.php?id=1000222", c3)
            assertNotEquals(c1, c3)
            assertEquals("", cNoId)
            assertEquals("facebook.com/ayilmaz", cFbShort)
            assertEquals("facebook.com/ayilmaz", cFbWeb)
            assertEquals("", AccountStore.canonicalizeUrl("javascript:alert(1)"))

            val dir = Files.createTempDirectory("fb_id_test").toFile()
            try {
                val store = AccountStore(dir)
                store.saveConfig(
                    store.config.copy(
                        legitimateUrls = listOf("https://www.facebook.com/profile.php?id=1000111")
                    )
                )
                assertTrue(store.isLegitimate("https://m.facebook.com/profile.php?id=1000111"))
                assertTrue(store.isLegitimate("https://mobile.facebook.com/profile.php?sk=friends&id=1000111"))
                assertFalse(store.isLegitimate("https://www.facebook.com/profile.php?id=1000222"))
                assertFalse(store.isLegitimate("https://www.facebook.com/profile.php"))
            } finally {
                dir.deleteRecursively()
            }
        }
    }

    @Test
    fun accountStoreUserMarkedLockReactivationAndAtomicPersistence() {
        val dir = Files.createTempDirectory("store_lock_test").toFile()
        try {
            val store = AccountStore(dir)
            store.saveConfig(
                store.config.copy(
                    legitimateUrls = listOf("https://www.instagram.com/ayilmaz")
                )
            )
            assertTrue(store.isLegitimate("https://instagram.com/ayilmaz"))
            assertFalse(store.isLegitimate("https://www.instagram.com/ayilmaz_sahte/"))
            assertFalse(store.isLegitimate("https://www.tiktok.com/@ayilmaz"))

            val s1 = store.startScan("scan-1")
            val (isNew1, acc1) = store.addOrUpdate(
                "Instagram", "sahte_locked", "https://www.instagram.com/sahte_locked/", scanId = s1
            )
            assertTrue(isNew1)
            store.updateStatus(acc1.key, AccountStatus.REPORTED, "Şikayet edildi", userMarked = true)

            // Automated cleanup attempting to mark TAKEN_DOWN with userMarked=false MUST NOT overwrite locked account!
            store.updateStatus(acc1.key, AccountStatus.TAKEN_DOWN, "Otomatik kapandı", userMarked = false)
            assertEquals(AccountStatus.REPORTED, store.getAll().first { it.key == acc1.key }.status)
            assertTrue(store.getAll().first { it.key == acc1.key }.userMarked)

            // Automated rescan MUST NOT overwrite locked account or re-alert
            val s2 = store.startScan("scan-2")
            val (isNew2, acc2) = store.addOrUpdate(
                "Instagram", "sahte_locked", "https://www.instagram.com/sahte_locked/", scanId = s2
            )
            assertFalse(isNew2)
            assertEquals(AccountStatus.REPORTED, acc2.status)
            assertEquals("scan-2", acc2.lastScanId)

            // Auto-closed (userMarked = false) account that reactivates MUST alert and reset to NEW
            val (_, accAuto) = store.addOrUpdate(
                "Instagram", "sahte_reactivate", "https://www.instagram.com/sahte_reactivate/", scanId = s1
            )
            store.updateStatus(accAuto.key, AccountStatus.TAKEN_DOWN, "Hesap kapatılmış (otomatik)", userMarked = false)
            val (reactivated, accReact) = store.addOrUpdate(
                "Instagram", "sahte_reactivate", "https://www.instagram.com/sahte_reactivate/", scanId = s2
            )
            assertTrue(reactivated)
            assertEquals(AccountStatus.NEW, accReact.status)
            assertTrue(accReact.notes.contains("yeniden aktif"))

            // Deleting config.json and reloading MUST NOT wipe existing database.json!
            File(dir, "config.json").delete()
            val reloaded = AccountStore(dir)
            assertEquals(2, reloaded.getAll().size)
            assertTrue(File(dir, "config.json").exists())
            assertTrue(File(dir, "database.json").exists())
            // No leftover .tmp files
            assertTrue(dir.listFiles()?.none { it.name.endsWith(".tmp") } == true)

            // getInstance returns shared singleton for same canonical dir
            val inst1 = AccountStore.getInstance(dir)
            val inst2 = AccountStore.getInstance(File(dir.absolutePath))
            assertSame(inst1, inst2)
        } finally {
            dir.deleteRecursively()
        }
    }

    @Test
    fun accountStoreAtomicConcurrentCoroutinesLeaveValidJson() = runBlocking {
        val dir = Files.createTempDirectory("store_concurrent_test").toFile()
        try {
            val store = AccountStore(dir)
            val scanId = store.startScan("scan-concurrent")
            (1..25).map { idx ->
                async(Dispatchers.IO) {
                    store.addOrUpdate(
                        platform = "Instagram",
                        username = "concurrent_user_$idx",
                        url = "https://www.instagram.com/concurrent_user_$idx/",
                        displayName = "Test $idx",
                        scanId = scanId
                    )
                }
            }.awaitAll()

            assertEquals(25, store.getAll().size)
            val rawDb = File(dir, "database.json").readText(Charsets.UTF_8)
            val parsed = JSONObject(rawDb)
            assertEquals("scan-concurrent", parsed.getString("last_scan_id"))
            assertEquals(25, parsed.getJSONObject("detected_accounts").length())
            assertTrue(dir.listFiles()?.none { it.name.endsWith(".tmp") } == true)
        } finally {
            dir.deleteRecursively()
        }
    }

    @Test
    fun platformCheckerFacebookTitleWithPipeAndBioAndSharedClientPool() {
        val fbRealHtml = """
            <html><head>
            <title>Ahmet Yılmaz | Facebook</title>
            <meta property="og:title" content="Ahmet Yılmaz | Facebook" />
            <meta property="og:url" content="https://www.facebook.com/profile.php?id=100012345" />
            <meta property="og:description" content="Ankara avukat profili" />
            </head><body><h1>Ahmet Yılmaz</h1></body></html>
        """.trimIndent()
        val fbRes = PlatformChecker.parseFacebookHtml(
            "ahmetyilmaz.fake",
            "https://www.facebook.com/ahmetyilmaz.fake",
            "https://www.facebook.com/ahmetyilmaz.fake",
            fbRealHtml
        )
        assertTrue(fbRes.exists)
        assertEquals("profile.php?id=100012345", fbRes.username)
        assertEquals("Ahmet Yılmaz", fbRes.displayName)
        assertEquals("Ankara avukat profili", fbRes.bio)

        val fbMissingHtml = """
            <html><head><title>Facebook</title></head>
            <body><p>This content isn&#039;t available right now</p></body></html>
        """.trimIndent()
        val fbMissing = PlatformChecker.parseFacebookHtml(
            "closed_user",
            "https://www.facebook.com/closed_user",
            "https://www.facebook.com/closed_user",
            fbMissingHtml
        )
        assertFalse(fbMissing.exists)
        assertTrue(fbMissing.confirmedMissing)

        // Verify HttpClientProvider reuses the exact same ConnectionPool and Dispatcher across derived clients
        val c1 = HttpClientProvider.clientWithTimeout(6L, statelessCookies = true)
        val c2 = HttpClientProvider.clientWithTimeout(8L, statelessCookies = false)
        assertSame(c1.connectionPool, c2.connectionPool)
        assertSame(c1.dispatcher, c2.dispatcher)
    }

    @Test
    fun osintParsesAtomRssCdataRegionalGoogleRedirectAndFacebookCanonical() {
        val xml = """
            <feed xmlns="http://www.w3.org/2005/Atom">
              <entry>
                <title><![CDATA[<b>Ayşe Kaya</b> - Instagram]]></title>
                <link rel="self" href="https://example.com/self"/>
                <link rel="alternate" href="https://www.google.com.tr/url?rct=j&amp;url=https://www.instagram.com/aysekaya_fake/&amp;ct=ga"/>
                <content type="html"><![CDATA[Taklit <b>hesap</b> açıklaması]]></content>
              </entry>
              <entry>
                <title>Duplicate entry</title>
                <link href="https://www.google.com/url?q=https://m.instagram.com/aysekaya_fake"/>
                <content>Duplicate should be deduped</content>
              </entry>
              <entry>
                <title>Invalid Instagram reel</title>
                <link href="https://www.google.com/url?url=https://www.instagram.com/reel/abc123/"/>
                <content>Not a profile</content>
              </entry>
              <entry>
                <title>Facebook numeric profile</title>
                <link href="https://www.google.com/url?url=https://www.facebook.com/profile.php?id%3D1000555666"/>
                <content>Numeric FB profile</content>
              </entry>
            </feed>
        """.trimIndent()
        val hits = OsintSearcher.parseGoogleAlertsXml(xml)
        assertEquals(2, hits.size)
        assertEquals("Instagram", hits[0].platform)
        assertEquals("aysekaya_fake", hits[0].username)
        assertEquals("Ayşe Kaya - Instagram", hits[0].displayName)
        assertEquals("Taklit hesap açıklaması", hits[0].bio)

        assertEquals("Facebook", hits[1].platform)
        assertEquals("profile.php?id=1000555666", hits[1].username)

        // RSS 2.0 format test
        val rss2 = """
            <rss version="2.0"><channel>
              <item>
                <title>Ahmet Yılmaz TikTok</title>
                <link>https://www.tiktok.com/@ahmetyilmaz_sahte</link>
                <description>Sahte profil</description>
              </item>
            </channel></rss>
        """.trimIndent()
        val rssHits = OsintSearcher.parseGoogleAlertsXml(rss2)
        assertEquals(1, rssHits.size)
        assertEquals("TikTok", rssHits[0].platform)
        assertEquals("ahmetyilmaz_sahte", rssHits[0].username)

        // Spoofed domain must NOT be misclassified as Instagram
        assertEquals("Web", OsintSearcher.detectPlatform("https://fakeinstagram.com/ayilmaz"))
        assertFalse(OsintSearcher.isValidProfileUrl("Instagram", "https://www.instagram.com/"))
        assertFalse(OsintSearcher.isValidProfileUrl("Facebook", "https://www.facebook.com/profile.php"))

        assertEquals(
            "profile.php?id=100012345",
            PlatformChecker.extractFacebookCanonicalUsername(
                "https://www.facebook.com/profile.php?id=100012345",
                "fallback"
            )
        )
    }
}
