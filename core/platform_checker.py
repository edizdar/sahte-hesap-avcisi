"""
Asenkron Platform Denetleyici Modülü
Belirlenen kullanıcı adlarını Instagram, X (Twitter), TikTok, Facebook, Telegram,
YouTube, Threads, GitHub vb. platformlarda doğrudan ve akıllı başlık/meta kontrolüyle tarar.
"""

import asyncio
import re
import unicodedata
from typing import Dict, Optional, List
from urllib.parse import parse_qs, urlparse
import httpx
from bs4 import BeautifulSoup


def _norm_lower(value: str) -> str:
    """Türkçe İ/I/ı/i, eğik kesme işareti (’) ve NFC/NFD farklarını normalleştirerek küçük harfe çevirir."""
    if not value:
        return ""
    nfc = unicodedata.normalize("NFC", str(value))
    return nfc.replace("İ", "i").replace("I", "i").replace("ı", "i").replace("\u2019", "'").lower().replace("\u0307", "")


def _contains_any(norm_text: str, markers) -> bool:
    return any(_norm_lower(m) in norm_text for m in markers)


def _safe_title_text(soup: BeautifulSoup) -> str:
    if soup.title is None:
        return ""
    return soup.title.get_text(" ", strip=True)


class PlatformChecker:
    def __init__(
        self,
        concurrency: int = 8,
        timeout: float = 5.0,
        enabled_platforms: Optional[Dict[str, bool]] = None,
    ):
        self.concurrency = max(1, int(concurrency))
        self.semaphore = asyncio.Semaphore(self.concurrency)
        self.timeout = max(1.0, float(timeout))
        self.enabled_platforms = enabled_platforms if enabled_platforms is not None else {}
        self._client: Optional[httpx.AsyncClient] = None
        # Platformların bot engellerini aşmak ve açık meta etiketlerini almak için crawler UA
        self.crawler_headers = {
            "User-Agent": "facebookexternalhit/1.1;line-poker/1.0",
            "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        }
        self.browser_headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        }

    async def __aenter__(self) -> "PlatformChecker":
        limits = httpx.Limits(
            max_connections=self.concurrency * 2,
            max_keepalive_connections=self.concurrency,
        )
        self._client = httpx.AsyncClient(
            timeout=self.timeout,
            follow_redirects=True,
            limits=limits,
        )
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    async def _get(self, url: str, headers: Dict[str, str]) -> httpx.Response:
        # Paylaşımlı istemcide çerez birikmesini ve hız limiti tetiklenmesini önle
        if self._client is not None:
            self._client.cookies.clear()
            resp = await self._client.get(url, headers=headers)
            self._client.cookies.clear()
            return resp
        async with httpx.AsyncClient(timeout=self.timeout, follow_redirects=True) as client:
            return await client.get(url, headers=headers)

    def _is_enabled(self, key: str) -> bool:
        if not self.enabled_platforms:
            return True
        return bool(self.enabled_platforms.get(key, False))

    async def check_by_platform(self, platform_name: str, username: str, url: str = "") -> Optional[Dict]:
        """Verilen platform adına göre tek bir hesabı yeniden doğrular."""
        plat = _norm_lower(platform_name).strip()
        if plat == "facebook" and url and ("profile.php" in url.lower() or "/people/" in url.lower()):
            return await self.check_facebook(username, url_override=url)
        mapping = {
            "instagram": self.check_instagram,
            "x (twitter)": self.check_x,
            "x_twitter": self.check_x,
            "x": self.check_x,
            "twitter": self.check_x,
            "tiktok": self.check_tiktok,
            "pinterest": self.check_pinterest,
            "snapchat": self.check_snapchat,
            "facebook": self.check_facebook,
            "telegram": self.check_telegram,
            "threads": self.check_threads,
            "youtube": self.check_youtube,
            "github": self.check_github,
        }
        fn = mapping.get(plat)
        if not fn:
            return None
        return await fn(username)

    async def check_all_platforms(self, username: str) -> List[Dict]:
        """Bir kullanıcı adı varyasyonunu etkin olan platformlarda test eder."""
        platform_methods = [
            ("instagram", self.check_instagram),
            ("x_twitter", self.check_x),
            ("tiktok", self.check_tiktok),
            ("pinterest", self.check_pinterest),
            ("snapchat", self.check_snapchat),
            ("facebook", self.check_facebook),
            ("telegram", self.check_telegram),
            ("threads", self.check_threads),
            ("youtube", self.check_youtube),
            ("github", self.check_github),
        ]
        tasks = [fn(username) for key, fn in platform_methods if self._is_enabled(key)]
        if not tasks:
            return []
        results = await asyncio.gather(*tasks, return_exceptions=True)
        found = []
        for r in results:
            if isinstance(r, dict) and r.get("exists"):
                found.append(r)
        return found

    @staticmethod
    def _missing_result(platform: str, clean: str, confirmed: bool) -> Dict:
        return {
            "platform": platform,
            "username": clean,
            "exists": False,
            "confirmed_missing": confirmed,
        }

    async def check_instagram(self, username: str) -> Dict:
        clean = (username or "").strip("@/ ")
        if not clean:
            return self._missing_result("Instagram", "", False)
        url = f"https://www.instagram.com/{clean}/"
        async with self.semaphore:
            try:
                resp = await self._get(url, headers=self.crawler_headers)
                if "/accounts/login" in str(resp.url).lower():
                    return self._missing_result("Instagram", clean, False)
                if resp.status_code in (403, 429):
                    return self._missing_result("Instagram", clean, False)
                if resp.status_code == 404:
                    return self._missing_result("Instagram", clean, True)
                if resp.status_code == 200:
                    soup = BeautifulSoup(resp.text, "html.parser")
                    og_title = soup.find("meta", property="og:title")
                    if og_title and og_title.get("content"):
                        content = str(og_title.get("content") or "").strip()
                        c_lower = _norm_lower(content)
                        clean_low = _norm_lower(clean)
                        is_login_title = any(m in c_lower for m in ("login", "giriş yap", "sign up", "kaydol"))
                        has_handle = (
                            f"(@{clean_low})" in c_lower
                            or bool(re.search(rf"(?<![a-z0-9_.])@{re.escape(clean_low)}(?![a-z0-9_.])", c_lower))
                        )
                        if not is_login_title and has_handle:
                            og_desc = soup.find("meta", property="og:description")
                            desc = str(og_desc.get("content") or "").strip() if og_desc else ""
                            display = content.split("(@")[0].strip() if "(@" in content else content
                            return {
                                "platform": "Instagram",
                                "username": clean,
                                "url": url,
                                "exists": True,
                                "confirmed_missing": False,
                                "display_name": display,
                                "bio": desc,
                            }
                    low = _norm_lower(resp.text)
                    missing_markers = (
                        "page isn't available",
                        "sayfa bulunamadı",
                        "bu sayfaya ulaşılamıyor",
                        "sayfaya ulaşılamıyor",
                        "page not found",
                        "the link you followed may be broken",
                        "bağlantı bozuk olabilir",
                    )
                    if _contains_any(low, missing_markers):
                        return self._missing_result("Instagram", clean, True)
                    return self._missing_result("Instagram", clean, False)
            except Exception:
                pass
        return self._missing_result("Instagram", clean, False)

    async def check_x(self, username: str) -> Dict:
        clean = (username or "").strip("@/ ")
        if not clean:
            return self._missing_result("X (Twitter)", "", False)
        url = f"https://x.com/{clean}"
        async with self.semaphore:
            try:
                resp = await self._get(url, headers=self.crawler_headers)
                if "/i/flow/login" in str(resp.url).lower() or "/login" in str(resp.url).lower():
                    return self._missing_result("X (Twitter)", clean, False)
                if resp.status_code in (403, 429):
                    return self._missing_result("X (Twitter)", clean, False)
                if resp.status_code == 404:
                    return self._missing_result("X (Twitter)", clean, True)
                if resp.status_code == 200:
                    low = _norm_lower(resp.text)
                    if any(m in low for m in ("this account doesn't exist", "this account doesn’t exist", "hesap mevcut değil")):
                        return self._missing_result("X (Twitter)", clean, True)
                    if len(resp.text) > 5000:
                        soup = BeautifulSoup(resp.text, "html.parser")
                        title = _safe_title_text(soup) or clean
                        t_low = _norm_lower(title)
                        if t_low in ("x", "twitter", "profil / x", "profile / x") or "log in" in t_low or "giriş yap" in t_low:
                            return self._missing_result("X (Twitter)", clean, False)
                        return {
                            "platform": "X (Twitter)",
                            "username": clean,
                            "url": url,
                            "exists": True,
                            "confirmed_missing": False,
                            "display_name": title,
                            "bio": "",
                        }
            except Exception:
                pass
        return self._missing_result("X (Twitter)", clean, False)

    async def check_tiktok(self, username: str) -> Dict:
        clean = (username or "").strip("@/ ")
        if not clean:
            return self._missing_result("TikTok", "", False)
        url = f"https://www.tiktok.com/@{clean}"
        async with self.semaphore:
            try:
                resp = await self._get(url, headers=self.crawler_headers)
                if "/login" in str(resp.url).lower():
                    return self._missing_result("TikTok", clean, False)
                if resp.status_code in (403, 429):
                    return self._missing_result("TikTok", clean, False)
                if resp.status_code == 404:
                    return self._missing_result("TikTok", clean, True)
                if resp.status_code == 200:
                    soup = BeautifulSoup(resp.text, "html.parser")
                    og_title = soup.find("meta", property="og:title")
                    content = str(og_title.get("content") or "").strip() if og_title else ""
                    c_lower = _norm_lower(content)
                    body_low = _norm_lower(resp.text)
                    missing_tiktok = (
                        "discover profiles", "profilleri keşfetmek", "tiktok'u ziyaret edin",
                        "sayfa bulunamadı", "couldn't find this account", "bu hesap bulunamadı",
                        "hesap bulunamadı", "video kullanılamıyor", "page not available",
                    )
                    if (content and _contains_any(c_lower, missing_tiktok)) or _contains_any(
                        body_low, ("couldn't find this account", "bu hesap bulunamadı")
                    ):
                        return self._missing_result("TikTok", clean, True)
                    generic_tiktok = (
                        "tiktok", "tiktok - make your day", "make your day",
                        "log in", "giriş yap", "sign up", "kaydol",
                    )
                    if not content or c_lower in generic_tiktok or any(
                        g in c_lower for g in ("make your day", "log in", "giriş yap", "sign up", "kaydol")
                    ):
                        return self._missing_result("TikTok", clean, False)
                    desc_el = soup.find("meta", property="og:description")
                    desc = str(desc_el.get("content") or "").strip() if desc_el else ""
                    og_url_el = soup.find("meta", property="og:url")
                    og_url = _norm_lower(str(og_url_el.get("content") or "")) if og_url_el else ""
                    clean_low = _norm_lower(clean)
                    has_profile_signal = (
                        f"@{clean_low}" in c_lower
                        or f"@{clean_low}" in _norm_lower(desc)
                        or f"@{clean_low}" in og_url
                        or clean_low in c_lower
                        or "tiktok'ta" in c_lower
                        or "on tiktok" in c_lower
                        or "| tiktok" in c_lower
                    )
                    if has_profile_signal:
                        display = re.sub(r"\(@[^)]+\)", "", content)
                        display = re.sub(r"(?:TikTok['’]ta|on\s*TikTok|\|\s*TikTok)", "", display, flags=re.IGNORECASE).strip(" -•|")
                        return {
                            "platform": "TikTok",
                            "username": clean,
                            "url": url,
                            "exists": True,
                            "confirmed_missing": False,
                            "display_name": display,
                            "bio": desc,
                        }
                    return self._missing_result("TikTok", clean, False)
            except Exception:
                pass
        return self._missing_result("TikTok", clean, False)

    async def check_pinterest(self, username: str) -> Dict:
        clean = (username or "").strip("@/ ")
        if not clean:
            return self._missing_result("Pinterest", "", False)
        url = f"https://www.pinterest.com/{clean}/"
        async with self.semaphore:
            try:
                resp = await self._get(url, headers=self.browser_headers)
                if resp.status_code in (403, 429):
                    return self._missing_result("Pinterest", clean, False)
                if resp.status_code == 404:
                    return self._missing_result("Pinterest", clean, True)
                if resp.status_code == 200:
                    soup = BeautifulSoup(resp.text, "html.parser")
                    og_title = soup.find("meta", property="og:title")
                    content = str(og_title.get("content") or "").strip() if og_title else ""
                    c_lower = _norm_lower(content)
                    if _contains_any(c_lower, ("sayfa bulunamadı", "page not found")):
                        return self._missing_result("Pinterest", clean, True)
                    invalid_pin = {"pinterest", "error", "hata", "log in", "giriş yap"}
                    if content and c_lower not in invalid_pin:
                        clean_low = _norm_lower(clean)
                        if f"({clean_low})" in c_lower or "profile" in c_lower or "profil" in c_lower:
                            desc_el = soup.find("meta", property="og:description")
                            desc = str(desc_el.get("content") or "").strip() if desc_el else ""
                            return {
                                "platform": "Pinterest",
                                "username": clean,
                                "url": url,
                                "exists": True,
                                "confirmed_missing": False,
                                "display_name": content.replace("- Profile | Pinterest", "").replace("| Pinterest", "").strip(" -•|"),
                                "bio": desc,
                            }
                    return self._missing_result("Pinterest", clean, False)
            except Exception:
                pass
        return self._missing_result("Pinterest", clean, False)

    async def check_snapchat(self, username: str) -> Dict:
        clean = (username or "").strip("@/ ")
        if not clean:
            return self._missing_result("Snapchat", "", False)
        url = f"https://www.snapchat.com/add/{clean}"
        async with self.semaphore:
            try:
                resp = await self._get(url, headers=self.browser_headers)
                if resp.status_code in (403, 429):
                    return self._missing_result("Snapchat", clean, False)
                if resp.status_code == 404:
                    return self._missing_result("Snapchat", clean, True)
                if resp.status_code == 200:
                    soup = BeautifulSoup(resp.text, "html.parser")
                    og_title = soup.find("meta", property="og:title")
                    content = str(og_title.get("content") or "").strip() if og_title else ""
                    c_lower = _norm_lower(content)
                    if _contains_any(c_lower, ("not found", "bulunamadı")):
                        return self._missing_result("Snapchat", clean, True)
                    if (
                        content
                        and "snapchat" in c_lower
                        and c_lower not in ("snapchat", "add me on snapchat")
                        and "log in" not in c_lower
                        and "giriş yap" not in c_lower
                    ):
                        desc_el = soup.find("meta", property="og:description")
                        desc = str(desc_el.get("content") or "").strip() if desc_el else ""
                        return {
                            "platform": "Snapchat",
                            "username": clean,
                            "url": url,
                            "exists": True,
                            "confirmed_missing": False,
                            "display_name": re.sub(r"(?:Snapchat['’]te|on\s*Snapchat)", "", content, flags=re.IGNORECASE).strip(" -•|"),
                            "bio": desc,
                        }
            except Exception:
                pass
        return self._missing_result("Snapchat", clean, False)

    async def check_facebook(self, username: str, url_override: str = "") -> Dict:
        clean = (username or "").strip("@/ ")
        if not clean and not url_override:
            return self._missing_result("Facebook", "", False)
        url = url_override.strip() if url_override else f"https://www.facebook.com/{clean}"
        async with self.semaphore:
            try:
                resp = await self._get(url, headers=self.crawler_headers)
                resp_url_str = str(resp.url)
                resp_url_low = _norm_lower(resp_url_str)
                if any(marker in resp_url_low for marker in ("/login", "login.php", "/checkpoint")):
                    return self._missing_result("Facebook", clean, False)
                if resp.status_code in (403, 429):
                    return self._missing_result("Facebook", clean, False)
                if resp.status_code == 404:
                    return self._missing_result("Facebook", clean, True)
                if resp.status_code == 200:
                    low_body = _norm_lower(resp.text)
                    body_missing = (
                        "bu içerik şu anda kullanılamıyor",
                        "this content isn't available",
                        "content isn't available right now",
                        "sayfa bulunamadı",
                        "page not found",
                        "the link you followed may be broken",
                    )
                    soup = BeautifulSoup(resp.text, "html.parser")
                    title = _safe_title_text(soup)
                    og_title_el = soup.find("meta", property="og:title")
                    og_title = str(og_title_el.get("content") or "").strip() if og_title_el else ""
                    raw_title = title or og_title
                    title_lower = _norm_lower(raw_title)

                    if _contains_any(title_lower, ("sayfa bulunamadı", "page not found", "içerik şu anda kullanılamıyor", "content isn't available")):
                        return self._missing_result("Facebook", clean, True)
                    if _contains_any(low_body, body_missing):
                        return self._missing_result("Facebook", clean, True)

                    login_markers = ("giriş yap", "log in", "sign up", "kaydol", "security check", "güvenlik kontrolü")
                    if any(m in title_lower for m in login_markers):
                        return self._missing_result("Facebook", clean, False)

                    # "Erol Dizdar | Facebook" / "Erol Dizdar - Facebook" son ekini temizle
                    clean_title = re.sub(r"\s*(?:\||-)\s*facebook\s*$", "", raw_title, flags=re.IGNORECASE).strip()
                    clean_title_lower = _norm_lower(clean_title)
                    if clean_title and clean_title_lower not in ("facebook", "error", "hata", "mark zuckerberg"):
                        # Facebook nokta farklarını aynı profile yönlendirir; gerçek kanonik URL/kullanıcı adını kullan
                        og_url_el = soup.find("meta", property="og:url")
                        og_url_raw = str(og_url_el.get("content") or "").strip() if og_url_el else ""
                        og_url_parsed = urlparse(og_url_raw) if og_url_raw else None
                        og_url_path = (og_url_parsed.path.strip("/") if og_url_parsed else "")
                        og_url_valid = (
                            bool(og_url_raw)
                            and og_url_parsed is not None
                            and og_url_parsed.scheme.lower() in ("http", "https")
                            and bool(og_url_parsed.hostname)
                            and bool(og_url_path)
                            and not any(m in _norm_lower(og_url_raw) for m in ("/login", "login.php", "/checkpoint"))
                        )
                        if og_url_valid and og_url_path.lower() == "profile.php":
                            og_qs = parse_qs(og_url_parsed.query)
                            og_url_valid = any(k.lower() == "id" and v and v[0].strip() for k, v in og_qs.items())
                        if og_url_valid:
                            canon_url = og_url_raw
                        elif resp_url_str.startswith(("http://", "https://")):
                            canon_url = resp_url_str
                        else:
                            canon_url = url

                        canon_user = clean
                        parsed_canon = urlparse(canon_url)
                        c_path = parsed_canon.path.strip("/")
                        c_path_low = c_path.lower()
                        if c_path_low == "profile.php":
                            qs = parse_qs(parsed_canon.query)
                            fb_id = next(
                                (v[0].strip() for k, v in qs.items() if k.lower() == "id" and v and v[0].strip()),
                                "",
                            )
                            if fb_id:
                                canon_user = f"profile.php?id={fb_id}"
                                canon_url = f"https://www.facebook.com/profile.php?id={fb_id}"
                        elif c_path_low.startswith("people/"):
                            parts = [p for p in c_path.split("/") if p]
                            if len(parts) >= 3 and parts[-1].isdigit():
                                canon_user = f"profile.php?id={parts[-1]}"
                                canon_url = f"https://www.facebook.com/profile.php?id={parts[-1]}"
                            elif len(parts) >= 2:
                                canon_user = c_path
                        elif c_path:
                            canon_user = c_path.split("/")[0]

                        og_desc_el = soup.find("meta", property="og:description")
                        bio = str(og_desc_el.get("content") or "").strip() if og_desc_el else ""
                        return {
                            "platform": "Facebook",
                            "username": canon_user,
                            "url": canon_url,
                            "exists": True,
                            "confirmed_missing": False,
                            "display_name": clean_title,
                            "bio": bio,
                        }
                    return self._missing_result("Facebook", clean, False)
            except Exception:
                pass
        return self._missing_result("Facebook", clean, False)

    async def check_telegram(self, username: str) -> Dict:
        clean = (username or "").strip("@/ ")
        if not clean:
            return self._missing_result("Telegram", "", False)
        url = f"https://t.me/{clean}"
        async with self.semaphore:
            try:
                resp = await self._get(url, headers=self.crawler_headers)
                if resp.status_code in (403, 429):
                    return self._missing_result("Telegram", clean, False)
                if resp.status_code == 404:
                    return self._missing_result("Telegram", clean, True)
                if resp.status_code == 200 and "tgme_page_extra" in resp.text:
                    soup = BeautifulSoup(resp.text, "html.parser")
                    title_el = soup.find("div", class_="tgme_page_title")
                    desc_el = soup.find("div", class_="tgme_page_description")
                    title = title_el.text.strip() if title_el else clean
                    desc = desc_el.text.strip() if desc_el else ""
                    return {
                        "platform": "Telegram",
                        "username": clean,
                        "url": url,
                        "exists": True,
                        "confirmed_missing": False,
                        "display_name": title,
                        "bio": desc,
                    }
                if resp.status_code == 200:
                    return self._missing_result("Telegram", clean, True)
            except Exception:
                pass
        return self._missing_result("Telegram", clean, False)

    async def check_threads(self, username: str) -> Dict:
        clean = (username or "").strip("@/ ")
        if not clean:
            return self._missing_result("Threads", "", False)
        url = f"https://www.threads.net/@{clean}"
        async with self.semaphore:
            try:
                resp = await self._get(url, headers=self.crawler_headers)
                if resp.status_code in (403, 429):
                    return self._missing_result("Threads", clean, False)
                if resp.status_code == 404:
                    return self._missing_result("Threads", clean, True)
                if resp.status_code == 200:
                    soup = BeautifulSoup(resp.text, "html.parser")
                    og_title = soup.find("meta", property="og:title")
                    if og_title and og_title.get("content"):
                        content = str(og_title.get("content") or "").strip()
                        content_lower = _norm_lower(content)
                        if "giriş yap" not in content_lower and "log in" not in content_lower and f"@{_norm_lower(clean)}" in content_lower:
                            return {
                                "platform": "Threads",
                                "username": clean,
                                "url": url,
                                "exists": True,
                                "confirmed_missing": False,
                                "display_name": content,
                                "bio": "",
                            }
            except Exception:
                pass
        return self._missing_result("Threads", clean, False)

    async def check_youtube(self, username: str) -> Dict:
        clean = (username or "").strip("@/ ")
        if not clean:
            return self._missing_result("YouTube", "", False)
        url = f"https://www.youtube.com/@{clean}"
        async with self.semaphore:
            try:
                resp = await self._get(url, headers=self.crawler_headers)
                if resp.status_code in (403, 429):
                    return self._missing_result("YouTube", clean, False)
                if resp.status_code == 404:
                    return self._missing_result("YouTube", clean, True)
                if resp.status_code == 200 and ("channel-header" in resp.text or "og:title" in resp.text):
                    soup = BeautifulSoup(resp.text, "html.parser")
                    raw_title = _safe_title_text(soup)
                    title = raw_title.replace("- YouTube", "").strip() if raw_title else clean
                    if "404" not in title and _norm_lower(title) != "youtube":
                        return {
                            "platform": "YouTube",
                            "username": clean,
                            "url": url,
                            "exists": True,
                            "confirmed_missing": False,
                            "display_name": title,
                            "bio": "",
                        }
                    return self._missing_result("YouTube", clean, True)
            except Exception:
                pass
        return self._missing_result("YouTube", clean, False)

    async def check_github(self, username: str) -> Dict:
        clean = (username or "").strip("@/ ")
        if not clean:
            return self._missing_result("GitHub", "", False)
        url = f"https://github.com/{clean}"
        async with self.semaphore:
            try:
                resp = await self._get(url, headers={"User-Agent": "Mozilla/5.0"})
                if resp.status_code in (403, 429):
                    return self._missing_result("GitHub", clean, False)
                if resp.status_code == 404:
                    return self._missing_result("GitHub", clean, True)
                if resp.status_code == 200:
                    soup = BeautifulSoup(resp.text, "html.parser")
                    title = _safe_title_text(soup) or clean
                    return {
                        "platform": "GitHub",
                        "username": clean,
                        "url": url,
                        "exists": True,
                        "confirmed_missing": False,
                        "display_name": title,
                        "bio": "",
                    }
            except Exception:
                pass
        return self._missing_result("GitHub", clean, False)
