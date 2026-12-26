package tr.eroldizdar.sahtehesapavcisi.core

import tr.eroldizdar.sahtehesapavcisi.model.AccountStatus
import java.text.Normalizer
import java.util.Locale

class NameMatcher(
    fullNames: List<String>,
    baseHandles: List<String>,
    contextKeywords: List<String> = emptyList()
) {
    private val fullNamesLower = fullNames.map { normalizeText(it) }.filter { it.isNotBlank() }
    private val baseHandlesLower = baseHandles
        .map { normalizeText(it).trim('@', '/', ' ') }
        .filter { it.isNotBlank() }
    private val keywordsLower = contextKeywords.map { normalizeText(it) }.filter { it.isNotBlank() }

    private val firstNames = HashSet<String>()
    private val lastNames = HashSet<String>()

    private val titles = setOf(
        "tc", "av", "avukat", "dr", "doktor", "prof", "resmi",
        "official", "real", "the", "iam", "polis", "emekli", "yedek", "yeni"
    )

    private val defamation = setOf(
        "sapik", "dolandirici", "sahtekar", "hirsiz",
        "ifsa", "itiraf", "rezil", "rezillik", "yalan", "yalanlari", "gercekler",
        "pislik", "magdur", "sahte", "taciz", "tacizci", "tehlike"
    )

    init {
        for (fn in fullNamesLower) {
            val parts = tokenize(fn)
            if (parts.size >= 2) {
                firstNames.add(parts.first())
                lastNames.add(parts.last())
            } else if (parts.size == 1) {
                firstNames.add(parts.first())
            }
        }
    }

    private fun tokenize(text: String): List<String> =
        Regex("[\\p{L}\\p{N}]+").findAll(normalizeText(text)).map { it.value }.toList()

    private fun collapseRepeats(s: String): String = s.replace(Regex("(.)\\1+"), "$1")

    private fun levenshtein(a: String, b: String): Int {
        if (a.isEmpty()) return b.length
        if (b.isEmpty()) return a.length
        var prev = IntArray(b.length + 1) { it }
        for (i in a.indices) {
            val curr = IntArray(b.length + 1)
            curr[0] = i + 1
            for (j in b.indices) {
                val cost = if (a[i] == b[j]) 0 else 1
                curr[j + 1] = minOf(
                    curr[j] + 1,
                    prev[j + 1] + 1,
                    prev[j] + cost
                )
            }
            prev = curr
        }
        return prev[b.length]
    }

    private fun hasDirectBaseHandleMatch(uAlpha: String, uCollapsed: String): Boolean {
        if (uAlpha.isEmpty()) return false
        for (base in baseHandlesLower) {
            val baseAlpha = base.replace(Regex("[^a-z0-9]"), "")
            if (baseAlpha.isEmpty()) continue
            val baseCollapsed = collapseRepeats(baseAlpha)
            if (uAlpha == baseAlpha || baseAlpha in uAlpha) return true
            if (uCollapsed.length >= 4 && baseCollapsed.length >= 4 &&
                (baseCollapsed == uCollapsed || baseCollapsed in uCollapsed)
            ) {
                return true
            }
        }
        return false
    }

    fun evaluate(username: String, displayName: String, bio: String = ""): Pair<String, String> {
        val cleanName = displayName
            .replace(Regex("\\(@[^)]+\\)"), "")
            .replace(Regex("•\\s*Instagram.*", RegexOption.IGNORE_CASE), "")
            .replace(Regex("^TikTok['’]ta\\s+", RegexOption.IGNORE_CASE), "")
            .replace(Regex("(?:[|\\-–—•]\\s*)?(?:on\\s*TikTok|TikTok['’]ta)\\s*$", RegexOption.IGNORE_CASE), "")
            .replace(Regex("(?:[|\\-–—•]\\s*)?(?:Facebook|Instagram|TikTok)\\s*$", RegexOption.IGNORE_CASE), "")
            .trim(' ', '-', '–', '—', '•', '|', '/')
        val nameLower = normalizeText(cleanName.replace(Regex("\\bT\\.\\s*C\\.?", RegexOption.IGNORE_CASE), "TC"))
        val uLower = normalizeText(username).trim('@', '/', ' ')
        val uAlpha = uLower.replace(Regex("[^a-z0-9]"), "")
        val uCollapsed = collapseRepeats(uAlpha)
        val bioLower = normalizeText(bio)

        val nameWords = tokenize(nameLower)
        val bioWords = tokenize(bioLower)

        val hasFirst = nameWords.any { it in firstNames } ||
            firstNames.any { it in uLower } ||
            bioWords.any { it in firstNames }
        val hasLast = nameWords.any { it in lastNames } ||
            lastNames.any { it in uLower } ||
            bioWords.any { it in lastNames }

        val defInBio = bioWords.any { it in defamation }
        val hasDef = nameWords.any { it in defamation } ||
            defamation.any { it in uLower } ||
            defInBio
        if (hasDef && (hasFirst || hasLast)) {
            val loc = if (defInBio) " (Biyografi)" else ""
            return AccountStatus.SUSPICIOUS to "İftira / Karalama Saldırısı$loc: '${cleanName.ifBlank { username }}'"
        }

        if (nameLower.isNotBlank()) {
            if (fullNamesLower.any { it in nameLower }) {
                return AccountStatus.SUSPICIOUS to "Profil adı doğrudan hedef adı içeriyor ('$cleanName')"
            }
            if (nameWords.any { it in firstNames } && nameWords.any { it in lastNames }) {
                return AccountStatus.SUSPICIOUS to "Profil adında hem ad hem soyad geçiyor ('$cleanName')"
            }
        }

        val bioHasFull = bioLower.isNotBlank() && (
            fullNamesLower.any { it in bioLower } ||
                (bioWords.any { it in firstNames } && bioWords.any { it in lastNames })
            )
        if (bioHasFull) {
            return AccountStatus.SUSPICIOUS to "Profil biyografisinde hedef ad geçiyor ('${cleanName.ifBlank { username }}')"
        }

        val directBaseMatch = hasDirectBaseHandleMatch(uAlpha, uCollapsed)

        // Başlıktaki ünvanları ("Polis", "T.C.", "Resmi" vb.) ayıklayarak gerçek ad/soyad değerlendirmesi yap
        val effectiveWords = nameWords.dropWhile { it in titles }
        if (effectiveWords.size >= 2 && !directBaseMatch) {
            val firstW = effectiveWords.first()
            val lastW = effectiveWords.last()
            if (firstW !in firstNames && lastW !in lastNames && effectiveWords.none { it in lastNames }) {
                return AccountStatus.IGNORED_INNOCENT to "Farklı kişi ('$cleanName')"
            }
            if (firstW in firstNames && lastW !in lastNames) {
                val hasLastInU = lastNames.any { it in uLower }
                if (!hasLastInU) {
                    return AccountStatus.IGNORED_INNOCENT to "Farklı soyad ('$cleanName')"
                }
            }
            if (firstW !in firstNames && (lastW in lastNames || effectiveWords.any { it in lastNames })) {
                return AccountStatus.IGNORED_INNOCENT to "Soyadı benzerliği, farklı ad ('$cleanName')"
            }
        }

        for (base in baseHandlesLower) {
            val baseAlpha = base.replace(Regex("[^a-z0-9]"), "")
            if (baseAlpha.isEmpty()) continue
            val baseCollapsed = collapseRepeats(baseAlpha)
            if (uAlpha == baseAlpha || baseAlpha in uAlpha) {
                return AccountStatus.SUSPICIOUS to "Rumuz taklidi (@$username ≈ $base)"
            }
            if (uCollapsed.length >= 4 && baseCollapsed.length >= 4 &&
                (baseCollapsed == uCollapsed || baseCollapsed in uCollapsed)
            ) {
                return AccountStatus.SUSPICIOUS to "Harf tekrarı taklidi (@$username ≈ $base)"
            }
            if (uAlpha.isNotEmpty() && uAlpha in baseAlpha && uAlpha.length >= maxOf(4, baseAlpha.length - 2)) {
                return AccountStatus.SUSPICIOUS to "Harf eksiltme taklidi (@$username ≈ $base)"
            }
            val validPrefix = (uAlpha.isNotEmpty() && uAlpha[0] == baseAlpha[0]) ||
                keywordsLower.any { it.isNotEmpty() && uAlpha.startsWith(it) } ||
                baseAlpha in uAlpha
            if (validPrefix && uAlpha.length >= 4 && levenshtein(uAlpha, baseAlpha) <= 2) {
                return AccountStatus.SUSPICIOUS to "Benzer harfli taklit (@$username ≈ $base)"
            }
        }

        if (effectiveWords.size == 1 && effectiveWords[0] in firstNames) {
            return AccountStatus.SUSPICIOUS to "Profil adı hedef adla başlıyor ('$cleanName')"
        }

        return if (!hasFirst) {
            AccountStatus.IGNORED_INNOCENT to "Hedef ad veya rumuz eşleşmesi yok"
        } else {
            AccountStatus.NEW to "İnceleme bekliyor"
        }
    }

    companion object {
        /**
         * Locale-independent Turkish-aware text normalization.
         * Handles Locale("tr", "TR") dotless-i ('I' -> 'ı') and Locale.ROOT combining-dot ('İ' -> "i\u0307")
         * identically across all device locales.
         */
        fun normalizeText(input: String): String {
            if (input.isBlank()) return ""
            val nfc = Normalizer.normalize(input.trim(), Normalizer.Form.NFC)
            val prefolded = StringBuilder(nfc.length)
            for (ch in nfc) {
                when (ch) {
                    'ı', 'I', 'İ' -> prefolded.append('i')
                    'ç', 'Ç' -> prefolded.append('c')
                    'ğ', 'Ğ' -> prefolded.append('g')
                    'ö', 'Ö' -> prefolded.append('o')
                    'ş', 'Ş' -> prefolded.append('s')
                    'ü', 'Ü' -> prefolded.append('u')
                    else -> prefolded.append(ch)
                }
            }
            val nfd = Normalizer.normalize(prefolded.toString(), Normalizer.Form.NFD)
            val cleaned = StringBuilder(nfd.length)
            for (ch in nfd) {
                if (Character.getType(ch) != Character.NON_SPACING_MARK.toInt()) {
                    cleaned.append(ch)
                }
            }
            return cleaned.toString().lowercase(Locale.ROOT)
        }
    }
}
