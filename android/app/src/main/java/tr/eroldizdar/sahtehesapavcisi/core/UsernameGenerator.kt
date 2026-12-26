package tr.eroldizdar.sahtehesapavcisi.core

import java.text.Normalizer
import java.util.Locale

object UsernameGenerator {
    private val suffixes = listOf(
        "", "_", "__", ".", "1", "0", "01",
        "tr", "_tr", ".tr",
        "official", "_official", ".official",
        "resmi", "_resmi", ".resmi",
        "hesabi", "_hesabi",
        "real", "_real",
        "online", "vip", "fan",
        "_ifsa", ".ifsa", "_itiraf", ".itiraf"
    )

    private val deepExtraSuffixes = listOf(
        "2", "3", "34", "06", "5454",
        "yedek", "_yedek", ".yedek",
        "yeni", "_yeni",
        "hesap", "_hesap",
        "fanpage", "_fan"
    )

    private val prefixes = listOf(
        "", "_",
        "real_", "official_", "the_", "iam_", "resmi_",
        "sapik_", "dolandirici_", "ifsa_", "itiraf_"
    )

    private val charSubs = mapOf(
        'o' to listOf('0'),
        'l' to listOf('1', 'i'),
        'i' to listOf('1', 'l'),
        'e' to listOf('3'),
        's' to listOf('5'),
        'z' to listOf('2')
    )

    fun toAsciiLower(input: String): String {
        val normalized = Normalizer.normalize(input.trim(), Normalizer.Form.NFC)
        val sb = StringBuilder(normalized.length)
        for (ch in normalized) {
            if (Character.getType(ch) == Character.NON_SPACING_MARK.toInt()) {
                continue
            }
            when (ch) {
                'ç', 'Ç' -> sb.append('c')
                'ğ', 'Ğ' -> sb.append('g')
                'ı', 'I', 'İ' -> sb.append('i')
                'ö', 'Ö' -> sb.append('o')
                'ş', 'Ş' -> sb.append('s')
                'ü', 'Ü' -> sb.append('u')
                else -> sb.append(ch.toString().lowercase(Locale.ROOT))
            }
        }
        return sb.toString()
    }

    fun generate(
        baseHandles: List<String>,
        fullNames: List<String>,
        contextKeywords: List<String> = emptyList(),
        depth: String = "standard"
    ): List<String> {
        val normalizedDepth = depth.lowercase(Locale.ROOT).trim()
        val handles = baseHandles
            .map { toAsciiLower(it).trim('@', '/', ' ') }
            .filter { it.isNotBlank() }
        val names = fullNames.map { toAsciiLower(it) }.filter { it.isNotBlank() }
        val keywords = contextKeywords.map { toAsciiLower(it) }.filter { it.isNotBlank() }
        val candidates = LinkedHashSet<String>()

        for (kw in keywords) {
            for (h in handles) {
                if (h.startsWith(kw) || h.endsWith(kw)) continue
                candidates.add("$kw$h")
                candidates.add("${kw}_$h")
                candidates.add("$kw.$h")
                candidates.add("$h$kw")
                candidates.add("${h}_$kw")
                candidates.add("$h.$kw")
            }
            for (n in names) {
                val parts = n.split(Regex("\\s+")).filter { it.isNotBlank() }
                if (parts.size >= 2) {
                    val first = parts.first()
                    val last = parts.last()
                    candidates.add("$kw$first")
                    candidates.add("${kw}_$first")
                    candidates.add("$kw.$first")
                    candidates.add("$kw$first$last")
                    candidates.add("${kw}_${first}_$last")
                    candidates.add("$kw.$first.$last")
                }
            }
        }

        for (h in handles) {
            candidates.add(h)
            candidates.addAll(generateTypos(h))
            if (normalizedDepth == "standard" || normalizedDepth == "deep") {
                for (s in suffixes) {
                    if (s.isNotEmpty()) candidates.add("$h$s")
                }
                for (p in prefixes) {
                    if (p.isNotEmpty()) candidates.add("$p$h")
                }
                candidates.add("_${h}_")
            }
            if (normalizedDepth == "deep") {
                for (s in deepExtraSuffixes) {
                    candidates.add("$h$s")
                }
            }
        }

        for (n in names) {
            val parts = n.split(Regex("\\s+")).filter { it.isNotBlank() }
            if (parts.size >= 2) {
                val first = parts.first()
                val last = parts.last()
                val combos = listOf(
                    "$first$last",
                    "$first.$last",
                    "${first}_$last",
                    "${first[0]}.$last",
                    "${first[0]}_$last",
                    "${first[0]}$last",
                    "$last$first",
                    "$last.$first",
                    "${last}_$first"
                )
                candidates.addAll(combos)
                if (normalizedDepth == "standard" || normalizedDepth == "deep") {
                    for (c in combos.take(3)) {
                        for (s in listOf("_tr", "tr", "official", "_official", "resmi", "1", "54", "_54", ".54")) {
                            candidates.add("$c$s")
                        }
                    }
                }
                if (normalizedDepth == "deep") {
                    for (c in combos.take(3)) {
                        for (s in listOf("_yedek", "yedek", "_yeni", "5454")) {
                            candidates.add("$c$s")
                        }
                    }
                }
            }
        }

        return candidates.mapNotNull { raw ->
            val clean = toAsciiLower(raw).trim('.', '-', ' ')
            if (
                clean.length in 3..30 &&
                !clean.contains("..") &&
                clean.all { it in 'a'..'z' || it in '0'..'9' || it == '.' || it == '_' }
            ) {
                clean
            } else {
                null
            }
        }.distinct().sorted()
    }

    private fun generateTypos(handle: String): Set<String> {
        val out = HashSet<String>()
        for (i in handle.indices) {
            out.add(handle.substring(0, i) + handle[i] + handle.substring(i))
            if (handle.length > 3) {
                out.add(handle.removeRange(i, i + 1))
            }
        }
        for (i in 1 until handle.length) {
            val left = handle.substring(0, i)
            val right = handle.substring(i)
            out.add("$left.$right")
            out.add("${left}_$right")
            out.add("$left.${handle[i - 1]}$right")
            out.add("${left}_${handle[i - 1]}$right")
            out.add("$left.${handle[i]}$right")
            out.add("${left}_${handle[i]}$right")
        }
        for (i in 0 until handle.length - 1) {
            val arr = handle.toCharArray()
            val tmp = arr[i]
            arr[i] = arr[i + 1]
            arr[i + 1] = tmp
            out.add(String(arr))
        }
        for (num in listOf("54", "054", "1", "0", "01")) {
            out.add("$handle$num")
            out.add("${handle}_$num")
            out.add("$handle.$num")
            out.add("$num$handle")
            out.add("${num}_$handle")
        }
        for (i in handle.indices) {
            charSubs[handle[i]]?.forEach { sub ->
                out.add(handle.substring(0, i) + sub + handle.substring(i + 1))
            }
        }
        return out
    }
}
