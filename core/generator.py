"""
Varyasyon ve Typosquatting Üretici Modülü
Kullanıcının bilinen kullanıcı adları ve isimlerinden (ör. ayilmaz, ahmetyilmaz, Ahmet Yılmaz)
dolandırıcıların ve taklitçilerin ürettiği sahte hesap varyasyonlarını türetir.
Örnek: ayil.lmaz, ayil_maz, ahmet.yilmaz, ahmetyilmazr, ayilmazofficial, real_ayilmaz vb.
"""

from typing import Set, List
import itertools
import unicodedata

_TR_TRANS = str.maketrans({
    "ç": "c", "Ç": "c",
    "ğ": "g", "Ğ": "g",
    "ı": "i", "I": "i", "İ": "i",
    "ö": "o", "Ö": "o",
    "ş": "s", "Ş": "s",
    "ü": "u", "Ü": "u",
})


def _to_ascii_lower(value: str) -> str:
    if value is None:
        return ""
    nfc = unicodedata.normalize("NFC", str(value))
    folded = nfc.translate(_TR_TRANS)
    nfkd = unicodedata.normalize("NFKD", folded)
    stripped = "".join(ch for ch in nfkd if unicodedata.category(ch) != "Mn")
    return stripped.lower().strip()


class UsernamePermutationGenerator:
    def __init__(self, base_handles: List[str] = None, full_names: List[str] = None, context_keywords: List[str] = None):
        self.base_handles = [
            _to_ascii_lower(h).lstrip("@").strip()
            for h in (base_handles or [])
            if h is not None and _to_ascii_lower(h).lstrip("@").strip()
        ]
        self.full_names = [
            _to_ascii_lower(n)
            for n in (full_names or [])
            if n is not None and _to_ascii_lower(n)
        ]
        self.context_keywords = [
            _to_ascii_lower(k)
            for k in (context_keywords or [])
            if k is not None and _to_ascii_lower(k)
        ]

        # Yaygın taklit ekleri (Türkçe ve Global)
        self.suffixes = [
            "", "_", "__", ".", "1", "0", "01",
            "tr", "_tr", ".tr",
            "official", "_official", ".official",
            "resmi", "_resmi", ".resmi",
            "hesabi", "_hesabi",
            "real", "_real",
            "online", "vip", "fan",
            "_ifsa", ".ifsa", "_itiraf", ".itiraf"
        ]
        
        self.prefixes = [
            "", "_",
            "real_", "official_", "the_", "iam_", "resmi_",
            "sapik_", "dolandirici_", "ifsa_", "itiraf_"
        ]

        # Benzer karakterler / Leet / Homoglyph dönüşümleri
        self.char_subs = {
            'o': ['0'],
            'l': ['1', 'i'],
            'i': ['1', 'l'],
            'e': ['3'],
            's': ['5'],
            'z': ['2']
        }

    def generate(self, depth: str = "standard") -> Set[str]:
        """
        Derinliğe göre varyasyon listesi üretir:
        - quick: En bariz eklemeler, tek ayırıcılar ve temel isim kombinasyonları
        - standard: Harf çiftlemeleri, çoklu ayırıcılar, eksiltme/yer değiştirme, taklit ekleri
        - deep: standard + çift karakterli leet/homoglyph dönüşümleri ve ek kombinasyonlar
        """
        mode = (depth or "standard").strip().lower()
        if mode not in ("quick", "standard", "deep"):
            mode = "standard"

        candidates: Set[str] = set()

        # 0. Özel Bağlam Kelimeleri (avukat, ankara vb.) Kombinasyonları
        for kw in self.context_keywords:
            for handle in self.base_handles:
                # Aynı kelimeyi çiftlemeyi önle (Örn: avukat + avukatahmet -> avukatavukat yapma!)
                if handle.startswith(kw) or handle.endswith(kw):
                    continue
                candidates.add(f"{kw}{handle}")
                candidates.add(f"{kw}_{handle}")
                candidates.add(f"{kw}.{handle}")
                candidates.add(f"{handle}{kw}")
                candidates.add(f"{handle}_{kw}")
                candidates.add(f"{handle}.{kw}")

            for name in self.full_names:
                parts = name.split()
                if len(parts) >= 2:
                    first, last = parts[0], parts[-1]
                    # Sadece tam kelimelerle unvan kombinasyonu (avukatahmet, avukat_ahmetyilmaz vb.)
                    candidates.add(f"{kw}{first}")
                    candidates.add(f"{kw}_{first}")
                    candidates.add(f"{kw}.{first}")
                    candidates.add(f"{kw}{first}{last}")
                    candidates.add(f"{kw}_{first}_{last}")
                    candidates.add(f"{kw}.{first}.{last}")

        for handle in self.base_handles:
            # 1. Ham kullanıcı adı
            candidates.add(handle)

            # 2. Harf yinelemeleri ve araya ayırıcı sokma (Örn: ayil.lmaz, ayillmaz, ahmetyilmazr)
            if mode == "quick":
                candidates.update(self._generate_quick_typos(handle))
            else:
                candidates.update(self._generate_typos_and_separators(handle))

            # 3. Ön ek ve son ekler
            if mode in ("standard", "deep"):
                for s in self.suffixes:
                    if s:
                        candidates.add(f"{handle}{s}")
                for p in self.prefixes:
                    if p:
                        candidates.add(f"{p}{handle}")
                candidates.add(f"_{handle}_")

            # 4. Derin Leet / Homoglyph değişimleri (2 karakterli kombinasyonlar)
            if mode == "deep":
                candidates.update(self._generate_homoglyphs(handle))

        # 5. İsim-Soyisim kombinasyonları (Örn: "Ahmet Yılmaz" -> ahmet.yilmaz, ahmet_yilmaz, ahmetyilmaz, yilmazahmet, a.yilmaz)
        for name in self.full_names:
            parts = name.split()
            if len(parts) >= 2:
                first, last = parts[0], parts[-1]
                combos = [
                    f"{first}{last}",
                    f"{first}.{last}",
                    f"{first}_{last}",
                    f"{first[0]}.{last}",
                    f"{first[0]}_{last}",
                    f"{first[0]}{last}",
                    f"{last}{first}",
                    f"{last}.{first}",
                    f"{last}_{first}",
                ]
                if len(parts) >= 3:
                    mid = parts[1]
                    combos.extend([
                        "".join(parts),
                        ".".join(parts),
                        "_".join(parts),
                        f"{mid}{last}",
                        f"{mid}.{last}",
                        f"{mid}_{last}",
                    ])
                candidates.update(combos)
                if mode in ("standard", "deep"):
                    for combo in combos[:3]:
                        for s in ["_tr", "tr", "official", "_official", "resmi", "1", "54", "_54", ".54"]:
                            candidates.add(f"{combo}{s}")

        # 6. Rumuz + İsim Çapraz Kombinasyonları (Örn: ayilmazahmet, ayilmaz_ahmet, ahmetayilmaz, ahmetyilma)
        if mode in ("standard", "deep"):
            for name in self.full_names:
                parts = name.split()
                if len(parts) >= 2:
                    first, last = parts[0], parts[-1]
                    candidates.update([
                        f"{first[0]}{last}{first}",        # ayilmazahmet
                        f"{first[0]}_{last}_{first}",      # a_yilmaz_ahmet
                        f"{first[0]}.{last}.{first}",      # a.yilmaz.ahmet
                        f"{first}{last}{first[0]}",        # ahmetyilmaza
                        f"{first}_{last}_{first[0]}",      # ahmet_yilmaz_a
                        f"{first}.{last}.{first[0]}",      # ahmet.yilmaz.a
                    ])
            for handle in self.base_handles:
                for name in self.full_names:
                    parts = name.split()
                    if parts:
                        first = parts[0]
                        candidates.update([
                            f"{handle}{first}",
                            f"{handle}_{first}",
                            f"{handle}.{first}",
                            f"{first}{handle}",
                            f"{first}_{handle}",
                            f"{first}.{handle}",
                        ])
                        for num in ["54", "1", "_tr"]:
                            candidates.add(f"{handle}{first}{num}")
                            candidates.add(f"{first}{handle}{num}")

        # Temizlik ve filtreleme (baş/son '_' geçerli kullanıcı adı karakteridir, nokta ve tire temizlenir; '..' geçersizdir)
        valid_candidates = set()
        for c in candidates:
            c_clean = _to_ascii_lower(c).strip(".- ")
            # Sosyal medya kullanıcı adı kuralları: 3-30 karakter, ASCII a-z/0-9/./_, ardışık nokta yok, en az 1 harf/rakam
            if (
                3 <= len(c_clean) <= 30
                and c_clean.isascii()
                and ".." not in c_clean
                and any(ch.isalnum() for ch in c_clean)
                and all(ch.isalnum() or ch in "._" for ch in c_clean)
            ):
                valid_candidates.add(c_clean)

        return valid_candidates

    def _generate_quick_typos(self, handle: str) -> Set[str]:
        """Hızlı tarama için yalnızca en yaygın ayırıcı, çiftleme ve ek varyasyonları."""
        results: Set[str] = set()
        results.add(f"_{handle}")
        results.add(f"{handle}_")
        results.add(f"_{handle}_")
        for i in range(len(handle)):
            if handle[i].isalnum():
                results.add(handle[:i] + handle[i] + handle[i:])
        for i in range(1, len(handle)):
            results.add(f"{handle[:i]}.{handle[i:]}")
            results.add(f"{handle[:i]}_{handle[i:]}")
        for num in ("54", "1", "_tr", "_official", "_resmi"):
            results.add(f"{handle}{num}")
        return results

    def _generate_typos_and_separators(self, handle: str) -> Set[str]:
        """
        Gelişmiş harf tekrarları, hece/karakter aralarına nokta veya alt çizgi yerleştirme,
        çoklu ayırıcılar, karakter eksiltme, yer değiştirme ve plaka/sayı ekleri üretir.
        Örn: ayilmaz -> ayil.lmaz, ay.ilmaz, a.y.ilmaz, ay.il.maz, ayil_maz, ayillmaz, 54ayilmaz, ayilmaz54
        """
        results: Set[str] = set()

        # 1. Harf sonu veya içi çiftleme (ayilmaz -> ayillmaz, ahmetyilmazr)
        for i in range(len(handle)):
            doubled = handle[:i] + handle[i] + handle[i:]
            results.add(doubled)

        # 2. Tek ayırıcı (nokta ve alt tire) ve nokta + harf tekrarı (ayilmaz -> a.yilmaz, ay.ilmaz, ayil.lmaz)
        for i in range(1, len(handle)):
            results.add(f"{handle[:i]}.{handle[i:]}")
            results.add(f"{handle[:i]}_{handle[i:]}")
            # Hem nokta hem harf tekrarı: ayil.lmaz, ay.yilmaz vb.
            results.add(f"{handle[:i]}.{handle[i-1]}{handle[i:]}")
            results.add(f"{handle[:i]}_{handle[i-1]}{handle[i:]}")
            results.add(f"{handle[:i]}.{handle[i]}{handle[i:]}")
            results.add(f"{handle[:i]}_{handle[i]}{handle[i:]}")

        # 3. Çoklu ayırıcılar (İki nokta veya iki alt tire: e.d.izdar, ed.iz.dar, e.diz.dar, ed.izd.ar)
        for i in range(1, len(handle) - 1):
            for j in range(i + 1, min(len(handle), i + 4)):
                results.add(f"{handle[:i]}.{handle[i:j]}.{handle[j:]}")
                results.add(f"{handle[:i]}_{handle[i:j]}_{handle[j:]}")

        # 4. Karakter eksiltme (Omission typos: edzdar, edidar, edizar, edizda)
        for i in range(len(handle)):
            omitted = handle[:i] + handle[i+1:]
            if len(omitted) >= 3:
                results.add(omitted)

        # 5. Karakter yer değiştirme (Transposition typos: edzidar, eidzdar, edizadr)
        for i in range(len(handle) - 1):
            swapped = handle[:i] + handle[i+1] + handle[i] + handle[i+2:]
            results.add(swapped)

        # 6. Sık kullanılan sayı ve plaka ekleri (54, 054, 1, 0, 01)
        common_numbers = ["54", "054", "1", "0", "01"]
        for num in common_numbers:
            results.add(f"{handle}{num}")
            results.add(f"{handle}_{num}")
            results.add(f"{handle}.{num}")
            results.add(f"{num}{handle}")
            results.add(f"{num}_{handle}")

        # 7. Temel leet / benzer karakter varyasyonları (ay1lmaz, ahm3tyilmaz vb.)
        for i, char in enumerate(handle):
            if char in self.char_subs:
                for sub in self.char_subs[char]:
                    results.add(handle[:i] + sub + handle[i+1:])

        return results

    def _generate_homoglyphs(self, handle: str) -> Set[str]:
        results: Set[str] = set()
        # Bir veya iki karakteri dönüştürme (ahmetyilmaz -> ahm3tyilmaz, ahmety1lmaz)
        positions = [(i, self.char_subs[ch]) for i, ch in enumerate(handle) if ch in self.char_subs]
        for i, subs in positions:
            for sub in subs:
                results.add(handle[:i] + sub + handle[i+1:])
        # İki karakterli leet kombinasyonları (sayıyı dengeli tutarak)
        pair_count = 0
        for (i, subs_i), (j, subs_j) in itertools.combinations(positions, 2):
            for s1 in subs_i:
                for s2 in subs_j:
                    chars = list(handle)
                    chars[i] = s1
                    chars[j] = s2
                    results.add("".join(chars))
                    pair_count += 1
                    if pair_count >= 60:
                        return results
        return results

if __name__ == "__main__":
    import sys
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    gen = UsernamePermutationGenerator(
        base_handles=["ayilmaz", "ahmetyilmaz"],
        full_names=["Ahmet Yılmaz"]
    )
    res = gen.generate(depth="standard")
    print(f"Toplam üretilen varyasyon sayısı: {len(res)}")
    print("ayil.lmaz listede var mı?", "ayil.lmaz" in res)
    sample = sorted(list(res))[:25]
    print("Örnek 25 varyasyon:", sample)
