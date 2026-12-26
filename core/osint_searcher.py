"""
Arama Motoru OSINT Modülü
Kullanıcının tam adını ("Ahmet Yılmaz") veya ana rumuzlarını sosyal ağlarda arar.
Böylece kullanıcı adı bambaşka olsa bile profil adında veya biyografisinde
adınızı taklit eden hesapları da yakalar.
"""

import html
import httpx
from bs4 import BeautifulSoup
import urllib.parse
import re
import xml.etree.ElementTree as ET
from typing import List, Dict, Optional, Tuple


_GOOGLE_HOST_RE = re.compile(r"^(?:[a-z0-9-]+\.)?google\.[a-z]{2,3}(?:\.[a-z]{2})?$")


def _host_matches(host: str, domains: Tuple[str, ...]) -> bool:
    h = (host or "").lower().strip(".")
    return any(h == d or h.endswith("." + d) for d in domains)


def _unwrap_ddg_href(raw_href: str) -> str:
    href = (raw_href or "").strip()
    if not href:
        return ""
    if "uddg=" in href:
        parsed = urllib.parse.parse_qs(urllib.parse.urlparse(href).query)
        if "uddg" in parsed and parsed["uddg"]:
            href = parsed["uddg"][0].strip()
    if href.startswith("//"):
        href = "https:" + href
    return href


class OsintSearcher:
    def __init__(self, timeout: float = 8.0):
        self.timeout = max(1.0, float(timeout))
        self._client: Optional[httpx.Client] = None
        self.rate_limited = False
        self.error_count = 0
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Referer": "https://html.duckduckgo.com/",
            "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7"
        }

    def search_query(self, query: str) -> List[Dict]:
        url = "https://html.duckduckgo.com/html/"
        data = {"q": query}
        results = []
        try:
            client = self._client
            if client is not None:
                resp = client.post(url, data=data, headers=self.headers)
            else:
                with httpx.Client(timeout=self.timeout, follow_redirects=True) as tmp_client:
                    resp = tmp_client.post(url, data=data, headers=self.headers)
            if resp.status_code in (202, 403, 429):
                self.rate_limited = True
                return results
            if resp.status_code == 200:
                low_body = resp.text.lower()
                if any(
                    marker in low_body
                    for marker in (
                        "anomaly.js",
                        "anomaly-modal",
                        "unfortunately, bots use duckduckgo too",
                        "select all squares",
                    )
                ):
                    self.rate_limited = True
                    return results

                soup = BeautifulSoup(resp.text, "html.parser")
                seen_in_query = set()
                bodies = soup.find_all("div", class_="result__body")
                if bodies:
                    for body in bodies:
                        title_elem = body.find("a", class_="result__a") or body.find("a", class_="result__title") or body.find("h2")
                        snippet_elem = body.find("a", class_="result__snippet") or body.find(class_="result__snippet")
                        raw_href = ""
                        if snippet_elem and snippet_elem.name == "a" and snippet_elem.get("href"):
                            raw_href = snippet_elem.get("href", "")
                        elif title_elem and title_elem.name == "a" and title_elem.get("href"):
                            raw_href = title_elem.get("href", "")
                        elif title_elem:
                            a_inner = title_elem.find("a", href=True)
                            if a_inner:
                                raw_href = a_inner.get("href", "")

                        href = _unwrap_ddg_href(raw_href)
                        title = title_elem.get_text(" ", strip=True) if title_elem else ""
                        snippet = snippet_elem.get_text(" ", strip=True) if snippet_elem else ""
                        parsed_href = urllib.parse.urlparse(href) if href else None
                        if parsed_href and parsed_href.scheme in ("http", "https") and parsed_href.hostname and href not in seen_in_query:
                            seen_in_query.add(href)
                            results.append({
                                "url": href,
                                "title": title,
                                "snippet": snippet,
                            })
                else:
                    for link in soup.find_all("a", class_="result__snippet"):
                        href = _unwrap_ddg_href(link.get("href", ""))
                        parsed_href = urllib.parse.urlparse(href) if href else None
                        if parsed_href and parsed_href.scheme in ("http", "https") and parsed_href.hostname and href not in seen_in_query:
                            seen_in_query.add(href)
                            results.append({
                                "url": href,
                                "title": "",
                                "snippet": link.get_text(" ", strip=True),
                            })
        except Exception:
            self.error_count += 1
        return results

    def find_social_profiles(
        self,
        full_names: List[str],
        base_handles: List[str],
        enabled_platforms: Optional[Dict[str, bool]] = None,
    ) -> List[Dict]:
        """Sosyal medya platformları özelinde dork aramaları yapar."""
        self.rate_limited = False
        clean_names = [str(n).strip() for n in (full_names or []) if n is not None and str(n).strip()]
        clean_handles = [str(h).strip().lstrip("@") for h in (base_handles or []) if h is not None and str(h).strip().lstrip("@")]

        all_platform_dorks = [
            ("instagram", "Instagram", "site:instagram.com"),
            ("tiktok", "TikTok", "site:tiktok.com"),
            ("facebook", "Facebook", "site:facebook.com"),
            ("x_twitter", "X (Twitter)", "site:x.com OR site:twitter.com"),
            ("pinterest", "Pinterest", "site:pinterest.com"),
            ("snapchat", "Snapchat", "site:snapchat.com/add"),
            ("threads", "Threads", "site:threads.net"),
            ("youtube", "YouTube", "site:youtube.com"),
        ]
        if enabled_platforms is not None and len(enabled_platforms) > 0:
            platforms_dorks = [
                (name, dork) for key, name, dork in all_platform_dorks if enabled_platforms.get(key, False)
            ]
        else:
            platforms_dorks = [(name, dork) for _, name, dork in all_platform_dorks]

        if not platforms_dorks or (not clean_names and not clean_handles):
            return []

        detected = []
        seen_urls = set()

        def _record_items(platform_name: str, items: List[Dict], source: str):
            for item in items:
                item_url = item["url"]
                if item_url not in seen_urls and self._is_valid_profile_url(platform_name, item_url):
                    username = self._extract_username(platform_name, item_url)
                    if not username:
                        continue
                    seen_urls.add(item_url)
                    detected.append({
                        "platform": platform_name,
                        "username": username,
                        "url": item_url,
                        "display_name": item["title"],
                        "bio": item["snippet"],
                        "source": source,
                    })

        with httpx.Client(timeout=self.timeout, follow_redirects=True) as shared_client:
            self._client = shared_client
            try:
                # 1. Tam isim aramaları (Örn: site:instagram.com "Ahmet Yılmaz")
                for name in clean_names:
                    if self.rate_limited:
                        break
                    for platform_name, dork in platforms_dorks:
                        if self.rate_limited:
                            break
                        query = f'{dork} "{name}"'
                        _record_items(platform_name, self.search_query(query), "osint_search")

                # 2. Ana ve Taklit Rumuz Aramaları
                if clean_handles and not self.rate_limited:
                    search_handles = set(clean_handles[:6])
                    for h in clean_handles[:6]:
                        if len(h) >= 5:
                            search_handles.add(f"{h[:2]}.{h[2:]}")       # ed.izdar
                            search_handles.add(f"{h[:4]}.{h[4:]}")       # ediz.dar
                            search_handles.add(f"{h[:4]}.{h[3]}{h[4:]}") # ayil.lmaz
                            search_handles.add(f"{h[:2]}_{h[2:]}")       # ed_izdar
                            search_handles.add(f"{h[:4]}_{h[4:]}")       # ediz_dar
                            search_handles.add(f"{h[:4]}{h[3]}{h[4:]}")  # edizzdar

                    handles_list = sorted(search_handles)
                    for chunk_start in range(0, min(len(handles_list), 16), 8):
                        if self.rate_limited:
                            break
                        chunk = handles_list[chunk_start:chunk_start + 8]
                        handles_query = " OR ".join([f'"{h}"' for h in chunk])
                        for platform_name, dork in platforms_dorks:
                            if self.rate_limited:
                                break
                            if platform_name not in ("Instagram", "TikTok", "Facebook", "X (Twitter)"):
                                continue
                            query = f"{dork} ({handles_query})"
                            _record_items(platform_name, self.search_query(query), "osint_search")

                    # Çapraz Arama: Her hedef isim + taklit rumuz kombinasyonu
                    primary_handles_query = " OR ".join([f'"{h}"' for h in clean_handles[:6]])
                    for name in clean_names:
                        if self.rate_limited:
                            break
                        first = name.split()[0] if name.split() else name
                        for platform_name, dork in platforms_dorks:
                            if self.rate_limited:
                                break
                            if platform_name not in ("Instagram", "TikTok", "Facebook"):
                                continue
                            cross_query = f'{dork} "{first}" ({primary_handles_query})'
                            _record_items(platform_name, self.search_query(cross_query), "osint_cross_search")

                # 3. İtibar Suikastı & Karalama Aramaları
                if not self.rate_limited:
                    defamation_terms = '("sapık" OR "dolandırıcı" OR "sahtekar" OR "ifşa" OR "itiraf" OR "rezil")'
                    for name in clean_names:
                        if self.rate_limited:
                            break
                        for platform_name, dork in platforms_dorks:
                            if self.rate_limited:
                                break
                            if platform_name not in ("Instagram", "TikTok", "Facebook", "X (Twitter)"):
                                continue
                            query = f'{dork} "{name}" {defamation_terms}'
                            _record_items(platform_name, self.search_query(query), "defamation_osint")
            finally:
                self._client = None

        return detected

    def _is_valid_profile_url(self, platform: str, url: str) -> bool:
        """Post veya etiket linklerini eleyip sadece profil URL'lerini onaylar."""
        parsed = urllib.parse.urlparse((url or "").strip())
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            return False
        host = parsed.hostname.lower()
        path = parsed.path.strip("/")
        path_low = "/" + path.lower() + ("/" if path else "")
        parts = [p for p in path.split("/") if p]

        if platform == "Instagram":
            if not _host_matches(host, ("instagram.com",)) or not parts:
                return False
            blocked = ("/p/", "/reel/", "/reels/", "/tv/", "/explore/", "/stories/", "/accounts/", "/direct/", "/about/", "/legal/", "/developer/")
            return not any(b in path_low for b in blocked)
        elif platform == "TikTok":
            if not _host_matches(host, ("tiktok.com",)):
                return False
            if any(b in path_low for b in ("/video/", "/photo/", "/tag/", "/music/", "/discover/", "/explore/", "/login/")):
                return False
            return bool(parts) and parts[0].startswith("@") and len(parts[0]) > 1
        elif platform == "Facebook":
            if not _host_matches(host, ("facebook.com", "fb.com")) or not parts:
                return False
            blocked = (
                "/posts/", "/watch/", "/groups/", "/events/", "/reel/", "/reels/",
                "/videos/", "/photo/", "/photo.php", "/permalink.php", "/story.php",
                "/sharer/", "/share/", "/login/", "/login.php", "/help/", "/marketplace/", "/hashtag/",
            )
            if any(b in path_low for b in blocked):
                return False
            if parts[0].lower() == "profile.php":
                qs = urllib.parse.parse_qs(parsed.query)
                return any(k.lower() == "id" and v and v[0].strip() for k, v in qs.items())
            if parts[0].lower() == "people":
                return len(parts) >= 3
            return True
        elif platform == "X (Twitter)":
            if not _host_matches(host, ("x.com", "twitter.com")) or not parts:
                return False
            if any(b in path_low for b in ("/status/", "/i/", "/intent/", "/search/", "/hashtag/", "/home/", "/explore/", "/login/", "/signup/", "/settings/")):
                return False
            return parts[0].lower() not in ("home", "explore", "search", "login", "signup", "settings", "notifications", "messages", "i")
        elif platform == "Pinterest":
            if not _host_matches(host, ("pinterest.com",)) or not parts:
                return False
            return not any(b in path_low for b in ("/pin/", "/ideas/", "/today/", "/search/", "/login/"))
        elif platform == "Snapchat":
            if not _host_matches(host, ("snapchat.com",)):
                return False
            return len(parts) >= 2 and parts[0].lower() == "add" and bool(parts[1].strip())
        elif platform == "Threads":
            if not _host_matches(host, ("threads.net", "threads.com")):
                return False
            if "/post/" in path_low:
                return False
            return bool(parts) and parts[0].startswith("@") and len(parts[0]) > 1
        elif platform == "YouTube":
            if not _host_matches(host, ("youtube.com",)) or not parts:
                return False
            blocked = ("/watch/", "/shorts/", "/playlist/", "/results/", "/feed/", "/redirect/")
            if any(b in path_low for b in blocked):
                return False
            return parts[0].startswith("@") or parts[0].lower() in ("c", "channel", "user")
        elif platform == "Telegram":
            return _host_matches(host, ("t.me", "telegram.me")) and bool(parts) and parts[0].lower() != "s"
        elif platform == "GitHub":
            return _host_matches(host, ("github.com",)) and bool(parts) and parts[0].lower() not in ("features", "topics", "explore", "login", "signup", "search")
        return True

    def _extract_username(self, platform: str, url: str) -> str:
        parsed = urllib.parse.urlparse((url or "").strip())
        path = parsed.path.strip("/")
        parts = [p for p in path.split("/") if p]

        if platform == "TikTok":
            m = re.search(r"@([^/?#]+)", path)
            return m.group(1) if m else (parts[0].lstrip("@") if parts else "")
        if platform == "Facebook":
            if parts and parts[0].lower() == "profile.php":
                qs = urllib.parse.parse_qs(parsed.query)
                fb_id = next(
                    (v[0].strip() for k, v in qs.items() if k.lower() == "id" and v and v[0].strip()),
                    "",
                )
                if fb_id:
                    return f"profile.php?id={fb_id}"
                return ""
            if len(parts) >= 3 and parts[0].lower() == "people" and parts[-1].isdigit():
                return f"profile.php?id={parts[-1]}"
            return parts[0] if parts else ""
        if platform == "Snapchat":
            if len(parts) >= 2 and parts[0].lower() == "add":
                return parts[1]
            return parts[0] if parts else ""
        if platform == "Threads":
            return parts[0].lstrip("@") if parts else ""
        if platform == "YouTube":
            if not parts:
                return ""
            if parts[0].startswith("@"):
                return parts[0].lstrip("@")
            if parts[0].lower() in ("c", "channel", "user") and len(parts) >= 2:
                return parts[1]
            return parts[0]
        if platform == "Web":
            host = (parsed.hostname or "").lower()
            if host.startswith("www."):
                host = host[4:]
            if not host:
                return ""
            return f"{host}/{path}"[:80].rstrip("/") if path else host
        return parts[0].lstrip("@") if parts else ""

    @staticmethod
    def _unwrap_google_redirect(url: str) -> str:
        if not url:
            return ""
        text = url.strip()
        parsed = urllib.parse.urlparse(text)
        host = (parsed.hostname or "").lower()
        if _GOOGLE_HOST_RE.match(host) and parsed.path == "/url":
            qs = urllib.parse.parse_qs(parsed.query)
            for key in ("url", "q"):
                if key in qs and qs[key] and qs[key][0].strip():
                    return qs[key][0].strip()
        return text

    @staticmethod
    def _detect_platform(url: str) -> str:
        host = (urllib.parse.urlparse(url).hostname or "").lower()
        if _host_matches(host, ("instagram.com",)):
            return "Instagram"
        if _host_matches(host, ("facebook.com", "fb.com")):
            return "Facebook"
        if _host_matches(host, ("tiktok.com",)):
            return "TikTok"
        if _host_matches(host, ("x.com", "twitter.com")):
            return "X (Twitter)"
        if _host_matches(host, ("youtube.com",)):
            return "YouTube"
        if _host_matches(host, ("threads.net", "threads.com")):
            return "Threads"
        if _host_matches(host, ("pinterest.com",)):
            return "Pinterest"
        if _host_matches(host, ("snapchat.com",)):
            return "Snapchat"
        if _host_matches(host, ("t.me", "telegram.me")):
            return "Telegram"
        if _host_matches(host, ("github.com",)):
            return "GitHub"
        return "Web"

    def parse_google_alerts_xml(self, xml_bytes: bytes) -> List[Dict]:
        """Google Alerts Atom/RSS XML içeriğinden profil sonuçlarını çıkarır."""
        results: List[Dict] = []
        if not xml_bytes:
            return results
        raw_bytes = xml_bytes.encode("utf-8") if isinstance(xml_bytes, str) else bytes(xml_bytes)
        # UTF-8 BOM ve baştaki boşlukları temizle
        if raw_bytes.startswith(b"\xef\xbb\xbf"):
            raw_bytes = raw_bytes[3:]
        raw_bytes = raw_bytes.lstrip()
        if not raw_bytes:
            return results

        try:
            root = ET.fromstring(raw_bytes)
        except ET.ParseError:
            self.error_count += 1
            return results

        def _strip_ns(tag: str) -> str:
            return tag.split("}", 1)[-1] if "}" in tag else tag

        def _clean_xml_html(elem: ET.Element) -> str:
            raw_txt = "".join(elem.itertext())
            unescaped = html.unescape(raw_txt)
            no_tags = re.sub(r"<[^>]+>", "", unescaped)
            return html.unescape(no_tags).strip()

        seen_urls = set()
        for elem in root.iter():
            tag = _strip_ns(elem.tag)
            if tag not in ("entry", "item"):
                continue
            title = ""
            summary = ""
            preferred_link = ""
            fallback_link = ""
            for child in elem:
                ctag = _strip_ns(child.tag)
                if ctag == "title":
                    txt = _clean_xml_html(child)
                    if txt:
                        title = txt
                elif ctag in ("content", "summary", "description"):
                    txt = _clean_xml_html(child)
                    if txt and not summary:
                        summary = txt
                elif ctag == "link":
                    href = (child.attrib.get("href") or "").strip()
                    rel = (child.attrib.get("rel") or "alternate").strip().lower()
                    if href:
                        if rel == "alternate" and not preferred_link:
                            preferred_link = href
                        elif not fallback_link:
                            fallback_link = href
                    elif child.text and child.text.strip():
                        if not preferred_link:
                            preferred_link = child.text.strip()
            link_url = preferred_link or fallback_link
            real_url = self._unwrap_google_redirect(link_url)
            parsed_real = urllib.parse.urlparse(real_url) if real_url else None
            if not parsed_real or parsed_real.scheme not in ("http", "https") or not parsed_real.hostname:
                continue
            if real_url in seen_urls:
                continue
            platform_name = self._detect_platform(real_url)
            if platform_name != "Web" and not self._is_valid_profile_url(platform_name, real_url):
                continue
            username = self._extract_username(platform_name, real_url)
            if not username:
                continue
            seen_urls.add(real_url)
            results.append({
                "platform": platform_name,
                "username": username,
                "url": real_url,
                "display_name": title,
                "bio": summary,
                "source": "google_alerts_rss",
            })
        return results

    def fetch_google_alerts_rss(self, rss_urls: List[str]) -> List[Dict]:
        """config.yaml'daki Google Alerts RSS bağlantılarını okur."""
        collected: List[Dict] = []
        seen_urls = set()
        urls = [str(u).strip() for u in (rss_urls or []) if u is not None and str(u).strip()]
        if not urls:
            return collected
        with httpx.Client(timeout=self.timeout, follow_redirects=True) as client:
            for rss_url in urls:
                parsed = urllib.parse.urlparse(rss_url)
                if parsed.scheme not in ("http", "https") or not parsed.hostname:
                    self.error_count += 1
                    continue
                try:
                    resp = client.get(rss_url, headers=self.headers)
                    if resp.status_code == 200:
                        for item in self.parse_google_alerts_xml(resp.content):
                            if item["url"] not in seen_urls:
                                seen_urls.add(item["url"])
                                collected.append(item)
                    else:
                        self.error_count += 1
                except Exception:
                    self.error_count += 1
        return collected
