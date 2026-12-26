"""
Akıllı İsim ve Taklit Eşleştirme Modülü (Name & Impersonation Matcher)
Taranan profillerin kullanıcı adı ve görünen adını (Display Name) analiz ederek:
- Gerçek taklitçileri (Örn: "Ahmet Yılmaz", "Resmi Ahmet Yılmaz", "ayil.lmaz" vb.) KESİNLİKLE kaçırmadan tespit eder.
- Tamamen farklı ve masum kişileri / işletmeleri (Örn: Mehmet Yılmaz, beach. com, Ali Yılmaz, TC Elif Yılmaz)
  otomatik olarak ayıklar ve şüpheli listesinden çıkarır.
"""

import re
import unicodedata
from typing import List, Dict, Tuple


_TR_FOLD_MAP = str.maketrans({
    "ç": "c", "Ç": "c",
    "ğ": "g", "Ğ": "g",
    "ı": "i", "I": "i", "İ": "i",
    "ö": "o", "Ö": "o",
    "ş": "s", "Ş": "s",
    "ü": "u", "Ü": "u",
})


def _normalize_text(text: str) -> str:
    """Türkçe büyük/küçük harf (İ/I/ı/i) ve NFC/NFD Unicode farklarını güvenle normalleştirir."""
    if not text:
        return ""
    nfc = unicodedata.normalize("NFC", str(text))
    folded = nfc.translate(_TR_FOLD_MAP)
    nfkd = unicodedata.normalize("NFKD", folded)
    stripped = "".join(ch for ch in nfkd if unicodedata.category(ch) != "Mn")
    return stripped.lower().strip()


def _tokenize(text: str) -> List[str]:
    """Metni alt çizgiyi (_) de ayırıcı sayarak kelimelere böler; 'T.C.' kısaltmasını birleştirir."""
    norm = _normalize_text(text)
    if not norm:
        return []
    norm = re.sub(r"\bt\s*\.\s*c\.?\b", "tc", norm)
    return re.findall(r"[^\W_]+", norm, flags=re.UNICODE)


class NameMatcher:
    def __init__(self, full_names: List[str], base_handles: List[str], context_keywords: List[str] = None):
        self.full_names = [_normalize_text(n) for n in (full_names or []) if n is not None and _normalize_text(n)]
        self.base_handles = [
            _normalize_text(h).strip("@/ ")
            for h in (base_handles or [])
            if h is not None and _normalize_text(h).strip("@/ ")
        ]
        self._base_alnum = [re.sub(r"[^a-z0-9]", "", h) for h in self.base_handles]
        self._base_alnum = [b for b in self._base_alnum if len(b) >= 3]
        self.context_keywords = [
            _normalize_text(k)
            for k in (context_keywords or [])
            if k is not None and _normalize_text(k)
        ]

        # Temel ad ve soyad parçaları + hedef bazında (ad, soyad) çiftleri
        self.target_first_names = set()
        self.target_last_names = set()
        self.target_name_pairs: List[Tuple[str, str]] = []
        for fn in self.full_names:
            parts = _tokenize(fn)
            if len(parts) >= 2:
                self.target_first_names.add(parts[0])
                self.target_last_names.add(parts[-1])
                self.target_name_pairs.append((parts[0], parts[-1]))
                for mid in parts[1:-1]:
                    self.target_first_names.add(mid)
                    self.target_name_pairs.append((mid, parts[-1]))
            elif len(parts) == 1:
                self.target_first_names.add(parts[0])

        # Baş unvanlar (TC, Av, Dr, Polis vb. — normalleştirilmiş)
        self.titles_and_prefixes = {
            "tc", "av", "avukat", "dr", "doktor", "prof", "doc",
            "resmi", "official", "real", "the", "iam", "polis", "emekli", "yedek", "yeni"
        }

        # Kişi adı olmayan genel/taklit hesap tanımlayıcı kelimeler
        self.generic_profile_words = {
            "resmi", "official", "yedek", "yeni", "hesap", "hesabi", "profil", "profile",
            "sayfa", "sayfasi", "page", "account", "backup", "fan", "vip", "real", "admin",
            "orijinal", "original", "gercek", "tr", "turkiye", "the", "iam", "im",
        }

        # İtibar suikastı, iftira ve karalama kelimeleri (normalleştirilmiş)
        # Kök eşleşmesi güvenli kelimeler (Türkçe ek almış halleri de yakalar: dolandırıcıdır, ifşaları vb.)
        self.defamation_stems = {
            "sapik", "dolandirici", "sahtekar", "hirsiz", "ifsa", "itiraf",
            "rezil", "pislik", "magdur", "taciz", "iftira",
        }
        # Geniş anlamlı kelimeler (tam kelime eşleşmesi ile yanlış pozitifleri önler)
        self.defamation_exact = {
            "yalan", "yalanlari", "gercekler", "sahte", "tehlike", "tehlikeli",
        }
        self.defamation_keywords = self.defamation_stems | self.defamation_exact

        # Ticari, işletme veya bot göstergeleri
        self.commercial_terms = {
            "com", "net", "org", "beach", "hotel", "cafe", "resort", "store", "shop",
            "boutique", "butik", "club", "bar", "ajans", "medya", "tasarim", "insaat"
        }

        # Bilinen farklı ilk isimler (normalleştirilmiş; hedef isimlerle çakışanlar hariç tutulur)
        self.known_different_first_names = {
            # Kadın isimleri
            "esra", "emel", "elif", "ela", "denis", "sanela", "pinar", "pelin", "kubra",
            "eda", "ayse", "fatma", "zeynep", "merve", "ozge", "ebru",
            "gamze", "busra", "derya", "damla", "gul", "yasemin", "sevgi",
            "songul", "canan", "duygu", "hande", "ilknur", "selin", "seda", "serap",
            "tulay", "hilal", "asli", "dzenana", "paola", "maria", "anna",
            "elena", "sarah", "laura",
            # Erkek isimleri
            "deniz", "ahmet", "mehmet", "mustafa", "ali", "veli", "hasan", "huseyin",
            "ibrahim", "omer", "osman", "murat", "emre", "burak", "can", "cem", "kaan",
            "kerem", "hakan", "serkan", "volkan", "onur", "baris", "tolga", "yusuf",
            "kadir", "abdullah", "guillermo", "perez", "carlos", "david", "john", "michael",
            "goksel", "sabahudin", "suleyman", "senad", "sema", "simge"
        } - self.target_first_names

    def clean_display_name(self, display_name: str, username: str) -> str:
        """Sosyal medya başlıklarındaki platform gürültüsünü temizler."""
        if not display_name:
            return ""
        name = str(display_name)
        name = re.sub(r"\(@[^)]+\)", "", name)
        u_clean = (username or "").strip("@/ ")
        if u_clean:
            name = re.sub(rf"\(\s*@?{re.escape(u_clean)}\s*\)", "", name, flags=re.IGNORECASE)
        name = re.sub(r"[•|]\s*Instagram.*", "", name, flags=re.IGNORECASE)
        name = re.sub(r"[•|]\s*Threads.*", "", name, flags=re.IGNORECASE)
        name = re.sub(r"/\s*X$", "", name)
        name = re.sub(r"-\s*YouTube$", "", name, flags=re.IGNORECASE)
        name = re.sub(r"·\s*GitHub$", "", name, flags=re.IGNORECASE)
        name = re.sub(r"(?:on\s*TikTok|TikTok['’]ta|\|\s*TikTok)$", "", name, flags=re.IGNORECASE)
        name = re.sub(r"(?:\||-)\s*Facebook$", "", name, flags=re.IGNORECASE)
        name = re.sub(r"(?:-\s*Profil(?:e)?\s*(?:\|\s*Pinterest)?|\|\s*Pinterest)$", "", name, flags=re.IGNORECASE)
        name = re.sub(r"(?:on\s*Snapchat|Snapchat['’]te)$", "", name, flags=re.IGNORECASE)
        name = re.sub(r"\s+", " ", name)
        return name.strip(" -•|/")

    @staticmethod
    def levenshtein(s1: str, s2: str) -> int:
        """İki metin arasındaki Levenshtein (düzenleme) mesafesini hesaplar."""
        if len(s1) < len(s2):
            return NameMatcher.levenshtein(s2, s1)
        if len(s2) == 0:
            return len(s1)
        previous_row = list(range(len(s2) + 1))
        for i, c1 in enumerate(s1):
            current_row = [i + 1]
            for j, c2 in enumerate(s2):
                insertions = previous_row[j + 1] + 1
                deletions = current_row[j] + 1
                substitutions = previous_row[j] + (c1 != c2)
                current_row.append(min(insertions, deletions, substitutions))
            previous_row = current_row
        return previous_row[-1]

    def _has_defamation_in_words(self, token_list: List[str]) -> bool:
        for w in token_list:
            if w in self.defamation_exact:
                return True
            if any(w.startswith(stem) for stem in self.defamation_stems):
                return True
        return False

    def _matches_target_full_name_text(self, norm_text: str, token_list: List[str]) -> bool:
        if not norm_text:
            return False
        for fn in self.full_names:
            if re.search(rf"(?<!\w){re.escape(fn)}(?!\w)", norm_text):
                return True
        token_set = set(token_list)
        for first, last in self.target_name_pairs:
            if first in token_set and last in token_set:
                return True
        return False

    def evaluate(self, username: str, raw_display_name: str, bio: str = "") -> Tuple[str, str]:
        clean_name = self.clean_display_name(raw_display_name, username)
        name_lower = _normalize_text(clean_name)
        u_lower = _normalize_text(username).strip("@/ ")
        u_alphanumeric = re.sub(r"[^a-z0-9]", "", u_lower)
        bio_lower = _normalize_text(bio)
        bio_words = _tokenize(bio)
        words = _tokenize(clean_name)

        first_in_name = any(f in words for f in self.target_first_names)
        last_in_name = any(l in words for l in self.target_last_names)
        first_in_u = any(f in u_lower for f in self.target_first_names)
        last_in_u = any(l in u_lower for l in self.target_last_names)
        first_in_bio = any(f in bio_words for f in self.target_first_names)
        last_in_bio = any(l in bio_words for l in self.target_last_names)

        has_first_name = first_in_name or first_in_u or first_in_bio
        has_last_name = last_in_name or last_in_u or last_in_bio
        has_base_in_u = any(len(b) >= 4 and b in u_alphanumeric for b in self._base_alnum)
        has_full_pair_in_u = any(
            first in u_alphanumeric and last in u_alphanumeric
            for first, last in self.target_name_pairs
        )
        bio_has_full_name = self._matches_target_full_name_text(bio_lower, bio_words)
        target_names_label = ", ".join(sorted(self.target_first_names)).title()

        # ---------------------------------------------------------------------
        # KURAL 1: İTİBAR SUİKASTI & İFTİRA SALDIRISI (EN YÜKSEK ÖNCELİK)
        # ---------------------------------------------------------------------
        has_defamation_bio = self._has_defamation_in_words(bio_words)
        has_defamation = (
            self._has_defamation_in_words(words)
            or any(d in u_lower for d in self.defamation_keywords)
            or has_defamation_bio
        )
        if has_defamation and (has_first_name or has_last_name or has_base_in_u):
            loc = " (Biyografi)" if has_defamation_bio else ""
            return (
                "SUSPICIOUS",
                f"🚨 İFTİRA / KARALAMA SALDIRISI{loc}: '{clean_name or username}'"
            )

        # ---------------------------------------------------------------------
        # KURAL 2: HEDEF ADIN TAM EŞLEŞMESİ (AD + SOYAD)
        # ---------------------------------------------------------------------
        if name_lower and self._matches_target_full_name_text(name_lower, words):
            return (
                "SUSPICIOUS",
                f"Kuvvetli Şüphe: Profil adı doğrudan adınızı ('{clean_name}') içeriyor"
            )

        if bio_has_full_name:
            return (
                "SUSPICIOUS",
                f"Kuvvetli Şüphe: Profil biyografisinde hedef ad geçiyor ('{clean_name or username}')"
            )

        if has_full_pair_in_u:
            return (
                "SUSPICIOUS",
                f"Kuvvetli Şüphe: Kullanıcı adı (@{username}) hedef ad ve soyadı birlikte içeriyor"
            )

        # Baştaki unvan/bağlam ön eklerini ayıklayarak etkili isim kelimelerini çıkar
        leading_prefixes = self.titles_and_prefixes | set(self.context_keywords)
        effective_words = list(words)
        while len(effective_words) > 1 and effective_words[0] in leading_prefixes:
            effective_words.pop(0)

        is_generic_label_only = bool(words) and all(w in self.generic_profile_words for w in words)

        # ---------------------------------------------------------------------
        # KURAL 3: FARKLI ŞAHIS VEYA TİCARİ İŞLETME ELEMESİ (MASUM AYIKLAMA)
        # Profil adı açıkça farklı bir şahsa veya ticari işletmeye aitse:
        # ---------------------------------------------------------------------
        if name_lower and words and not is_generic_label_only:
            # A) Ticari veya alakasız işletme kelimesi var mı? (Örn: beach. com)
            if any(term in words for term in self.commercial_terms):
                if not has_first_name and not has_base_in_u:
                    return (
                        "IGNORED_INNOCENT",
                        f"Farklı İşletme / Web Sayfası: '{clean_name}'"
                    )

            candidate_first_name = effective_words[0]

            # C) Kişinin iki veya daha fazla kelimelik tam adı varsa:
            if len(effective_words) >= 2:
                first_w = candidate_first_name
                last_w = effective_words[-1]

                # 1. Ne adı hedef adınız ne de soyadı hedef soyadınız ise (ve kullanıcı adı hedef rumuzu içermiyorsa):
                # Örn: Ediz Balota, Ediz Yesilkaya, Ediz Ada Dere, Joe Kewl, Edi darmawan
                if first_w not in self.target_first_names and last_w not in self.target_last_names and not has_base_in_u:
                    return (
                        "IGNORED_INNOCENT",
                        f"Farklı Birey: Ne adı ne de soyadı hedef kişiyle uyuşmuyor ('{clean_name}')"
                    )

                # 2. Adı hedef ad ama soyadı bu hedefin soyadı DEĞİLSE:
                if first_w in self.target_first_names:
                    expected_surnames = {l for f, l in self.target_name_pairs if f == first_w}
                    if expected_surnames and last_w not in expected_surnames:
                        if not last_in_u and not has_base_in_u:
                            return (
                                "IGNORED_INNOCENT",
                                f"Farklı Birey: Adı '{first_w.title()}' ancak soyadı farklı ('{clean_name}')"
                            )

                # 3. Soyadı hedef soyad ama ilk adı hedef ad DEĞİLSE:
                # Örn: Mehmet Yılmaz, Canan Yılmaz, Deniz Yılmaz
                if first_w not in self.target_first_names and (last_w in self.target_last_names or (has_last_name and not has_base_in_u)):
                    return (
                        "IGNORED_INNOCENT",
                        f"Farklı Birey: Soyadı benzerliği var ancak adı farklı ('{clean_name}')"
                    )

            # D) Tek kelimelik isimlerde bilinen farklı bir isim veya sadece soyadı benzerliği ise:
            if candidate_first_name not in self.target_first_names:
                if candidate_first_name in self.known_different_first_names and not has_base_in_u:
                    return (
                        "IGNORED_INNOCENT",
                        f"Farklı Birey: Profil adı '{clean_name}' (Hedef kişiyle uyuşmuyor)"
                    )
                if has_last_name and not has_first_name and not has_base_in_u and candidate_first_name not in self._base_alnum:
                    return (
                        "IGNORED_INNOCENT",
                        f"İsim Benzerliği: Sadece soyadı benziyor, adı '{clean_name}'"
                    )

        # ---------------------------------------------------------------------
        # KURAL 4: RUMUZ TAKLİDİ (TYPOSQUATTING) & ÇAPRAZ İSİM EŞLEŞMESİ KONTROLÜ
        # ---------------------------------------------------------------------
        is_handle_typo = False
        matching_base = ""
        u_collapsed = re.sub(r"(.)\1+", r"\1", u_alphanumeric)
        for base in self.base_handles:
            base_alphanumeric = re.sub(r"[^a-z0-9]", "", base)
            if len(base_alphanumeric) < 3:
                continue
            base_collapsed = re.sub(r"(.)\1+", r"\1", base_alphanumeric)

            # A) Birebir alfasayısal eşleşme (örn: ay.ilmaz, ay_ilmaz, a.y.ilmaz -> ayilmaz)
            if u_alphanumeric == base_alphanumeric:
                is_handle_typo = True
                matching_base = base
                break

            # B) Tam veya eklemeli eşleşme (örn: avukatayilmaz, ayilmaz06, 06ayilmaz)
            if base_alphanumeric in u_alphanumeric:
                is_handle_typo = True
                matching_base = base
                break

            # C) Harf tekrarları (ayil.lmaz -> ayilmaz, ayillmaz -> ayilmaz)
            if len(u_collapsed) >= 4 and len(base_collapsed) >= 4 and (base_collapsed == u_collapsed or base_collapsed in u_collapsed):
                is_handle_typo = True
                matching_base = base
                break

            # D) Karakter eksiltmeli benzerlik (örn: edizda, edzdar - en fazla 2 harf eksik)
            if u_alphanumeric in base_alphanumeric and len(u_alphanumeric) >= max(4, len(base_alphanumeric) - 2):
                is_handle_typo = True
                matching_base = base
                break

            # E) Levenshtein Düzenleme Mesafesi (Mesafe <= 2: edzidar, ed1zdar, edisdar)
            valid_prefix = (
                (bool(u_alphanumeric) and u_alphanumeric[0] == base_alphanumeric[0])
                or any(u_alphanumeric.startswith(k) for k in self.context_keywords)
                or (base_alphanumeric in u_alphanumeric)
            )
            if valid_prefix and len(u_alphanumeric) >= 4 and self.levenshtein(u_alphanumeric, base_alphanumeric) <= 2:
                is_handle_typo = True
                matching_base = base
                break

        # ÇAPRAZ EŞLEŞME: Rumuz taklidi + Hedef ad eşleşmesi
        if is_handle_typo:
            if first_in_name:
                return (
                    "SUSPICIOUS",
                    f"🚨 KRİTİK ÇAPRAZ EŞLEŞME: Rumuz (@{username}) '{matching_base}' varyasyonudur VE Profil Adı ('{clean_name}') adınızla ('{target_names_label}') birebir örtüşüyor!"
                )
            if first_in_u:
                return (
                    "SUSPICIOUS",
                    f"🚨 KRİTİK ÇAPRAZ EŞLEŞME: Rumuz (@{username}) '{matching_base}' varyasyonudur VE hedef adınızı ('{target_names_label}') içeriyor!"
                )
            matching_kw = next(
                (k for k in self.context_keywords if k in u_lower or k in words or k in bio_words),
                "",
            )
            if matching_kw:
                return (
                    "SUSPICIOUS",
                    f"🚨 BAĞLAMSAL ÇAPRAZ EŞLEŞME: Rumuz (@{username}) '{matching_base}' varyasyonudur ve meslek/şehir bağlamı ('{matching_kw}') içeriyor!"
                )
            return (
                "SUSPICIOUS",
                f"🚨 RUMUZ TAKLİDİ: Profil adı farklı/boş olsa bile @{username} rumuzu '{matching_base}' hedef rumuzunuzla neredeyse aynı (Typosquatting)"
            )

        # ---------------------------------------------------------------------
        # KURAL 5: Profil adı adınızla başlıyorsa (veya unvan/bağlam + hedef ad: "Resmi Ahmet", "Avukat Ahmet"):
        # ---------------------------------------------------------------------
        if effective_words and effective_words[0] in self.target_first_names:
            if len(effective_words) >= 2:
                candidate_last = effective_words[-1]
                expected_surnames = {l for f, l in self.target_name_pairs if f == effective_words[0]}
                if expected_surnames and candidate_last not in expected_surnames and not is_handle_typo and not last_in_u:
                    return (
                        "IGNORED_INNOCENT",
                        f"Farklı Birey: Adı '{effective_words[0].title()}' ancak soyadı farklı ('{clean_name}')"
                    )

            return (
                "SUSPICIOUS",
                f"Kuvvetli Şüphe: Profil adı doğrudan adınızla başlıyor ('{clean_name}')"
            )

        # Hedef kişiyle ilk ad veya hedef rumuz benzerliği yoksa (yalnızca soyadı benziyor veya hiçbiri uymuyorsa):
        if not has_first_name and not is_handle_typo:
            return (
                "IGNORED_INNOCENT",
                f"İsim Benzerliği: Sadece soyadı benziyor, hedef ad ('{target_names_label}') veya hedef rumuz bulunmuyor"
            )

        return ("NEW", "İnceleme Bekliyor (Profil adı belirtilmemiş)")


