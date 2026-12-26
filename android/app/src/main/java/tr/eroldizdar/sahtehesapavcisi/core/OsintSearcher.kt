package tr.eroldizdar.sahtehesapavcisi.core

import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.delay
import kotlinx.coroutines.ensureActive
import okhttp3.FormBody
import okhttp3.Request
import org.jsoup.Jsoup
import org.jsoup.parser.Parser
import java.net.URI
import java.net.URLDecoder
import java.util.Locale

data class OsintHit(
    val platform: String,
    val username: String,
    val url: String,
    val displayName: String,
    val bio: String,
    val source: String
)

class OsintSearcher(timeoutSeconds: Long = 8L) {
    @Volatile
    var rateLimited: Boolean = false
        private set

    private val client = HttpClientProvider.clientWithTimeout(timeoutSeconds, statelessCookies = false)

    private val browserUa =
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"

    suspend fun searchDuckDuckGo(
        fullNames: List<String>,
        enableInstagram: Boolean,
        enableFacebook: Boolean,
        enableTikTok: Boolean
    ): List<OsintHit> {
        rateLimited = false
        val dorks = mutableListOf<Pair<String, String>>()
        if (enableInstagram) dorks.add("Instagram" to "site:instagram.com")
        if (enableFacebook) dorks.add("Facebook" to "site:facebook.com")
        if (enableTikTok) dorks.add("TikTok" to "site:tiktok.com")
        if (dorks.isEmpty()) return emptyList()

        val hits = mutableListOf<OsintHit>()
        val seen = HashSet<String>()
        var queryIndex = 0

        outer@ for (name in fullNames.map { it.trim() }.filter { it.isNotBlank() }) {
            for ((platform, dork) in dorks) {
                if (rateLimited) break@outer
                if (queryIndex > 0) {
                    delay(350L)
                }
                queryIndex++

                val query = "$dork \"$name\""
                val form = FormBody.Builder().add("q", query).build()
                val req = Request.Builder()
                    .url("https://html.duckduckgo.com/html/")
                    .post(form)
                    .header("User-Agent", browserUa)
                    .header("Referer", "https://html.duckduckgo.com/")
                    .header("Accept-Language", "tr-TR,tr;q=0.9,en-US;q=0.8")
                    .build()
                try {
                    HttpClientProvider.executeCancellable(client, req) { resp ->
                        if (resp.code == 202 || resp.code == 403 || resp.code == 429) {
                            rateLimited = true
                            return@executeCancellable
                        }
                        if (resp.code == 200) {
                            val html = resp.body?.string().orEmpty()
                            val doc = Jsoup.parse(html)
                            for (link in doc.select("a.result__snippet")) {
                                val rawHref = link.attr("href")
                                val realUrl = unwrapDdgRedirect(rawHref)
                                val urlLow = realUrl.lowercase(Locale.ROOT)
                                val canonKey = AccountStore.canonicalizeUrl(realUrl).ifBlank { realUrl }
                                if (
                                    (urlLow.startsWith("http://") || urlLow.startsWith("https://")) &&
                                    isValidProfileUrl(platform, realUrl) &&
                                    seen.add(canonKey)
                                ) {
                                    val parent = link.parents().firstOrNull { it.hasClass("result__body") }
                                    val title = parent?.selectFirst("a.result__title, h2")?.text()?.trim().orEmpty()
                                    val username = extractUsername(platform, realUrl)
                                    if (username.isNotBlank()) {
                                        hits.add(OsintHit(platform, username, realUrl, title, link.text().trim(), "osint_search"))
                                    }
                                }
                            }
                        }
                    }
                } catch (e: CancellationException) {
                    throw e
                } catch (_: Exception) {
                    currentCoroutineContext().ensureActive()
                }
            }
        }
        return hits
    }

    suspend fun fetchGoogleAlertsRss(rssUrls: List<String>): List<OsintHit> {
        val out = mutableListOf<OsintHit>()
        val seen = HashSet<String>()
        for (rssUrl in rssUrls.map { it.trim() }.filter { it.isNotBlank() }) {
            val low = rssUrl.lowercase(Locale.ROOT)
            if (!low.startsWith("http://") && !low.startsWith("https://")) continue
            try {
                val req = Request.Builder()
                    .url(rssUrl)
                    .header("User-Agent", browserUa)
                    .build()
                HttpClientProvider.executeCancellable(client, req) { resp ->
                    if (resp.code == 200) {
                        val xml = resp.body?.string().orEmpty()
                        for (hit in parseGoogleAlertsXml(xml)) {
                            val canon = AccountStore.canonicalizeUrl(hit.url).ifBlank { hit.url }
                            if (seen.add(canon)) {
                                out.add(hit)
                            }
                        }
                    }
                }
            } catch (e: CancellationException) {
                throw e
            } catch (_: Exception) {
                currentCoroutineContext().ensureActive()
            }
        }
        return out
    }

    companion object {
        fun unwrapGoogleRedirect(url: String): String {
            return try {
                val trimmed = url.trim()
                val uri = URI(trimmed)
                val host = (uri.host ?: "").lowercase(Locale.ROOT)
                val isGoogleHost = host == "google.com" ||
                    host.endsWith(".google.com") ||
                    host.startsWith("google.") ||
                    host.contains(".google.")
                if (isGoogleHost && (uri.path ?: "").lowercase(Locale.ROOT) == "/url") {
                    val target = AccountStore.extractQueryParam(uri.rawQuery, "url")
                        ?: AccountStore.extractQueryParam(uri.rawQuery, "q")
                    if (!target.isNullOrBlank()) {
                        return target
                    }
                }
                trimmed
            } catch (_: Exception) {
                url.trim()
            }
        }

        internal fun unwrapDdgRedirect(href: String): String {
            val trimmed = href.trim()
            val normalized = if (trimmed.startsWith("//")) "https:$trimmed" else trimmed
            return if (normalized.contains("uddg=")) {
                try {
                    val encoded = normalized.substringAfter("uddg=").substringBefore('&')
                    URLDecoder.decode(encoded, "UTF-8").trim()
                } catch (_: Exception) {
                    normalized
                }
            } else {
                normalized
            }
        }

        private fun matchesHost(host: String, domain: String): Boolean =
            host == domain || host.endsWith(".$domain")

        fun detectPlatform(url: String): String {
            val host = try {
                (URI(url.trim()).host ?: "").lowercase(Locale.ROOT)
            } catch (_: Exception) {
                ""
            }
            return when {
                matchesHost(host, "instagram.com") -> "Instagram"
                matchesHost(host, "facebook.com") || matchesHost(host, "fb.com") -> "Facebook"
                matchesHost(host, "tiktok.com") -> "TikTok"
                else -> "Web"
            }
        }

        fun isValidProfileUrl(platform: String, url: String): Boolean {
            return try {
                val uri = URI(url.trim())
                val scheme = (uri.scheme ?: "").lowercase(Locale.ROOT)
                if (scheme != "http" && scheme != "https") return false
                val host = (uri.host ?: "").lowercase(Locale.ROOT)
                val path = (uri.path ?: "").lowercase(Locale.ROOT)
                val trimmedPath = path.trim('/')

                when (platform) {
                    "Instagram" -> {
                        if (!matchesHost(host, "instagram.com") || trimmedPath.isEmpty()) return false
                        val blocked = listOf("/p/", "/reel/", "/reels/", "/explore/", "/stories/", "/accounts/", "/tv/", "/direct/", "/legal/", "/about/")
                        blocked.none { it in path || "/$trimmedPath/" == it }
                    }
                    "TikTok" -> {
                        if (!matchesHost(host, "tiktok.com")) return false
                        val blocked = listOf("/video/", "/photo/", "/discover", "/tag/", "/music/", "/login")
                        if (blocked.any { it in path }) return false
                        val m = Regex("^@([^/?#]+)").find(trimmedPath)
                        m != null && m.groupValues[1].isNotBlank()
                    }
                    "Facebook" -> {
                        if (!matchesHost(host, "facebook.com") && !matchesHost(host, "fb.com")) return false
                        if (trimmedPath.isEmpty()) return false
                        val blocked = listOf(
                            "/posts/", "/watch/", "/groups/", "/events/", "/sharer",
                            "/share/", "/login", "/help/", "/hashtag/", "/photo", "/videos/", "/reel/"
                        )
                        if (blocked.any { it in path || "/$trimmedPath" == it.trimEnd('/') }) return false
                        if (trimmedPath == "profile.php") {
                            !AccountStore.extractQueryParam(uri.rawQuery, "id").isNullOrBlank()
                        } else {
                            true
                        }
                    }
                    else -> true
                }
            } catch (_: Exception) {
                false
            }
        }

        fun extractUsername(platform: String, url: String): String {
            return try {
                val uri = URI(url.trim())
                val path = (uri.path ?: "").trim('/')
                if (platform == "TikTok") {
                    val m = Regex("@([^/?#]+)").find(path)
                    return m?.groupValues?.get(1) ?: path
                }
                if (platform == "Facebook" && path.lowercase(Locale.ROOT) == "profile.php") {
                    val idParam = AccountStore.extractQueryParam(uri.rawQuery, "id")
                    if (!idParam.isNullOrBlank()) return "profile.php?id=$idParam"
                }
                path.split('/').firstOrNull { it.isNotBlank() }
                    ?: (uri.host ?: url).trim()
            } catch (_: Exception) {
                url
            }
        }

        fun parseGoogleAlertsXml(xml: String): List<OsintHit> {
            if (xml.isBlank()) return emptyList()
            val out = mutableListOf<OsintHit>()
            val seen = HashSet<String>()
            val doc = Jsoup.parse(xml, "", Parser.xmlParser())
            val entries = doc.select("entry, item")
            for (el in entries) {
                val titleRaw = el.selectFirst("title")?.text().orEmpty()
                val title = Jsoup.parse(titleRaw).text().trim()
                val summaryRaw = el.selectFirst("content, summary, description")?.text().orEmpty()
                val summary = Jsoup.parse(summaryRaw).text().trim()

                val linkEl = el.selectFirst("link[rel=alternate][href]")
                    ?: el.selectFirst("link[href]")
                    ?: el.selectFirst("link")
                val rawLink = linkEl?.attr("href")?.trim()?.takeIf { it.isNotBlank() }
                    ?: linkEl?.text()?.trim().orEmpty()
                if (rawLink.isBlank()) continue

                val realUrl = unwrapGoogleRedirect(rawLink)
                val urlLow = realUrl.lowercase(Locale.ROOT)
                if (!urlLow.startsWith("http://") && !urlLow.startsWith("https://")) continue

                val platform = detectPlatform(realUrl)
                if (platform != "Web" && !isValidProfileUrl(platform, realUrl)) continue

                val canon = AccountStore.canonicalizeUrl(realUrl).ifBlank { realUrl }
                if (!seen.add(canon)) continue

                val username = extractUsername(platform, realUrl)
                if (username.isBlank()) continue
                out.add(OsintHit(platform, username, realUrl, title, summary, "google_alerts_rss"))
            }
            return out
        }
    }
}
