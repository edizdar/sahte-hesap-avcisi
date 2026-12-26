"""
Sahte Hesap Avcısı - Evrensel Grafiksel Kontrol Paneli (GUI)
Herkesin (bireyler, avukatlar, şirketler, ünlüler vb.) kolayca hedef kişi tanımlayabileceği,
sahte ve taklit sosyal medya hesaplarını tek tıkla tarayıp yönetebileceği masaüstü yazılımı.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import webbrowser
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional
from urllib.parse import parse_qs, urlparse
import tkinter as tk
from tkinter import messagebox, scrolledtext, ttk
import yaml

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
os.chdir(SCRIPT_DIR)

APP_VERSION = "1.0.2"
CONFIG_PATH = os.path.join(SCRIPT_DIR, "config.yaml")
EXAMPLE_CONFIG_PATH = os.path.join(SCRIPT_DIR, "config.example.yaml")
REPORTS_DIR = os.path.join(SCRIPT_DIR, "reports")
REPORT_PATH = os.path.join(REPORTS_DIR, "son_tarama.html")
DATABASE_PATH = os.path.join(SCRIPT_DIR, "data", "database.json")

if not os.path.exists(CONFIG_PATH) and os.path.exists(EXAMPLE_CONFIG_PATH):
    shutil.copyfile(EXAMPLE_CONFIG_PATH, CONFIG_PATH)


def _get_python_executable() -> str:
    """Platforma uygun Python yürütülebilir dosyasını bulur (.venv öncelikli)."""
    if sys.platform == "win32":
        win_py = os.path.join(SCRIPT_DIR, ".venv", "Scripts", "python.exe")
        if os.path.isfile(win_py):
            return win_py
        if os.path.basename(sys.executable).lower() == "pythonw.exe":
            sibling_py = os.path.join(os.path.dirname(sys.executable), "python.exe")
            if os.path.isfile(sibling_py):
                return sibling_py
        return sys.executable

    for rel in ((".venv", "bin", "python"), (".venv", "bin", "python3")):
        unix_py = os.path.join(SCRIPT_DIR, *rel)
        if os.path.isfile(unix_py) and os.access(unix_py, os.X_OK):
            return unix_py
    return sys.executable


def _parse_iso_timestamp(ts_raw: Any) -> Optional[datetime]:
    """Naive veya timezone-aware (Z / +03:00 vb.) ISO tarihini UTC-aware datetime'a çevirir."""
    if not ts_raw or not isinstance(ts_raw, str):
        return None
    text = ts_raw.strip()
    if not text:
        return None
    if text.endswith(("Z", "z")):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        local_tz = datetime.now().astimezone().tzinfo
        dt = dt.replace(tzinfo=local_tz)
    return dt.astimezone(timezone.utc)


def _atomic_write_text(path: str, content: str) -> None:
    """Dosyayı geçici dosyaya yazıp os.replace (yeniden denemeli) ile atomik günceller."""
    abs_path = os.path.abspath(path)
    parent = os.path.dirname(abs_path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    tmp_path: Optional[str] = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=parent,
            prefix=f".{os.path.basename(abs_path)}.",
            suffix=".tmp",
            delete=False,
        ) as tmp:
            tmp_path = tmp.name
            tmp.write(content)
            tmp.flush()
            try:
                os.fsync(tmp.fileno())
            except OSError:
                pass
        for attempt in range(5):
            try:
                os.replace(tmp_path, abs_path)
                tmp_path = None
                return
            except PermissionError:
                if attempt == 4:
                    raise
                time.sleep(0.05)
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass


def _canonical_url_for_dedup(raw_url: str) -> str:
    """URL tekilleştirme anahtarı üretir (profile.php?id= parametrelerini korur)."""
    cleaned = (raw_url or "").strip()
    if not cleaned:
        return ""
    try:
        import core.database as db_mod
        canon_fn = getattr(db_mod, "_canonicalize_url", None)
        if callable(canon_fn):
            res = canon_fn(cleaned)
            # Eski sürümlerde profile.php?id= sorgusunu kaybetmemek için ek koruma
            parsed = urlparse(cleaned)
            if parsed.path.rstrip("/").lower().endswith("/profile.php"):
                qs = parse_qs(parsed.query)
                if "id" in qs and qs["id"] and "id=" not in res:
                    res = f"{res}?id={qs['id'][0].strip().lower()}"
            if res:
                return res
    except Exception:
        pass

    parsed = urlparse(cleaned)
    host = (parsed.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    if host.startswith("m.") and host[2:] in (
        "instagram.com",
        "facebook.com",
        "tiktok.com",
        "x.com",
        "twitter.com",
    ):
        host = host[2:]
    path = parsed.path.rstrip("/").lower()
    if not host:
        return cleaned.lower()
    if path.endswith("/profile.php"):
        qs = parse_qs(parsed.query)
        if "id" in qs and qs["id"]:
            return f"{host}{path}?id={qs['id'][0].strip().lower()}"
    return f"{host}{path}"


def _open_html_file(path: str) -> None:
    """HTML dosyasını Windows ve Linux'ta düzgün file:// URI ile tarayıcıda açar."""
    uri = Path(path).resolve().as_uri()
    webbrowser.open(uri)


def _open_local_file(path: str) -> None:
    """Yerel metin/rapor dosyasını Windows, macOS ve Linux'ta varsayılan uygulamayla açar."""
    abs_path = os.path.abspath(path)
    if sys.platform == "win32":
        os.startfile(abs_path)
        return
    if sys.platform == "darwin":
        subprocess.Popen(
            ["open", abs_path],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return
    xdg = shutil.which("xdg-open")
    if xdg:
        subprocess.Popen(
            [xdg, abs_path],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return
    webbrowser.open(Path(abs_path).resolve().as_uri())


def _default_config() -> Dict[str, Any]:
    """config.yaml yoksa kullanılacak güvenli varsayılan yapılandırma."""
    return {
        "targets": {
            "full_names": [],
            "base_handles": [],
            "context_keywords": [],
        },
        "legitimate_accounts": [],
        "profile_images": [],
        "settings": {
            "depth": "standard",
            "enable_osint": True,
            "enable_direct_check": True,
            "google_alerts_rss_urls": [],
            "concurrency": 12,
            "timeout": 5.0,
            "desktop_notification": True,
            "notification_sound": True,
            "auto_open_report_on_new": True,
            "schedule_times": ["19:00", "20:30", "22:00", "23:30"],
            "platforms": {
                "instagram": True,
                "tiktok": True,
                "x_twitter": False,
                "facebook": True,
                "telegram": False,
                "threads": False,
                "youtube": False,
                "github": False,
                "pinterest": False,
                "snapchat": False,
            },
        },
    }


def _dedup_preserve_order(items: List[str]) -> List[str]:
    seen = set()
    out: List[str] = []
    for item in items:
        key = item.lower()
        if key not in seen:
            seen.add(key)
            out.append(item)
    return out


def _build_subprocess_env() -> Dict[str, str]:
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUNBUFFERED"] = "1"
    env["NO_COLOR"] = "1"
    return env


class UniversalScannerGUI(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"🛡️ Sahte Hesap Avcısı v{APP_VERSION} - Evrensel Taklit Profil Takip Sistemi")
        self.geometry("1020x720")
        self.minsize(850, 580)
        self.configure(bg="#0f172a")

        self._active_task: Optional[str] = None
        self._active_proc: Optional[subprocess.Popen] = None
        self._proc_lock = threading.Lock()
        self._closing = False
        self._tree_item_keys: Dict[str, str] = {}

        self._apply_styles()
        self._build_ui()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.refresh_stats()

    def _safe_after(self, callback: Callable[..., Any], *args: Any) -> None:
        if self._closing:
            return
        try:
            self.after(0, callback, *args)
        except (tk.TclError, RuntimeError):
            pass

    def _is_busy(self) -> bool:
        return self._active_task is not None

    def _set_busy_ui(self, task: Optional[str]) -> None:
        if self._closing or not self.winfo_exists():
            return
        if task == "scan":
            self.btn_start.config(state="disabled", text="⏳ Tarama Yapılıyor...")
            self.btn_cleanup.config(state="disabled", text="🧹 Kapananları Temizle")
            self.prog_bar.start(10)
        elif task == "cleanup":
            self.btn_start.config(state="disabled", text="🚀 TARAMAYI BAŞLAT")
            self.btn_cleanup.config(state="disabled", text="⏳ Kontrol Ediliyor...")
            self.prog_bar.start(10)
        else:
            self.prog_bar.stop()
            self.btn_start.config(state="normal", text="🚀 TARAMAYI BAŞLAT")
            self.btn_cleanup.config(state="normal", text="🧹 Kapananları Temizle")

    def _terminate_active_process(self) -> None:
        with self._proc_lock:
            proc = self._active_proc
        if proc is None:
            return
        try:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=2.0)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    try:
                        proc.wait(timeout=1.0)
                    except Exception:
                        pass
        except Exception:
            pass

    def _on_close(self) -> None:
        with self._proc_lock:
            running = self._active_proc is not None and self._active_proc.poll() is None
        if running or self._is_busy():
            confirm = messagebox.askyesno(
                "İşlem Devam Ediyor",
                "Arka planda aktif bir tarama veya temizlik işlemi devam ediyor.\n"
                "Pencereyi kapatıp işlemi sonlandırmak istiyor musunuz?",
            )
            if not confirm:
                return
        self._closing = True
        self._terminate_active_process()
        try:
            self.destroy()
        except tk.TclError:
            pass

    def _apply_styles(self):
        self.style = ttk.Style()
        self.style.theme_use("clam")

        self.style.configure("TNotebook", background="#0f172a", borderwidth=0)
        self.style.configure("TNotebook.Tab", background="#1e293b", foreground="#94a3b8", padding=[14, 8], font=("Segoe UI", 10, "bold"))
        self.style.map("TNotebook.Tab", background=[("selected", "#3b82f6")], foreground=[("selected", "#ffffff")])

    def _build_ui(self):
        # Üst Başlık Bandı
        header_frame = tk.Frame(self, bg="#1e293b", height=70, padx=20, pady=12)
        header_frame.pack(fill="x")

        title_lbl = tk.Label(header_frame, text=f"🛡️ SAHTE HESAP AVCISI v{APP_VERSION}", font=("Segoe UI", 16, "bold"), fg="#38bdf8", bg="#1e293b")
        title_lbl.pack(side="left")

        subtitle_lbl = tk.Label(header_frame, text="Sosyal Medya Taklit & Typosquatting Avcısı", font=("Segoe UI", 10), fg="#94a3b8", bg="#1e293b")
        subtitle_lbl.pack(side="left", padx=15, pady=4)

        btn_open_report = tk.Button(header_frame, text="📄 Son HTML Raporunu Aç", font=("Segoe UI", 10, "bold"), bg="#10b981", fg="white", relief="flat", padx=12, pady=6, cursor="hand2", command=self.open_html_report)
        btn_open_report.pack(side="right")

        # Sekmeli Yapı
        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill="both", expand=True, padx=15, pady=15)

        # Sekme 1: Canlı Tarama Ekranı
        self.tab_scan = tk.Frame(self.notebook, bg="#0f172a", padx=15, pady=15)
        self.notebook.add(self.tab_scan, text="⚡ Canlı Tarama & Kontrol")
        self._build_scan_tab()

        # Sekme 2: Hedef Kişi / Hesap Tanımlama Formu (Herkes için kolay form)
        self.tab_target = tk.Frame(self.notebook, bg="#0f172a", padx=15, pady=15)
        self.notebook.add(self.tab_target, text="🎯 Hedef Kişi & Rumuz Tanımla")
        self._build_target_tab()

        # Sekme 3: Kendi Hesaplarım (Hariç Tutulanlar / Beyaz Liste)
        self.tab_whitelist = tk.Frame(self.notebook, bg="#0f172a", padx=15, pady=15)
        self.notebook.add(self.tab_whitelist, text="🛡️ Kendi Hesaplarım (Hariç Tut)")
        self._build_whitelist_tab()

        # Sekme 4: Tespit Edilen Hesaplar
        self.tab_accounts = tk.Frame(self.notebook, bg="#0f172a", padx=15, pady=15)
        self.notebook.add(self.tab_accounts, text="🚨 Tespit Edilen Hesaplar")
        self._build_accounts_tab()

        # Sekme 4: Fotoğraf & Yüz Radarı (Özel Çözüm)
        self.tab_photo = tk.Frame(self.notebook, bg="#0f172a", padx=15, pady=15)
        self.notebook.add(self.tab_photo, text="📸 Fotoğraf & Yüz Dedektifi")
        self._build_photo_tab()

        # Sekme 5: Gelişmiş Ayarlar (YAML)
        self.tab_settings = tk.Frame(self.notebook, bg="#0f172a", padx=15, pady=15)
        self.notebook.add(self.tab_settings, text="⚙️ Gelişmiş Ayarlar")
        self._build_settings_tab()

    def _build_scan_tab(self):
        ctrl_frame = tk.Frame(self.tab_scan, bg="#1e293b", padx=15, pady=15, relief="groove", bd=1)
        ctrl_frame.pack(fill="x", pady=(0, 15))

        self.btn_start = tk.Button(ctrl_frame, text="🚀 TARAMAYI BAŞLAT", font=("Segoe UI", 12, "bold"), bg="#ef4444", fg="white", padx=20, pady=10, relief="flat", cursor="hand2", command=self.start_scan)
        self.btn_start.pack(side="left")

        self.lbl_stats = tk.Label(ctrl_frame, text="Kayıtlı: 0 | 🚨 Şüpheli: 0 | 👤 İsim Benzeri: 0 | ✅ Beyaz Liste: 0", font=("Segoe UI", 11, "bold"), fg="#f8fafc", bg="#1e293b")
        self.lbl_stats.pack(side="right", padx=15)

        self.prog_bar = ttk.Progressbar(self.tab_scan, mode="indeterminate")
        self.prog_bar.pack(fill="x", pady=(0, 10))

        log_label = tk.Label(self.tab_scan, text="Tarama Günlüğü & Çıktılar:", font=("Segoe UI", 10, "bold"), fg="#cbd5e1", bg="#0f172a")
        log_label.pack(anchor="w")

        self.txt_log = scrolledtext.ScrolledText(self.tab_scan, bg="#020617", fg="#38bdf8", font=("Consolas", 10), insertbackground="white", relief="flat")
        self.txt_log.pack(fill="both", expand=True, pady=5)
        self.txt_log.insert(tk.END, "Hazır. Önce '🎯 Hedef Kişi & Rumuz Tanımla' sekmesinden taranacak kişiyi belirleyin, ardından 'TARAMAYI BAŞLAT' butonuna basın.\n")

    def _build_target_tab(self):
        """Herkesin kod veya dosya bilmeden kullanabileceği kolay hedef tanımlama arayüzü"""
        panel = tk.Frame(self.tab_target, bg="#1e293b", padx=20, pady=20, relief="groove", bd=1)
        panel.pack(fill="both", expand=True)

        lbl = tk.Label(panel, text="🎯 Taranacak Kişi veya Marka Bilgilerini Girin", font=("Segoe UI", 14, "bold"), fg="#f8fafc", bg="#1e293b")
        lbl.pack(anchor="w", pady=(0, 15))

        # Ad Soyad
        tk.Label(panel, text="Ad Soyad veya İsimler (Virgülle birden çok yazabilirsiniz):", font=("Segoe UI", 10, "bold"), fg="#94a3b8", bg="#1e293b").pack(anchor="w")
        self.ent_names = tk.Entry(panel, font=("Segoe UI", 11), bg="#0f172a", fg="#f8fafc", insertbackground="white", relief="flat")
        self.ent_names.pack(fill="x", pady=(4, 12), ipady=4)

        # Ana Kullanıcı Adları
        tk.Label(panel, text="Kullanılan Ana Rumuzlar / Kullanıcı Adları (Virgülle ayırın, örn: ahmet, ayilmaz, ahmet54):", font=("Segoe UI", 10, "bold"), fg="#94a3b8", bg="#1e293b").pack(anchor="w")
        self.ent_handles = tk.Entry(panel, font=("Segoe UI", 11), bg="#0f172a", fg="#f8fafc", insertbackground="white", relief="flat")
        self.ent_handles.pack(fill="x", pady=(4, 12), ipady=4)

        # Ek Bağlam Kelimeleri (Meslek, şehir, lakap vb.)
        tk.Label(panel, text="Ek Kelimeler / Meslek / Şehir / Unvan (Örn: avukat, doktor, ankara, istanbul, tr):", font=("Segoe UI", 10, "bold"), fg="#94a3b8", bg="#1e293b").pack(anchor="w")
        self.ent_keywords = tk.Entry(panel, font=("Segoe UI", 11), bg="#0f172a", fg="#f8fafc", insertbackground="white", relief="flat")
        self.ent_keywords.pack(fill="x", pady=(4, 12), ipady=4)

        # Beyaz Liste (Kullanıcının Orijinal Hesapları)
        tk.Label(panel, text="Size Ait Orijinal / Güvenli Hesaplar veya Linkler (Her satıra bir tane veya virgülle):", font=("Segoe UI", 10, "bold"), fg="#94a3b8", bg="#1e293b").pack(anchor="w")
        self.txt_whitelist = scrolledtext.ScrolledText(panel, bg="#0f172a", fg="#10b981", font=("Segoe UI", 10), height=5, relief="flat")
        self.txt_whitelist.pack(fill="x", pady=(4, 15))

        btn_save_target = tk.Button(panel, text="💾 BİLGİLERİ KAYDET VE TARAMAYA HAZIRLA", font=("Segoe UI", 11, "bold"), bg="#3b82f6", fg="white", relief="flat", padx=20, pady=10, cursor="hand2", command=self.save_target_form)
        btn_save_target.pack(anchor="e")

        self.load_target_form()

    def load_target_form(self):
        if os.path.exists(CONFIG_PATH):
            try:
                with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                    cfg = yaml.safe_load(f) or {}
                if not isinstance(cfg, dict):
                    return
                targets = cfg.get("targets") if isinstance(cfg.get("targets"), dict) else {}
                names = [str(x) for x in (targets.get("full_names") or []) if x is not None]
                handles = [str(x) for x in (targets.get("base_handles") or []) if x is not None]
                keywords = [str(x) for x in (targets.get("context_keywords") or []) if x is not None]
                legit = [str(x) for x in (cfg.get("legitimate_accounts") or []) if x is not None]

                self.ent_names.delete(0, tk.END)
                self.ent_names.insert(0, ", ".join(names))

                self.ent_handles.delete(0, tk.END)
                self.ent_handles.insert(0, ", ".join(handles))

                self.ent_keywords.delete(0, tk.END)
                self.ent_keywords.insert(0, ", ".join(keywords))

                self.txt_whitelist.delete("1.0", tk.END)
                self.txt_whitelist.insert(tk.END, "\n".join(legit))
                if hasattr(self, "lst_excluded"):
                    self._refresh_excluded_listbox(legit)
            except Exception as exc:
                self._append_log(f"[!] Hedef formu yüklenemedi: {exc}\n")

    def _build_whitelist_tab(self):
        """Kullanıcının kendi gerçek hesaplarını ekleyip taramalardan hariç tutmasını sağlayan bölüm."""
        panel = tk.Frame(self.tab_whitelist, bg="#1e293b", padx=20, pady=20, relief="groove", bd=1)
        panel.pack(fill="both", expand=True)

        tk.Label(
            panel,
            text="🛡️ Kendi Hesaplarım (Taramalardan Hariç Tutulanlar)",
            font=("Segoe UI", 14, "bold"),
            fg="#10b981",
            bg="#1e293b",
        ).pack(anchor="w", pady=(0, 8))

        tk.Label(
            panel,
            text=(
                "Aşağıya eklediğiniz tam profil linkleri (ör. https://www.instagram.com/kullaniciadiniz/) size ait kabul edilir "
                "ve hiçbir zaman sahte/şüpheli uyarısı üretmez.\n"
                "Önemli: Başka platformlarda aynı kullanıcı adını alan taklitçileri kaçırmamak için düz rumuz yerine tam URL eklemeniz önerilir."
            ),
            font=("Segoe UI", 10),
            fg="#cbd5e1",
            bg="#1e293b",
            justify="left",
            wraplength=900,
        ).pack(anchor="w", pady=(0, 15))

        add_row = tk.Frame(panel, bg="#1e293b")
        add_row.pack(fill="x", pady=(0, 12))

        self.ent_excluded_url = tk.Entry(
            add_row,
            font=("Segoe UI", 11),
            bg="#0f172a",
            fg="#f8fafc",
            insertbackground="white",
            relief="flat",
        )
        self.ent_excluded_url.pack(side="left", fill="x", expand=True, ipady=6, padx=(0, 10))
        self.ent_excluded_url.bind("<Return>", lambda e: self.add_excluded_account())

        tk.Button(
            add_row,
            text="➕ Hesap Linki Ekle",
            font=("Segoe UI", 10, "bold"),
            bg="#10b981",
            fg="white",
            relief="flat",
            padx=16,
            pady=7,
            cursor="hand2",
            command=self.add_excluded_account,
        ).pack(side="right")

        list_frame = tk.Frame(panel, bg="#0f172a")
        list_frame.pack(fill="both", expand=True, pady=(0, 12))

        self.lst_excluded = tk.Listbox(
            list_frame,
            font=("Consolas", 10),
            bg="#0f172a",
            fg="#34d399",
            selectbackground="#3b82f6",
            selectforeground="#ffffff",
            relief="flat",
            highlightthickness=0,
        )
        scroll = ttk.Scrollbar(list_frame, orient="vertical", command=self.lst_excluded.yview)
        self.lst_excluded.configure(yscrollcommand=scroll.set)
        self.lst_excluded.pack(side="left", fill="both", expand=True, padx=6, pady=6)
        scroll.pack(side="right", fill="y")

        bottom_row = tk.Frame(panel, bg="#1e293b")
        bottom_row.pack(fill="x")

        self.lbl_excluded_count = tk.Label(
            bottom_row,
            text="Hariç tutulan hesap: 0",
            font=("Segoe UI", 10, "bold"),
            fg="#94a3b8",
            bg="#1e293b",
        )
        self.lbl_excluded_count.pack(side="left")

        tk.Button(
            bottom_row,
            text="🗑️ Seçiliyi Kaldır",
            font=("Segoe UI", 10, "bold"),
            bg="#ef4444",
            fg="white",
            relief="flat",
            padx=14,
            pady=6,
            cursor="hand2",
            command=self.remove_excluded_account,
        ).pack(side="right")

        self.load_excluded_accounts()

    def _refresh_excluded_listbox(self, legit: List[str]) -> None:
        self.lst_excluded.delete(0, tk.END)
        for item in legit:
            self.lst_excluded.insert(tk.END, item)
        self.lbl_excluded_count.config(text=f"Hariç tutulan hesap: {len(legit)}")

    def load_excluded_accounts(self) -> None:
        if not os.path.exists(CONFIG_PATH):
            self._refresh_excluded_listbox([])
            return
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                cfg = yaml.safe_load(f) or {}
            legit = [str(x).strip() for x in (cfg.get("legitimate_accounts") or []) if x and str(x).strip()]
            self._refresh_excluded_listbox(legit)
        except Exception:
            self._refresh_excluded_listbox([])

    def _persist_excluded_accounts(self, legit: List[str]) -> None:
        if os.path.exists(CONFIG_PATH):
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                loaded = yaml.safe_load(f)
            cfg = loaded if isinstance(loaded, dict) else _default_config()
        else:
            cfg = _default_config()
        cfg["legitimate_accounts"] = legit
        _atomic_write_text(CONFIG_PATH, yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False))

        from core.database import AccountDatabase
        db = AccountDatabase(DATABASE_PATH)
        db.set_legitimate_accounts(legit)

        self._refresh_excluded_listbox(legit)
        self.txt_whitelist.delete("1.0", tk.END)
        self.txt_whitelist.insert(tk.END, "\n".join(legit))
        self.load_config_text()
        self.refresh_stats()

    def add_excluded_account(self) -> None:
        if self._is_busy():
            messagebox.showwarning("İşlem Devam Ediyor", "Aktif tarama tamamlanmadan hariç tutulanlar değiştirilemez.")
            return
        raw_url = self.ent_excluded_url.get().strip()
        if not raw_url:
            return
        parsed = urlparse(raw_url)
        if parsed.scheme.lower() not in ("http", "https") or not parsed.hostname:
            messagebox.showwarning(
                "Geçersiz Link",
                "Lütfen tam bir profil linki girin.\nÖrnek: https://www.instagram.com/kullaniciadiniz/",
            )
            return
        current = list(self.lst_excluded.get(0, tk.END))
        new_canon = _canonical_url_for_dedup(raw_url)
        if any(_canonical_url_for_dedup(x) == new_canon for x in current):
            messagebox.showinfo("Bilgi", "Bu hesap linki zaten hariç tutulanlar listesinde.")
            return
        current.append(raw_url)
        try:
            self._persist_excluded_accounts(current)
            self.ent_excluded_url.delete(0, tk.END)
        except Exception as exc:
            messagebox.showerror("Hata", f"Kaydedilirken hata oluştu: {exc}")

    def remove_excluded_account(self) -> None:
        if self._is_busy():
            messagebox.showwarning("İşlem Devam Ediyor", "Aktif tarama tamamlanmadan hariç tutulanlar değiştirilemez.")
            return
        sel = self.lst_excluded.curselection()
        if not sel:
            messagebox.showwarning("Uyarı", "Lütfen kaldırmak istediğiniz hesabı listeden seçin.")
            return
        current = [val for i, val in enumerate(self.lst_excluded.get(0, tk.END)) if i not in sel]
        try:
            self._persist_excluded_accounts(current)
        except Exception as exc:
            messagebox.showerror("Hata", f"Güncellenirken hata oluştu: {exc}")

    def save_target_form(self):
        if self._is_busy():
            messagebox.showwarning("İşlem Devam Ediyor", "Aktif tarama veya temizlik tamamlanmadan ayarlar değiştirilemez.")
            return
        try:
            if os.path.exists(CONFIG_PATH):
                with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                    loaded = yaml.safe_load(f)
                if loaded is None:
                    cfg = _default_config()
                elif not isinstance(loaded, dict):
                    messagebox.showerror(
                        "Yapılandırma Hatası",
                        "Mevcut config.yaml dosyası geçerli bir YAML sözlüğü değil. "
                        "Ayarlarınızın silinmemesi için önce '⚙️ Gelişmiş Ayarlar' sekmesinden düzeltin.",
                    )
                    return
                else:
                    cfg = loaded
            else:
                cfg = _default_config()

            names = _dedup_preserve_order([x.strip() for x in self.ent_names.get().split(",") if x.strip()])
            handles = _dedup_preserve_order([x.strip() for x in self.ent_handles.get().split(",") if x.strip()])
            keywords = _dedup_preserve_order([x.strip() for x in self.ent_keywords.get().split(",") if x.strip()])

            raw_whitelist = self.txt_whitelist.get("1.0", "end-1c").strip().replace(",", "\n").split("\n")
            legit = _dedup_preserve_order([x.strip() for x in raw_whitelist if x.strip()])

            if not handles:
                messagebox.showwarning("Eksik Bilgi", "Lütfen en az bir adet ana kullanıcı adı (rumuz) giriniz.")
                return

            if not isinstance(cfg.get("targets"), dict):
                cfg["targets"] = {}
            cfg["targets"]["full_names"] = names
            cfg["targets"]["base_handles"] = handles
            cfg["targets"]["context_keywords"] = keywords
            cfg["legitimate_accounts"] = legit

            dumped = yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False)
            _atomic_write_text(CONFIG_PATH, dumped)

            # Veritabanındaki whitelist'i de güncelle
            from core.database import AccountDatabase
            db = AccountDatabase(DATABASE_PATH)
            db.set_legitimate_accounts(legit)

            if hasattr(self, "lst_excluded"):
                self._refresh_excluded_listbox(legit)
            self.load_config_text()
            self.refresh_stats()
            messagebox.showinfo("Başarılı", "Hedef bilgileri ve güvenli hesap listeniz başarıyla kaydedildi!\nArtık 'Canlı Tarama' sekmesinden taramayı başlatabilirsiniz.")
        except yaml.YAMLError as ye:
            messagebox.showerror("YAML Hatası", f"Mevcut config.yaml dosyası bozuk görünüyor:\n{ye}\n\nLütfen 'Gelişmiş Ayarlar' sekmesinden düzeltin.")
        except Exception as e:
            messagebox.showerror("Hata", f"Kaydedilirken hata oluştu: {e}")

    def _build_accounts_tab(self):
        top_bar = tk.Frame(self.tab_accounts, bg="#0f172a")
        top_bar.pack(fill="x", pady=(0, 10))

        btn_refresh = tk.Button(top_bar, text="🔄 Yenile", font=("Segoe UI", 10, "bold"), bg="#3b82f6", fg="white", relief="flat", padx=10, pady=5, cursor="hand2", command=self.refresh_stats)
        btn_refresh.pack(side="left")

        self.btn_cleanup = tk.Button(top_bar, text="🧹 Kapananları Temizle", font=("Segoe UI", 10, "bold"), bg="#0f766e", fg="white", relief="flat", padx=10, pady=5, cursor="hand2", command=self.start_cleanup_closed)
        self.btn_cleanup.pack(side="left", padx=(8, 0))

        btn_export = tk.Button(top_bar, text="📋 Kanıt Dökümü Al", font=("Segoe UI", 10, "bold"), bg="#7c3aed", fg="white", relief="flat", padx=10, pady=5, cursor="hand2", command=self.export_evidence_file)
        btn_export.pack(side="left", padx=(8, 0))

        filter_lbl = tk.Label(top_bar, text=" Durum: ", font=("Segoe UI", 9, "bold"), fg="#f8fafc", bg="#0f172a")
        filter_lbl.pack(side="left", padx=(12, 3))

        self.filter_var = tk.StringVar(value="⚡ Son Tarama (Şüpheliler)")
        self.cmb_filter = ttk.Combobox(top_bar, textvariable=self.filter_var, state="readonly", width=24, font=("Segoe UI", 9))
        self.cmb_filter["values"] = (
            "⚡ Son Tarama (Şüpheliler)",
            "🚨 Tüm Şüpheliler (Eski + Yeni)",
            "Tüm Hesaplar",
            "👤 İsim Benzerliği (Masumlar)",
            "🛡️ Bana Ait (Beyaz Liste)",
            "⚖️ Şikayet Edilenler",
            "❌ Kapatılanlar"
        )
        self.cmb_filter.pack(side="left")
        self.cmb_filter.bind("<<ComboboxSelected>>", lambda e: self.load_accounts_table())

        plat_lbl = tk.Label(top_bar, text=" Platform: ", font=("Segoe UI", 9, "bold"), fg="#f8fafc", bg="#0f172a")
        plat_lbl.pack(side="left", padx=(8, 3))

        self.platform_filter_var = tk.StringVar(value="Tüm Platformlar")
        self.cmb_platform_filter = ttk.Combobox(top_bar, textvariable=self.platform_filter_var, state="readonly", width=15, font=("Segoe UI", 9))
        self.cmb_platform_filter["values"] = (
            "Tüm Platformlar",
            "Instagram",
            "Facebook",
            "TikTok",
            "Diğer",
        )
        self.cmb_platform_filter.pack(side="left")
        self.cmb_platform_filter.bind("<<ComboboxSelected>>", lambda e: self.load_accounts_table())

        date_lbl = tk.Label(top_bar, text=" Tarih: ", font=("Segoe UI", 9, "bold"), fg="#f8fafc", bg="#0f172a")
        date_lbl.pack(side="left", padx=(8, 3))

        self.date_filter_var = tk.StringVar(value="Tüm Zamanlar")
        self.cmb_date_filter = ttk.Combobox(top_bar, textvariable=self.date_filter_var, state="readonly", width=12, font=("Segoe UI", 9))
        self.cmb_date_filter["values"] = (
            "Tüm Zamanlar",
            "Son 24 Saat",
            "Son 7 Gün",
            "Son 30 Gün",
        )
        self.cmb_date_filter.pack(side="left")
        self.cmb_date_filter.bind("<<ComboboxSelected>>", lambda e: self.load_accounts_table())

        tree_frame = tk.Frame(self.tab_accounts, bg="#0f172a")
        tree_frame.pack(fill="both", expand=True)

        cols = ("Platform", "Kullanıcı Adı", "Görünen Ad / Başlık", "Durum", "Profil URL")
        self.tree = ttk.Treeview(tree_frame, columns=cols, show="headings", height=13, selectmode="extended")
        for col in cols:
            self.tree.heading(col, text=col)
            self.tree.column(col, width=130)
        self.tree.column("Profil URL", width=340)

        tree_scroll = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=tree_scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        tree_scroll.pack(side="right", fill="y")

        self.tree.bind("<Double-1>", self._on_account_double_click)
        self.tree.bind("<Button-3>", self._show_context_menu)

        self.context_menu = tk.Menu(self, tearoff=0, font=("Segoe UI", 10))
        self.context_menu.add_command(label="👤 İsim Benzerliği / Masum Olarak İşaretle", command=lambda: self.change_selected_status("IGNORED_INNOCENT"))
        self.context_menu.add_command(label="🚨 Şüpheli / Sahte Olarak İşaretle", command=lambda: self.change_selected_status("SUSPICIOUS"))
        self.context_menu.add_command(label="🛡️ Bana Ait (Beyaz Listeye Ekle)", command=lambda: self.change_selected_status("WHITELISTED"))
        self.context_menu.add_separator()
        self.context_menu.add_command(label="⚖️ Şikayet Edildi Olarak İşaretle", command=lambda: self.change_selected_status("REPORTED"))
        self.context_menu.add_command(label="❌ Kapatıldı Olarak İşaretle", command=lambda: self.change_selected_status("TAKEN_DOWN"))
        self.context_menu.add_separator()
        self.context_menu.add_command(label="🌐 Profili Tarayıcıda Aç", command=self.open_selected_profile)

        action_bar = tk.Frame(self.tab_accounts, bg="#1e293b", padx=10, pady=10, relief="groove", bd=1)
        action_bar.pack(fill="x", pady=(10, 0))

        lbl_action = tk.Label(action_bar, text="Seçili Hesabı İşaretle:", font=("Segoe UI", 10, "bold"), fg="#94a3b8", bg="#1e293b")
        lbl_action.pack(side="left", padx=5)

        b_innocent = tk.Button(action_bar, text="👤 İsim Benzerliği (Masum / Yok Say)", font=("Segoe UI", 9, "bold"), bg="#64748b", fg="white", relief="flat", padx=8, pady=4, cursor="hand2", command=lambda: self.change_selected_status("IGNORED_INNOCENT"))
        b_innocent.pack(side="left", padx=4)

        b_fake = tk.Button(action_bar, text="🚨 Şüpheli / Sahte", font=("Segoe UI", 9, "bold"), bg="#ef4444", fg="white", relief="flat", padx=8, pady=4, cursor="hand2", command=lambda: self.change_selected_status("SUSPICIOUS"))
        b_fake.pack(side="left", padx=4)

        b_mine = tk.Button(action_bar, text="🛡️ Bana Ait (Beyaz Liste)", font=("Segoe UI", 9, "bold"), bg="#10b981", fg="white", relief="flat", padx=8, pady=4, cursor="hand2", command=lambda: self.change_selected_status("WHITELISTED"))
        b_mine.pack(side="left", padx=4)

        b_rep = tk.Button(action_bar, text="⚖️ Şikayet Edildi", font=("Segoe UI", 9, "bold"), bg="#f59e0b", fg="white", relief="flat", padx=8, pady=4, cursor="hand2", command=lambda: self.change_selected_status("REPORTED"))
        b_rep.pack(side="left", padx=4)

        b_closed = tk.Button(action_bar, text="❌ Kapatıldı", font=("Segoe UI", 9, "bold"), bg="#991b1b", fg="white", relief="flat", padx=8, pady=4, cursor="hand2", command=lambda: self.change_selected_status("TAKEN_DOWN"))
        b_closed.pack(side="left", padx=4)

        b_open = tk.Button(action_bar, text="🌐 Profili Aç", font=("Segoe UI", 9, "bold"), bg="#0284c7", fg="white", relief="flat", padx=8, pady=4, cursor="hand2", command=self.open_selected_profile)
        b_open.pack(side="right", padx=4)

    def _build_photo_tab(self):
        panel = tk.Frame(self.tab_photo, bg="#1e293b", padx=20, pady=20, relief="groove", bd=1)
        panel.pack(fill="both", expand=True)

        lbl = tk.Label(panel, text="📸 Farklı İsimle Açılıp Fotoğrafınız/Yüzünüz Kullanılırsa:", font=("Segoe UI", 13, "bold"), fg="#f8fafc", bg="#1e293b")
        lbl.pack(anchor="w", pady=(0, 10))

        desc = tk.Label(panel, text=(
            "Saldırgan kullanıcı adını veya adınızı hiç kullanmasa bile, sadece sizin profil fotoğrafınızı veya yüzünüzü kullanarak\n"
            "açtığı sahte hesapları yakalamak için dünya çapında kullanılan yapay zeka yüz tanıma araçları entegre edilmiştir.\n\n"
            "Aşağıdaki araçlara fotoğrafınızı yüklediğinizde, internetteki tüm sosyal medya ağlarında yüzünüzün geçtiği\n"
            "bütün aktif hesaplar ve siteler saniyeler içinde listelenir:"
        ), font=("Segoe UI", 10), fg="#cbd5e1", bg="#1e293b", justify="left")
        desc.pack(anchor="w", pady=(0, 20))

        btn_frame = tk.Frame(panel, bg="#1e293b")
        btn_frame.pack(fill="x", pady=10)

        b1 = tk.Button(btn_frame, text="🔍 FaceCheck.ID (Yüz Biyometrisi ile Sosyal Medya Dedektifi)", font=("Segoe UI", 11, "bold"), bg="#6366f1", fg="white", relief="flat", padx=15, pady=10, cursor="hand2", command=lambda: webbrowser.open("https://facecheck.id/"))
        b1.pack(fill="x", pady=6)

        b2 = tk.Button(btn_frame, text="👁️ PimEyes (Otomatik Yeni Yüz Alarmı & Global Tarama)", font=("Segoe UI", 11, "bold"), bg="#8b5cf6", fg="white", relief="flat", padx=15, pady=10, cursor="hand2", command=lambda: webbrowser.open("https://pimeyes.com/"))
        b2.pack(fill="x", pady=6)

        b3 = tk.Button(btn_frame, text="🖼️ Yandex Görsel Arama (Yüz Eşleştirmede Çok Başarılı)", font=("Segoe UI", 11, "bold"), bg="#ec4899", fg="white", relief="flat", padx=15, pady=10, cursor="hand2", command=lambda: webbrowser.open("https://yandex.com/images/"))
        b3.pack(fill="x", pady=6)

        b4 = tk.Button(btn_frame, text="🔎 Google Lens (Görsel ve Profil Resmi Arama)", font=("Segoe UI", 11, "bold"), bg="#0284c7", fg="white", relief="flat", padx=15, pady=10, cursor="hand2", command=lambda: webbrowser.open("https://lens.google.com/"))
        b4.pack(fill="x", pady=6)

    def _build_settings_tab(self):
        panel = tk.Frame(self.tab_settings, bg="#1e293b", padx=20, pady=20)
        panel.pack(fill="both", expand=True)

        lbl = tk.Label(panel, text="⚙️ Ham Yapılandırma Dosyası (config.yaml):", font=("Segoe UI", 11, "bold"), fg="#f8fafc", bg="#1e293b")
        lbl.pack(anchor="w", pady=(0, 5))

        self.txt_config = scrolledtext.ScrolledText(panel, bg="#020617", fg="#f8fafc", font=("Consolas", 10), height=18)
        self.txt_config.pack(fill="both", expand=True, pady=5)
        self.load_config_text()

        btn_save = tk.Button(panel, text="💾 Ayarları Kaydet", font=("Segoe UI", 10, "bold"), bg="#3b82f6", fg="white", relief="flat", padx=15, pady=8, cursor="hand2", command=self.save_config_text)
        btn_save.pack(anchor="e", pady=10)

    def load_config_text(self):
        if os.path.exists(CONFIG_PATH):
            try:
                with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                    raw = f.read()
                self.txt_config.delete("1.0", tk.END)
                self.txt_config.insert(tk.END, raw)
            except Exception as exc:
                self._append_log(f"[!] config.yaml okunamadı: {exc}\n")

    def save_config_text(self):
        if self._is_busy():
            messagebox.showwarning("İşlem Devam Ediyor", "Aktif tarama veya temizlik tamamlanmadan ayarlar değiştirilemez.")
            return
        try:
            content = self.txt_config.get("1.0", "end-1c")
            if not content.strip():
                messagebox.showerror("Hata", "Yapılandırma dosyası boş bırakılamaz.")
                return

            cfg = yaml.safe_load(content)
            if not isinstance(cfg, dict):
                messagebox.showerror("Hata", "YAML kök yapısı bir anahtar/değer sözlüğü (mapping) olmalıdır.")
                return

            targets = cfg.get("targets")
            if targets is not None and not isinstance(targets, dict):
                messagebox.showerror("Hata", "'targets' bölümü bir sözlük (mapping) olmalıdır.")
                return
            if isinstance(targets, dict):
                for field in ("full_names", "base_handles", "context_keywords"):
                    val = targets.get(field)
                    if val is not None and not isinstance(val, list):
                        messagebox.showerror("Hata", f"'targets.{field}' bir liste olmalıdır.")
                        return

            settings = cfg.get("settings")
            if settings is not None and not isinstance(settings, dict):
                messagebox.showerror("Hata", "'settings' bölümü bir sözlük (mapping) olmalıdır.")
                return
            if isinstance(settings, dict):
                for field in ("schedule_times", "google_alerts_rss_urls"):
                    val = settings.get(field)
                    if val is not None and not isinstance(val, list):
                        messagebox.showerror("Hata", f"'settings.{field}' bir liste olmalıdır.")
                        return
                platforms = settings.get("platforms")
                if platforms is not None and not isinstance(platforms, dict):
                    messagebox.showerror("Hata", "'settings.platforms' bir sözlük (mapping) olmalıdır.")
                    return

            legit = cfg.get("legitimate_accounts")
            if legit is not None and not isinstance(legit, list):
                messagebox.showerror("Hata", "'legitimate_accounts' bir liste olmalıdır.")
                return

            _atomic_write_text(CONFIG_PATH, content.rstrip("\n") + "\n")

            from core.database import AccountDatabase
            db = AccountDatabase(DATABASE_PATH)
            db.set_legitimate_accounts([str(x).strip() for x in (legit or []) if x is not None and str(x).strip()])
            self.load_target_form()
            self.refresh_stats()
            messagebox.showinfo("Başarılı", "Yapılandırma dosyası başarıyla kaydedildi!")
        except yaml.YAMLError as e:
            messagebox.showerror("Hata", f"YAML sözdizimi hatalı:\n{e}")
        except Exception as e:
            messagebox.showerror("Hata", f"Yapılandırma kaydedilirken hata oluştu:\n{e}")

    def refresh_stats(self):
        if os.path.exists(DATABASE_PATH):
            try:
                with open(DATABASE_PATH, "r", encoding="utf-8") as f:
                    data = json.load(f)
                detected = data.get("detected_accounts") if isinstance(data, dict) else {}
                accounts = [a for a in (detected.values() if isinstance(detected, dict) else []) if isinstance(a, dict)]
                total = len(accounts)
                new_c = sum(1 for a in accounts if a.get("status") in ("NEW", "SUSPICIOUS"))
                innocent_c = sum(1 for a in accounts if a.get("status") == "IGNORED_INNOCENT")
                legit_c = sum(1 for a in accounts if a.get("status") == "WHITELISTED")
                self.lbl_stats.config(text=f"Kayıtlı: {total} | 🚨 Şüpheli: {new_c} | 👤 İsim Benzeri: {innocent_c} | ✅ Beyaz Liste: {legit_c}")
            except Exception as exc:
                self._append_log(f"[!] Veritabanı istatistikleri okunamadı: {exc}\n")
        else:
            self.lbl_stats.config(text="Kayıtlı: 0 | 🚨 Şüpheli: 0 | 👤 İsim Benzeri: 0 | ✅ Beyaz Liste: 0")
        self.load_accounts_table()

    def load_accounts_table(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
        self._tree_item_keys.clear()

        filter_choice = getattr(self, "filter_var", None)
        selected_filter = filter_choice.get() if filter_choice else "Tüm Hesaplar"
        selected_platform = self.platform_filter_var.get() if hasattr(self, "platform_filter_var") else "Tüm Platformlar"
        selected_date = self.date_filter_var.get() if hasattr(self, "date_filter_var") else "Tüm Zamanlar"

        now_utc = datetime.now(timezone.utc)
        cutoff: Optional[datetime] = None
        if selected_date == "Son 24 Saat":
            cutoff = now_utc - timedelta(hours=24)
        elif selected_date == "Son 7 Gün":
            cutoff = now_utc - timedelta(days=7)
        elif selected_date == "Son 30 Gün":
            cutoff = now_utc - timedelta(days=30)

        status_names = {
            "NEW": "🚨 Yeni İnceleme",
            "SUSPICIOUS": "🚨 Şüpheli / Sahte",
            "IGNORED_INNOCENT": "👤 İsim Benzerliği",
            "WHITELISTED": "✅ Bana Ait",
            "REPORTED": "⚖️ Şikayet Edildi",
            "TAKEN_DOWN": "❌ Kapatıldı"
        }

        if os.path.exists(DATABASE_PATH):
            try:
                with open(DATABASE_PATH, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if not isinstance(data, dict):
                    return
                detected = data.get("detected_accounts")
                if not isinstance(detected, dict):
                    return

                last_scan_id = data.get("last_scan_id")
                for db_key, acc in detected.items():
                    if not isinstance(acc, dict):
                        continue
                    raw_status = acc.get("status", "NEW")

                    if selected_filter == "⚡ Son Tarama (Şüpheliler)":
                        if raw_status not in ("NEW", "SUSPICIOUS"):
                            continue
                        if last_scan_id and acc.get("last_scan_id") != last_scan_id:
                            continue
                    elif selected_filter == "🚨 Tüm Şüpheliler (Eski + Yeni)" and raw_status not in ("NEW", "SUSPICIOUS"):
                        continue
                    elif selected_filter == "👤 İsim Benzerliği (Masumlar)" and raw_status != "IGNORED_INNOCENT":
                        continue
                    elif selected_filter == "🛡️ Bana Ait (Beyaz Liste)" and raw_status != "WHITELISTED":
                        continue
                    elif selected_filter == "⚖️ Şikayet Edilenler" and raw_status != "REPORTED":
                        continue
                    elif selected_filter == "❌ Kapatılanlar" and raw_status != "TAKEN_DOWN":
                        continue

                    acc_plat = str(acc.get("platform") or "-")
                    acc_plat_norm = acc_plat.strip().lower()
                    if selected_platform == "Diğer":
                        if acc_plat_norm in ("instagram", "facebook", "tiktok"):
                            continue
                    elif selected_platform != "Tüm Platformlar" and acc_plat_norm != selected_platform.strip().lower():
                        continue

                    if cutoff is not None:
                        ts_raw = acc.get("first_detected_at") or acc.get("last_seen_at") or ""
                        ts_utc = _parse_iso_timestamp(ts_raw)
                        if ts_utc is None or ts_utc < cutoff:
                            continue

                    display_status = status_names.get(raw_status, raw_status)
                    iid = self.tree.insert("", tk.END, values=(
                        acc_plat,
                        acc.get("username", "-"),
                        (acc.get("display_name") or "-")[:35],
                        display_status,
                        acc.get("url", "-")
                    ))
                    self._tree_item_keys[iid] = db_key
            except Exception as exc:
                self._append_log(f"[!] Hesap tablosu yüklenemedi: {exc}\n")

    def _show_context_menu(self, event):
        item = self.tree.identify_row(event.y)
        if item:
            if item not in self.tree.selection():
                self.tree.selection_set(item)
            self.context_menu.post(event.x_root, event.y_root)

    def _resolve_tree_key(self, item: str) -> str:
        if item in self._tree_item_keys:
            return self._tree_item_keys[item]
        values = self.tree.item(item, "values")
        if len(values) >= 2:
            return f"{str(values[0]).lower()}:{str(values[1]).lower().strip('@/ ')}"
        return ""

    def change_selected_status(self, new_status: str):
        if self._is_busy():
            messagebox.showwarning("İşlem Devam Ediyor", "Aktif tarama veya temizlik tamamlanmadan hesap durumları değiştirilemez.")
            return

        items = self.tree.selection()
        if not items:
            messagebox.showwarning("Uyarı", "Lütfen önce tablodan bir veya daha fazla hesap seçin.")
            return

        keys = [k for k in (self._resolve_tree_key(item) for item in items) if k]
        if not keys:
            messagebox.showwarning("Uyarı", "Seçili hesap anahtarları okunamadı.")
            return

        if not os.path.exists(DATABASE_PATH):
            messagebox.showwarning("Uyarı", "Veritabanı dosyası bulunamadı.")
            return

        try:
            with open(DATABASE_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict) or not isinstance(data.get("detected_accounts"), dict):
                messagebox.showerror("Hata", "Veritabanı biçimi geçersiz.")
                return

            detected = data["detected_accounts"]
            updated = 0
            added_whitelist_urls: List[str] = []
            for key in keys:
                if key in detected and isinstance(detected[key], dict):
                    acc = detected[key]
                    acc["status"] = new_status
                    # Kullanıcı kararını kilitle: sonraki taramalarda otomatik ezilmez ve listeye dönmez
                    acc["user_marked"] = True
                    if new_status == "REPORTED":
                        acc["reported"] = True
                    updated += 1
                    if new_status == "WHITELISTED":
                        raw_url = str(acc.get("url") or "").strip()
                        if raw_url.startswith(("http://", "https://")):
                            added_whitelist_urls.append(raw_url)

            if updated == 0:
                messagebox.showwarning("Uyarı", "Seçili hesaplar veritabanında bulunamadı. Lütfen tabloyu yenileyin.")
                return

            if added_whitelist_urls:
                raw_existing_legit = data.get("legitimate_accounts")
                existing_legit = [
                    str(x).strip()
                    for x in (raw_existing_legit if isinstance(raw_existing_legit, list) else [])
                    if x is not None and str(x).strip()
                ]
                existing_canon = {_canonical_url_for_dedup(x) for x in existing_legit}
                for u in added_whitelist_urls:
                    u_canon = _canonical_url_for_dedup(u)
                    if u_canon and u_canon not in existing_canon:
                        existing_legit.append(u)
                        existing_canon.add(u_canon)
                data["legitimate_accounts"] = existing_legit

            _atomic_write_text(DATABASE_PATH, json.dumps(data, ensure_ascii=False, indent=2))

            cfg: Dict[str, Any] = {}
            cfg_valid = False
            if os.path.exists(CONFIG_PATH):
                try:
                    with open(CONFIG_PATH, "r", encoding="utf-8") as cf:
                        loaded_cfg = yaml.safe_load(cf)
                    if isinstance(loaded_cfg, dict):
                        cfg = loaded_cfg
                        cfg_valid = True
                except Exception as cfg_exc:
                    self._append_log(f"[!] config.yaml okunamadı (beyaz liste senkronu atlandı): {cfg_exc}\n")

            if added_whitelist_urls and cfg_valid:
                raw_cfg_legit = cfg.get("legitimate_accounts")
                cfg_legit = [
                    str(x).strip()
                    for x in (raw_cfg_legit if isinstance(raw_cfg_legit, list) else [])
                    if x is not None and str(x).strip()
                ]
                cfg_canon = {_canonical_url_for_dedup(x) for x in cfg_legit}
                changed_cfg = False
                for u in added_whitelist_urls:
                    u_canon = _canonical_url_for_dedup(u)
                    if u_canon and u_canon not in cfg_canon:
                        cfg_legit.append(u)
                        cfg_canon.add(u_canon)
                        changed_cfg = True
                if changed_cfg:
                    cfg["legitimate_accounts"] = cfg_legit
                    _atomic_write_text(CONFIG_PATH, yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False))
                    self.load_target_form()
                    self.load_config_text()

            targets_cfg = cfg.get("targets") if isinstance(cfg.get("targets"), dict) else {}
            from core.report_builder import ReportBuilder
            rb = ReportBuilder(REPORTS_DIR)
            rb.generate_html_report(
                [a for a in detected.values() if isinstance(a, dict)],
                targets_cfg.get("full_names") or [],
                targets_cfg.get("base_handles") or [],
                last_scan_id=data.get("last_scan_id"),
            )

            self.refresh_stats()
            status_tr = {
                "IGNORED_INNOCENT": "İsim Benzerliği (Masum / Yok Say)",
                "SUSPICIOUS": "Şüpheli / Sahte",
                "WHITELISTED": "Bana Ait (Beyaz Liste)",
                "REPORTED": "Şikayet Edildi",
                "TAKEN_DOWN": "Kapatıldı"
            }.get(new_status, new_status)
            messagebox.showinfo("Durum Güncellendi", f"{updated} hesap '{status_tr}' olarak işaretlendi!")
        except Exception as e:
            messagebox.showerror("Hata", f"Durum güncellenirken hata oluştu: {e}")

    def export_evidence_file(self):
        if not os.path.exists(DATABASE_PATH):
            messagebox.showinfo("Bilgi", "Henüz dışa aktarılacak kayıt yok.")
            return
        try:
            selected = self.tree.selection()
            target_items = selected if selected else self.tree.get_children()
            if not target_items:
                messagebox.showinfo("Bilgi", "Mevcut filtrede dışa aktarılacak hesap bulunamadı.")
                return

            from core.database import AccountDatabase
            db = AccountDatabase(DATABASE_PATH)
            detected = db.data.get("detected_accounts") if isinstance(db.data, dict) else {}
            if not isinstance(detected, dict):
                messagebox.showinfo("Bilgi", "Dışa aktarılacak hesap bulunamadı.")
                return

            accounts: List[Dict[str, Any]] = []
            seen_keys = set()
            for item in target_items:
                key = self._resolve_tree_key(item)
                if key and key not in seen_keys and key in detected and isinstance(detected[key], dict):
                    seen_keys.add(key)
                    accounts.append(detected[key])

            if not accounts:
                messagebox.showinfo("Bilgi", "Dışa aktarılacak hesap bulunamadı.")
                return

            txt_path, csv_path = db.export_evidence(REPORTS_DIR, accounts)
            messagebox.showinfo(
                "Kanıt Dökümü Hazır",
                f"{len(accounts)} hesap kaydedildi:\n- {txt_path}\n- {csv_path}"
            )
            _open_local_file(txt_path)
        except Exception as e:
            messagebox.showerror("Hata", f"Kanıt dökümü oluşturulamadı: {e}")

    def open_selected_profile(self):
        items = self.tree.selection()
        if not items:
            messagebox.showwarning("Uyarı", "Lütfen önce tablodan bir hesap seçin.")
            return
        values = self.tree.item(items[0], "values")
        url = str(values[4]).strip() if len(values) >= 5 else ""
        if url.startswith(("http://", "https://")):
            webbrowser.open(url)
        else:
            messagebox.showwarning("Uyarı", "Seçili hesabın geçerli bir profil bağlantısı yok.")

    def _on_account_double_click(self, event):
        self.open_selected_profile()

    def open_html_report(self):
        if os.path.exists(REPORT_PATH):
            _open_html_file(REPORT_PATH)
        else:
            messagebox.showinfo("Bilgi", "Henüz bir tarama raporu oluşturulmamış. Lütfen önce 'Taramayı Başlat' butonuna basın.")

    def start_scan(self):
        if self._is_busy():
            messagebox.showwarning("İşlem Devam Ediyor", "Zaten aktif bir tarama veya temizlik işlemi çalışıyor.")
            return
        self._active_task = "scan"
        self._set_busy_ui("scan")
        self._append_log(f"\n[{datetime.now().strftime('%H:%M:%S')}] Yeni tarama başlatıldı...\n")

        cmd = [_get_python_executable(), "-u", os.path.join(SCRIPT_DIR, "run_scanner.py"), "--no-open-report"]
        threading.Thread(
            target=self._run_subprocess_worker,
            args=(cmd, self._on_scan_finished),
            daemon=True,
        ).start()

    def start_cleanup_closed(self):
        if self._is_busy():
            messagebox.showwarning("İşlem Devam Ediyor", "Zaten aktif bir tarama veya temizlik işlemi çalışıyor.")
            return
        self._active_task = "cleanup"
        self._set_busy_ui("cleanup")
        self._append_log(f"\n[{datetime.now().strftime('%H:%M:%S')}] Kapanan hesaplar kontrol ediliyor...\n")

        cmd = [_get_python_executable(), "-u", os.path.join(SCRIPT_DIR, "run_scanner.py"), "--temizle", "--no-open-report"]
        threading.Thread(
            target=self._run_subprocess_worker,
            args=(cmd, self._on_cleanup_finished),
            daemon=True,
        ).start()

    def _run_subprocess_worker(self, cmd: List[str], on_finish: Callable[[int, Optional[str]], None]):
        returncode = -1
        error_msg: Optional[str] = None
        proc: Optional[subprocess.Popen] = None
        try:
            creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                cwd=SCRIPT_DIR,
                env=_build_subprocess_env(),
                creationflags=creationflags,
            )
            with self._proc_lock:
                self._active_proc = proc
            if self._closing:
                self._terminate_active_process()
                return

            if proc.stdout is not None:
                for line in proc.stdout:
                    if self._closing:
                        break
                    self._safe_after(self._append_log, line)

            returncode = proc.wait()
        except Exception as exc:
            error_msg = str(exc)
            returncode = -1
        finally:
            if proc is not None and proc.stdout is not None:
                try:
                    proc.stdout.close()
                except Exception:
                    pass
            with self._proc_lock:
                if self._active_proc is proc:
                    self._active_proc = None
            if not self._closing:
                self._safe_after(on_finish, returncode, error_msg)

    def _on_cleanup_finished(self, returncode: int, error_msg: Optional[str] = None):
        if self._closing or not self.winfo_exists():
            return
        self._active_task = None
        self._set_busy_ui(None)
        self.refresh_stats()
        if error_msg or returncode != 0:
            detail = f" ({error_msg})" if error_msg else ""
            self._append_log(f"\n❌ Kapanan hesap temizliği hata ile sonlandı (Çıkış kodu: {returncode}){detail}.\n")
            messagebox.showerror(
                "Temizlik Hatası",
                f"Kapanan hesap kontrolü başarısız oldu (Çıkış kodu: {returncode}).\n"
                f"{error_msg or 'Ayrıntılar için Canlı Tarama sekmesindeki günlüğü inceleyin.'}",
            )
            return
        self._append_log("\n✅ Kapatılmış hesap temizliği tamamlandı.\n")
        messagebox.showinfo("Temizlik Tamamlandı", "Kapatılmış hesaplar kontrol edilip 'Kapatıldı' bölümüne taşındı.")

    def _append_log(self, line: str):
        if self._closing or not self.winfo_exists():
            return
        try:
            self.txt_log.insert(tk.END, line)
            self.txt_log.see(tk.END)
        except tk.TclError:
            pass

    def _on_scan_finished(self, returncode: int, error_msg: Optional[str] = None):
        if self._closing or not self.winfo_exists():
            return
        self._active_task = None
        self._set_busy_ui(None)
        self.refresh_stats()
        if error_msg or returncode != 0:
            detail = f" ({error_msg})" if error_msg else ""
            self._append_log(f"\n❌ Tarama hata ile sonlandı (Çıkış kodu: {returncode}){detail}.\n")
            messagebox.showerror(
                "Tarama Hatası",
                f"Tarama hata ile sonlandı (Çıkış kodu: {returncode}).\n"
                f"{error_msg or 'Ayrıntılar için günlük çıktısını inceleyin.'}",
            )
            return
        self._append_log("\n✅ Tarama başarıyla tamamlandı! HTML raporu güncellendi.\n")
        if os.path.exists(REPORT_PATH):
            self.open_html_report()


if __name__ == "__main__":
    app = UniversalScannerGUI()
    app.mainloop()
