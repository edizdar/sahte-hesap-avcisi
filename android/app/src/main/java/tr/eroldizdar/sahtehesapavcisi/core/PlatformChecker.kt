package tr.eroldizdar.sahtehesapavcisi.core

import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import okhttp3.Request
import org.jsoup.Jsoup
import java.net.URI
import java.util.Locale

data class PlatformCheckResult(
    val platform: String,
    val username: String,
    val url: String = "",
    val exists: Boolean = false,
    val confirmedMissing: Boolean = false,
    val displayName: String = "",
    val bio: String = ""
)

class PlatformChecker(timeoutSeconds: Long = 6L) {
    private val client = HttpClientProvider.clientWithTimeout(timeoutSeconds, statelessCookies = true)
    private val crawlerUa = "facebookexternalhit/1.1;line-poker/1.0"

    suspend fun checkByPlatform(platform: String, username: String, url: String = ""): PlatformCheckResult? {
        return when (platform.lowercase(Locale.ROOT).trim()) {
            "instagram" -> checkInstagram(username)
            "facebook" -> checkFacebook(
                username,
                if (url.lowercase(Locale.ROOT).contains("profile.php")) url else ""
            )
            "tiktok" -> checkTikTok(username)
            else -> null
        }
    }

    suspend fun checkInstagram(username: String): PlatformCheckResult {
        val clean = username.trim('@', '/', ' ')
        if (clean.isBlank()) {
            return PlatformCheckResult("Instagram", "", "", exists = false, confirmedMissing = false)
        }
        val url = "https://www.instagram.com/$clean/"
        try {
            val req = Request.Builder()
                .url(url)
                .header("User-Agent", crawlerUa)
                .header("Accept-Language", "tr-TR,tr;q=0.9,en-US;q=0.8")
                .build()
            return HttpClientProvider.executeCancellable(client, req) { resp ->
                val finalUrl = resp.request.url.toString().lowercase(Locale.ROOT)
                if (finalUrl.contains("/accounts/login") || finalUrl.contains("/challenge")) {
                    return@executeCancellable PlatformCheckResult("Instagram", clean, url, exists = false, confirmedMissing = false)
                }
                if (resp.code == 401 || resp.code == 403 || resp.code == 429) {
                    return@executeCancellable PlatformCheckResult("Instagram", clean, url, exists = false, confirmedMissing = false)
                }
                if (resp.code == 404) {
                    return@executeCancellable PlatformCheckResult("Instagram", clean, url, exists = false, confirmedMissing = true)
                }
                if (resp.code == 200) {
                    val body = resp.body?.string().orEmpty()
                    return@executeCancellable parseInstagramHtml(clean, url, body)
                }
                PlatformCheckResult("Instagram", clean, url, exists = false, confirmedMissing = false)
            }
        } catch (e: CancellationException) {
            throw e
        } catch (_: Exception) {
            currentCoroutineContext().ensureActive()
        }
        return PlatformCheckResult("Instagram", clean, url, exists = false, confirmedMissing = false)
    }

    suspend fun checkFacebook(username: String, urlOverride: String = ""): PlatformCheckResult {
        val clean = username.trim('@', '/', ' ')
        if (clean.isBlank() && urlOverride.isBlank()) {
            return PlatformCheckResult("Facebook", "", "", exists = false, confirmedMissing = false)
        }
        val url = urlOverride.trim().ifBlank { "https://www.facebook.com/$clean" }
        try {
            val req = Request.Builder()
                .url(url)
                .header("User-Agent", crawlerUa)
                .header("Accept-Language", "tr-TR,tr;q=0.9,en-US;q=0.8")
                .build()
            return HttpClientProvider.executeCancellable(client, req) { resp ->
                val finalUrl = resp.request.url.toString()
                val finalLow = finalUrl.lowercase(Locale.ROOT)
                if (finalLow.contains("/login") || finalLow.contains("/checkpoint")) {
                    return@executeCancellable PlatformCheckResult("Facebook", clean, url, exists = false, confirmedMissing = false)
                }
                if (resp.code == 401 || resp.code == 403 || resp.code == 429) {
                    return@executeCancellable PlatformCheckResult("Facebook", clean, url, exists = false, confirmedMissing = false)
                }
                if (resp.code == 404) {
                    return@executeCancellable PlatformCheckResult("Facebook", clean, url, exists = false, confirmedMissing = true)
                }
                if (resp.code == 200) {
                    val body = resp.body?.string().orEmpty()
                    return@executeCancellable parseFacebookHtml(clean, url, finalUrl, body)
                }
                PlatformCheckResult("Facebook", clean, url, exists = false, confirmedMissing = false)
            }
        } catch (e: CancellationException) {
            throw e
        } catch (_: Exception) {
            currentCoroutineContext().ensureActive()
        }
        return PlatformCheckResult("Facebook", clean, url, exists = false, confirmedMissing = false)
    }

    suspend fun checkTikTok(username: String): PlatformCheckResult {
        val clean = username.trim('@', '/', ' ')
        if (clean.isBlank()) {
            return PlatformCheckResult("TikTok", "", "", exists = false, confirmedMissing = false)
        }
        val url = "https://www.tiktok.com/@$clean"
        try {
            val req = Request.Builder()
                .url(url)
                .header("User-Agent", crawlerUa)
                .header("Accept-Language", "tr-TR,tr;q=0.9,en-US;q=0.8")
                .build()
            return HttpClientProvider.executeCancellable(client, req) { resp ->
                val finalLow = resp.request.url.toString().lowercase(Locale.ROOT)
                if (finalLow.contains("/login")) {
                    return@executeCancellable PlatformCheckResult("TikTok", clean, url, exists = false, confirmedMissing = false)
                }
                if (resp.code == 401 || resp.code == 403 || resp.code == 429) {
                    return@executeCancellable PlatformCheckResult("TikTok", clean, url, exists = false, confirmedMissing = false)
                }
                if (resp.code == 404) {
                    return@executeCancellable PlatformCheckResult("TikTok", clean, url, exists = false, confirmedMissing = true)
                }
                if (resp.code == 200) {
                    val body = resp.body?.string().orEmpty()
                    return@executeCancellable parseTikTokHtml(clean, url, body)
                }
                PlatformCheckResult("TikTok", clean, url, exists = false, confirmedMissing = false)
            }
        } catch (e: CancellationException) {
            throw e
        } catch (_: Exception) {
            currentCoroutineContext().ensureActive()
        }
        return PlatformCheckResult("TikTok", clean, url, exists = false, confirmedMissing = false)
    }

    companion object {
        internal fun parseInstagramHtml(clean: String, url: String, body: String): PlatformCheckResult {
            val doc = Jsoup.parse(body)
            val ogTitle = doc.selectFirst("meta[property=og:title]")?.attr("content")?.trim().orEmpty()
            val ogTitleLow = ogTitle.lowercase(Locale.ROOT)
            val cleanLow = clean.lowercase(Locale.ROOT)
            val handleMatches = ogTitleLow.contains("(@$cleanLow)") ||
                ogTitleLow.startsWith("@$cleanLow ") ||
                ogTitleLow.startsWith("@$cleanLow•") ||
                ogTitleLow == "@$cleanLow"
            if (handleMatches) {
                val ogDesc = doc.selectFirst("meta[property=og:description]")?.attr("content")?.trim().orEmpty()
                val display = if (ogTitle.contains("(@")) {
                    ogTitle.substringBefore("(@").trim()
                } else {
                    ""
                }
                return PlatformCheckResult(
                    platform = "Instagram",
                    username = clean,
                    url = url,
                    exists = true,
                    displayName = display,
                    bio = ogDesc
                )
            }
            val textNorm = NameMatcher.normalizeText(doc.text()).replace('’', '\'')
            val bodyLow = body.lowercase(Locale.ROOT)
            val missing = listOf(
                "page isn't available",
                "sayfa bulunamadi",
                "page not found",
                "the link you followed may be broken",
                "takip ettigin baglanti bozuk olabilir"
            ).any { it in textNorm || it in bodyLow }
            return PlatformCheckResult("Instagram", clean, url, exists = false, confirmedMissing = missing)
        }

        internal fun parseFacebookHtml(
            clean: String,
            originalUrl: String,
            finalUrl: String,
            body: String
        ): PlatformCheckResult {
            val doc = Jsoup.parse(body)
            val textNorm = NameMatcher.normalizeText(doc.text()).replace('’', '\'')
            val bodyLow = body.lowercase(Locale.ROOT)
            val missingMarkers = listOf(
                "bu icerik su anda kullanilamiyor",
                "this content isn't available",
                "content isn't available right now",
                "sayfa bulunamadi",
                "page not found",
                "the link you followed may be broken"
            )
            if (missingMarkers.any { it in textNorm || it in bodyLow }) {
                return PlatformCheckResult("Facebook", clean, originalUrl, exists = false, confirmedMissing = true)
            }

            val ogTitle = doc.selectFirst("meta[property=og:title]")?.attr("content")?.trim().orEmpty()
            val rawTitle = ogTitle.ifBlank { doc.title().trim() }
            val normTitle = NameMatcher.normalizeText(rawTitle)

            val invalidMarkers = listOf(
                "sayfa bulunamadi",
                "page not found",
                "giris yap",
                "log in",
                "log into facebook",
                "sign up",
                "kaydol",
                "mark zuckerberg",
                "icerik bulunamadi",
                "content not found",
                "hata"
            )
            val cleanedDisplay = rawTitle
                .replace(Regex("(?:[|\\-–—•]\\s*)?Facebook\\s*$", RegexOption.IGNORE_CASE), "")
                .trim(' ', '-', '–', '—', '•', '|')
            val cleanedNorm = NameMatcher.normalizeText(cleanedDisplay)

            val isGenericFacebook = cleanedNorm.isBlank() ||
                cleanedNorm == "facebook" ||
                normTitle.startsWith("facebook -") ||
                normTitle.startsWith("facebook –")

            if (!isGenericFacebook && invalidMarkers.none { it in normTitle }) {
                val ogUrl = doc.selectFirst("meta[property=og:url]")?.attr("content")?.trim().orEmpty()
                val canonUrl = if (isUsableFacebookCanonicalUrl(ogUrl)) ogUrl else finalUrl.ifBlank { originalUrl }
                val canonUser = extractFacebookCanonicalUsername(canonUrl, clean)
                val ogDesc = doc.selectFirst("meta[property=og:description]")?.attr("content")?.trim().orEmpty()
                return PlatformCheckResult(
                    platform = "Facebook",
                    username = canonUser,
                    url = canonUrl,
                    exists = true,
                    displayName = cleanedDisplay,
                    bio = ogDesc
                )
            }
            return PlatformCheckResult("Facebook", clean, originalUrl, exists = false, confirmedMissing = false)
        }

        internal fun parseTikTokHtml(clean: String, url: String, body: String): PlatformCheckResult {
            val doc = Jsoup.parse(body)
            val ogTitle = doc.selectFirst("meta[property=og:title]")?.attr("content")?.trim().orEmpty()
            val cNorm = NameMatcher.normalizeText(ogTitle).replace('’', '\'')
            val cleanLow = clean.lowercase(Locale.ROOT)

            val confirmedMissingMarkers = listOf(
                "couldn't find this account",
                "sayfa bulunamadi",
                "hesap bulunamadi",
                "account not found",
                "discover profiles",
                "profilleri kesfetmek",
                "video kullanilamiyor"
            )
            if (ogTitle.isNotEmpty() && confirmedMissingMarkers.any { it in cNorm }) {
                return PlatformCheckResult("TikTok", clean, url, exists = false, confirmedMissing = true)
            }

            val genericInvalidMarkers = listOf(
                "tiktok'u ziyaret edin",
                "make your day",
                "gununuzu guzellestirin",
                "log in",
                "giris yap"
            )
            if (ogTitle.isNotEmpty() && genericInvalidMarkers.any { it in cNorm }) {
                return PlatformCheckResult("TikTok", clean, url, exists = false, confirmedMissing = false)
            }

            val ogUrlLow = doc.selectFirst("meta[property=og:url]")?.attr("content")?.trim().orEmpty().lowercase(Locale.ROOT)
            val displayClean = ogTitle
                .replace(Regex("TikTok['’]ta", RegexOption.IGNORE_CASE), "")
                .replace(Regex("on\\s*TikTok", RegexOption.IGNORE_CASE), "")
                .replace(Regex("^[|\\-–—•\\s]*TikTok[|\\-–—•\\s]*$", RegexOption.IGNORE_CASE), "")
                .trim(' ', '-', '–', '—', '•', '|')

            val hasProfileSignal = ogTitle.isNotEmpty() && (
                cleanLow in ogTitle.lowercase(Locale.ROOT) ||
                    ogUrlLow.contains("/@$cleanLow") ||
                    ("tiktok" in cNorm && displayClean.isNotBlank() && NameMatcher.normalizeText(displayClean) != "tiktok")
                )

            if (hasProfileSignal) {
                val ogDesc = doc.selectFirst("meta[property=og:description]")?.attr("content")?.trim().orEmpty()
                return PlatformCheckResult(
                    platform = "TikTok",
                    username = clean,
                    url = url,
                    exists = true,
                    displayName = displayClean,
                    bio = ogDesc
                )
            }
            return PlatformCheckResult("TikTok", clean, url, exists = false, confirmedMissing = false)
        }

        private fun isUsableFacebookCanonicalUrl(ogUrl: String): Boolean {
            if (ogUrl.isBlank()) return false
            val low = ogUrl.lowercase(Locale.ROOT)
            if (!low.startsWith("http://") && !low.startsWith("https://")) return false
            if ("/login" in low || "/checkpoint" in low) return false
            return try {
                val uri = URI(ogUrl)
                val path = (uri.path ?: "").trim('/')
                if (path.isBlank()) return false
                if (path.lowercase(Locale.ROOT) == "profile.php") {
                    !AccountStore.extractQueryParam(uri.rawQuery, "id").isNullOrBlank()
                } else {
                    true
                }
            } catch (_: Exception) {
                false
            }
        }

        fun extractFacebookCanonicalUsername(canonUrl: String, fallback: String): String {
            return try {
                val uri = URI(canonUrl.trim())
                val path = (uri.path ?: "").trim('/')
                if (path.lowercase(Locale.ROOT) == "profile.php") {
                    val idParam = AccountStore.extractQueryParam(uri.rawQuery, "id")
                    if (!idParam.isNullOrBlank()) return "profile.php?id=$idParam"
                }
                path.split('/').firstOrNull { it.isNotBlank() } ?: fallback
            } catch (_: Exception) {
                fallback
            }
        }
    }
}
