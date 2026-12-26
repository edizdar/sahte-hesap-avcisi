"""
Veritabanı ve Hesap Takip Modülü
Tespit edilen şüpheli hesapları ve kullanıcının kendi orijinal (güvenli) hesaplarını kaydeder.
Her taramada sadece YENİ açılan veya değişen hesapları öne çıkarır.
"""

import csv
import json
import os
import shutil
import tempfile
import time
import unicodedata
from datetime import datetime
from typing import Dict, List, Optional, Tuple
from urllib.parse import parse_qs, urlparse


_HOST_ALIASES = {
    "m.instagram.com": "instagram.com",
    "m.facebook.com": "facebook.com",
    "mbasic.facebook.com": "facebook.com",
    "mobile.facebook.com": "facebook.com",
    "web.facebook.com": "facebook.com",
    "touch.facebook.com": "facebook.com",
    "fb.com": "facebook.com",
    "m.fb.com": "facebook.com",
    "m.tiktok.com": "tiktok.com",
    "vm.tiktok.com": "tiktok.com",
    "m.x.com": "x.com",
    "mobile.x.com": "x.com",
    "twitter.com": "x.com",
    "m.twitter.com": "x.com",
    "mobile.twitter.com": "x.com",
    "m.youtube.com": "youtube.com",
}


def _normalize_key_str(value: str) -> str:
    """Türkçe İ (U+0130) kaynaklı 'i\\u0307' farkını önleyerek küçük harfe çevirir."""
    if not value:
        return ""
    nfc = unicodedata.normalize("NFC", str(value))
    return nfc.replace("İ", "i").lower().replace("\u0307", "").strip()


def _canonicalize_url(raw_url: str) -> str:
    """URL'yi şema, www/m alt alan adı, gereksiz sorgu ve sondaki '/' olmadan normalleştirir.
    Facebook profile.php?id=... kimliğini korur; farklı id'lerin çakışmasını önler."""
    if not raw_url:
        return ""
    text = str(raw_url).strip()
    if not text:
        return ""
    if "://" not in text and "/" in text and "." in text.split("/", 1)[0]:
        text = "https://" + text
    parsed = urlparse(text)
    host = _normalize_key_str(parsed.hostname or "")
    if host.startswith("www."):
        host = host[4:]
    host = _HOST_ALIASES.get(host, host)
    if not host:
        return ""
    path = _normalize_key_str(parsed.path).rstrip("/")
    if host == "facebook.com" and path == "/profile.php":
        qs = parse_qs(parsed.query)
        fb_id = next(
            (v[0].strip() for k, v in qs.items() if k.lower() == "id" and v and v[0].strip()),
            "",
        )
        if fb_id:
            return f"facebook.com/profile.php?id={_normalize_key_str(fb_id)}"
        return ""
    if host == "facebook.com" and path.startswith("/people/"):
        parts = [p for p in path.split("/") if p]
        if len(parts) >= 3 and parts[-1].isdigit():
            return f"facebook.com/profile.php?id={parts[-1]}"
    return f"{host}{path}"


def _looks_like_url(value: str) -> bool:
    low = value.strip().lower()
    if low.startswith(("http://", "https://")):
        return True
    if "/" in low and "." in low.split("/", 1)[0]:
        return True
    return False


def _sanitize_csv_cell(value: str) -> str:
    text = (value or "").replace("\r\n", " ").replace("\r", " ").replace("\n", " ")
    if text and text[0] in ("=", "+", "\t"):
        return "'" + text
    return text

class AccountDatabase:
    def __init__(self, db_path: str = "data/database.json"):
        self.db_path = db_path
        self.data = {
            "legitimate_accounts": [], # Kullanıcının kendi orijinal hesapları (link veya kullanıcı adı)
            "detected_accounts": {},   # Tespit edilen hesaplar { "platform:username": { ... } }
            "last_scan_time": None,
            "last_scan_id": None,
        }
        self.load()

    def start_scan(self, scan_id: Optional[str] = None) -> str:
        """Yeni bir tarama oturumu başlatır ve kimliğini kaydeder."""
        sid = scan_id or datetime.now().isoformat()
        self.data["last_scan_id"] = sid
        self.data["last_scan_time"] = sid
        self.save()
        return sid

    def get_last_scan_id(self) -> Optional[str]:
        return self.data.get("last_scan_id")

    def load(self):
        if os.path.exists(self.db_path):
            try:
                with open(self.db_path, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                if not isinstance(loaded, dict):
                    raise ValueError("Veritabanı kök nesnesi sözlük (dict) değil")
                loaded.setdefault("legitimate_accounts", [])
                loaded.setdefault("detected_accounts", {})
                loaded.setdefault("last_scan_time", None)
                loaded.setdefault("last_scan_id", None)
                if not isinstance(loaded["legitimate_accounts"], list):
                    loaded["legitimate_accounts"] = []
                if not isinstance(loaded["detected_accounts"], dict):
                    loaded["detected_accounts"] = {}
                self.data = loaded
            except Exception as e:
                print(f"[!] Veritabanı okunamadı, yedeklenip varsayılan oluşturuluyor: {e}")
                try:
                    bak = f"{self.db_path}.corrupt.{datetime.now().strftime('%Y%m%d_%H%M%S')}.bak"
                    shutil.copy2(self.db_path, bak)
                except Exception:
                    pass

    def save(self):
        parent = os.path.dirname(os.path.abspath(self.db_path))
        if parent:
            os.makedirs(parent, exist_ok=True)
        fd, temp_path = tempfile.mkstemp(prefix=".db_", suffix=".tmp", dir=parent or ".")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(self.data, f, ensure_ascii=False, indent=2)
                f.flush()
                try:
                    os.fsync(f.fileno())
                except OSError:
                    pass
            for attempt in range(10):
                try:
                    os.replace(temp_path, self.db_path)
                    return
                except PermissionError:
                    if attempt == 9:
                        raise
                    time.sleep(0.05 * (attempt + 1))
        except Exception:
            try:
                if os.path.exists(temp_path):
                    os.remove(temp_path)
            except OSError:
                pass
            raise

    def is_legitimate(self, platform: str, username: str, url: str = "") -> bool:
        """Kullanıcının kendi orijinal hesabı mı kontrol eder (tam eşleşme)."""
        username_clean = _normalize_key_str(username).strip("@/ ")
        url_canon = _canonicalize_url(url)
        for legit in self.data.get("legitimate_accounts", []):
            legit_str = str(legit).strip()
            if not legit_str:
                continue
            if _looks_like_url(legit_str):
                legit_canon = _canonicalize_url(legit_str)
                if url_canon and legit_canon and url_canon == legit_canon:
                    return True
            else:
                if username_clean and username_clean == _normalize_key_str(legit_str).strip("@/ "):
                    return True
        return False

    def add_or_update_account(
        self,
        platform: str,
        username: str,
        url: str,
        display_name: str = "",
        bio: str = "",
        discovery_source: str = "direct_scan", # direct_scan veya search_engine
        similarity_score: float = 1.0,
        scan_id: Optional[str] = None,
    ) -> tuple[bool, Dict]:
        """
        Hesabı kaydeder veya günceller.
        Dönüş: (is_new: bool, account_dict: Dict)
        """
        key = f"{_normalize_key_str(platform)}:{_normalize_key_str(username).strip('@/ ')}"
        now = datetime.now().isoformat()

        if self.is_legitimate(platform, username, url):
            status = "WHITELISTED"
        else:
            status = "NEW"

        if key in self.data["detected_accounts"]:
            # Zaten bilinen hesap
            acc = self.data["detected_accounts"][key]
            acc["last_seen_at"] = now
            if scan_id:
                acc["last_scan_id"] = scan_id
            if display_name and not acc.get("display_name"):
                acc["display_name"] = display_name
            if bio and not acc.get("bio"):
                acc["bio"] = bio
            # Kullanıcının butonlarla elle işaretlediği kararlar ASLA otomatik ezilmez
            if acc.get("user_marked"):
                self.save()
                return False, acc
            if status == "WHITELISTED":
                acc["status"] = "WHITELISTED"
                self.save()
                return False, acc
            # Otomatik kapatılmış ama yeniden açılmış hesapları yakala
            if acc.get("status") == "TAKEN_DOWN":
                if display_name:
                    acc["display_name"] = display_name
                if bio:
                    acc["bio"] = bio
                acc["status"] = "NEW"
                acc["notes"] = "⚠️ Daha önce kapatılmış hesap yeniden aktif oldu!"
                self.save()
                return True, acc
            self.save()
            return False, acc
        else:
            # Yeni keşfedilen hesap!
            acc = {
                "key": key,
                "platform": platform,
                "username": username,
                "url": url,
                "display_name": display_name,
                "bio": bio,
                "first_detected_at": now,
                "last_seen_at": now,
                "last_scan_id": scan_id,
                "status": status,
                "user_marked": False,
                "source": discovery_source,
                "similarity_score": similarity_score,
                "reported": False,
                "notes": ""
            }
            self.data["detected_accounts"][key] = acc
            self.save()
            return (status != "WHITELISTED"), acc

    def set_legitimate_accounts(self, accounts: List[str]):
        self.data["legitimate_accounts"] = [str(a).strip() for a in (accounts or []) if a is not None and str(a).strip()]
        # Mevcut kayıtları yeni beyaz listeye göre yeniden değerlendir (user_marked kilitli kararlara dokunma)
        for acc in self.data.get("detected_accounts", {}).values():
            if acc.get("user_marked"):
                continue
            is_legit = self.is_legitimate(
                acc.get("platform", ""),
                acc.get("username", ""),
                acc.get("url", ""),
            )
            if is_legit:
                acc["status"] = "WHITELISTED"
            elif acc.get("status") == "WHITELISTED":
                acc["status"] = "NEW"
        self.save()

    def update_account_status(
        self,
        key: str,
        status: str,
        notes: str = "",
        user_marked: Optional[bool] = None,
    ):
        if key in self.data["detected_accounts"]:
            acc = self.data["detected_accounts"][key]
            # Otomatik güncellemeler (user_marked=None) elle işaretlenmiş hesapları ASLA ezemez
            if user_marked is None and acc.get("user_marked"):
                return
            acc["status"] = status
            if status == "REPORTED":
                acc["reported"] = True
            if notes:
                acc["notes"] = notes
            if user_marked is not None:
                acc["user_marked"] = bool(user_marked)
            self.save()

    def get_all_detected(self) -> List[Dict]:
        return list(self.data["detected_accounts"].values())

    def get_suspicious(self) -> List[Dict]:
        return [acc for acc in self.data["detected_accounts"].values() if acc["status"] != "WHITELISTED"]

    @staticmethod
    def export_evidence(output_dir: str, accounts: List[Dict]) -> Tuple[str, str]:
        """Savcılık / Siber Suçlar başvurusu için TXT ve CSV kanıt dökümü üretir."""
        os.makedirs(output_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        txt_path = os.path.join(output_dir, f"kanit_dokumu_{stamp}.txt")
        csv_path = os.path.join(output_dir, f"kanit_dokumu_{stamp}.csv")

        lines = [
            "SAHTE HESAP AVCISI - KANIT DÖKÜMÜ",
            f"Oluşturulma Tarihi: {datetime.now().strftime('%d.%m.%Y %H:%M:%S')}",
            f"Toplam Kayıt: {len(accounts)}",
            "=" * 70,
            "",
        ]
        for idx, acc in enumerate(accounts, start=1):
            clean_bio = (acc.get("bio") or "-").replace("\r\n", " ").replace("\r", " ").replace("\n", " ")
            raw_u = str(acc.get("username") or "-")
            handle_disp = raw_u if raw_u.lower().startswith("profile.php") else f"@{raw_u}"
            lines.extend([
                f"{idx}. [{acc.get('platform', '-')}] {handle_disp}",
                f"   Durum       : {acc.get('status', '-')}",
                f"   URL         : {acc.get('url', '-')}",
                f"   Görünen Ad  : {acc.get('display_name', '-') or '-'}",
                f"   Biyografi   : {clean_bio}",
                f"   İlk Tespit  : {acc.get('first_detected_at', '-')}",
                f"   Son Görülme : {acc.get('last_seen_at', '-')}",
                f"   Not / Neden : {acc.get('notes', '-') or '-'}",
                "-" * 70,
            ])
        with open(txt_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))

        headers = [
            "Platform",
            "Kullanıcı Adı",
            "Durum",
            "URL",
            "Görünen Ad",
            "Biyografi",
            "İlk Tespit",
            "Son Görülme",
            "Not / Neden",
        ]
        with open(csv_path, "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f, delimiter=";")
            writer.writerow(headers)
            for acc in accounts:
                writer.writerow([
                    _sanitize_csv_cell(str(acc.get("platform") or "")),
                    _sanitize_csv_cell(str(acc.get("username") or "")),
                    _sanitize_csv_cell(str(acc.get("status") or "")),
                    _sanitize_csv_cell(str(acc.get("url") or "")),
                    _sanitize_csv_cell(str(acc.get("display_name") or "")),
                    _sanitize_csv_cell(str(acc.get("bio") or "")),
                    _sanitize_csv_cell(str(acc.get("first_detected_at") or "")),
                    _sanitize_csv_cell(str(acc.get("last_seen_at") or "")),
                    _sanitize_csv_cell(str(acc.get("notes") or "")),
                ])

        return os.path.abspath(txt_path), os.path.abspath(csv_path)
