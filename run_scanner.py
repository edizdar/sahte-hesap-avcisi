"""
Sahte Hesap Avcısı - Evrensel Tarama Motoru
Herhangi bir kullanıcı veya marka için sosyal medyada taklit, sahte ve typosquatting hesapları tespit eder.
"""

import sys
import os
import shutil
import yaml
import asyncio
import webbrowser
from pathlib import Path
from typing import Dict, List, Tuple

# pythonw.exe (Windows Görev Zamanlayıcı) altında sys.stdout/sys.stderr None olabilir
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w", encoding="utf-8")

# Windows terminal UTF-8 uyumluluğu
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TaskProgressColumn
from rich.panel import Panel

from core.generator import UsernamePermutationGenerator
from core.database import AccountDatabase
from core.name_matcher import NameMatcher
from core.platform_checker import PlatformChecker
from core.osint_searcher import OsintSearcher
from core.report_builder import ReportBuilder
from core.desktop_notifier import notify_new_accounts, send_desktop_notification

CONFIG_PATH = os.path.join(SCRIPT_DIR, "config.yaml")
EXAMPLE_CONFIG_PATH = os.path.join(SCRIPT_DIR, "config.example.yaml")
DB_PATH = os.path.join(SCRIPT_DIR, "data", "database.json")
REPORTS_DIR = os.path.join(SCRIPT_DIR, "reports")


def load_config(config_path: str = CONFIG_PATH) -> dict:
    if not os.path.exists(config_path):
        if os.path.abspath(config_path) == os.path.abspath(CONFIG_PATH) and os.path.exists(EXAMPLE_CONFIG_PATH):
            shutil.copyfile(EXAMPLE_CONFIG_PATH, config_path)
        else:
            raise FileNotFoundError(f"Yapılandırma dosyası bulunamadı: {config_path}")
    with open(config_path, "r", encoding="utf-8") as f:
        loaded = yaml.safe_load(f)
    if loaded is None:
        return {}
    if not isinstance(loaded, dict):
        raise ValueError(f"Geçersiz yapılandırma formatı (sözlük bekleniyordu): {config_path}")
    return loaded


def _as_file_uri(file_path: str) -> str:
    return Path(file_path).resolve().as_uri()


def _format_handle(username: str) -> str:
    u = str(username or "").strip()
    if u.lower().startswith("profile.php"):
        return u
    return f"@{u}"


def _evaluate_and_record(
    db: AccountDatabase,
    name_matcher: NameMatcher,
    acc: Dict,
    newly_found_accounts: List[Dict],
) -> Tuple[str, str]:
    """Yeni veya yeniden aktif olan bir hesabı NameMatcher ile değerlendirir ve kaydeder."""
    prior_notes = acc.get("notes") or ""
    is_reactivated = "yeniden aktif oldu" in prior_notes.lower()
    eval_status, reason = name_matcher.evaluate(
        acc["username"],
        acc.get("display_name", ""),
        bio=acc.get("bio", ""),
    )
    if is_reactivated:
        if eval_status == "IGNORED_INNOCENT":
            eval_status = "NEW"
            reason = prior_notes
        else:
            reason = f"⚠️ Daha önce kapatılmış hesap yeniden aktif oldu! ({reason})"
    db.update_account_status(acc["key"], eval_status, reason)
    if eval_status != "IGNORED_INNOCENT":
        newly_found_accounts.append(acc)
    return eval_status, reason


async def recheck_closed_accounts(
    db: AccountDatabase,
    checker: PlatformChecker,
    console: Console,
) -> int:
    """Elle kilitlenmemiş (user_marked=False) NEW/SUSPICIOUS/REPORTED hesapların hâlâ açık olup olmadığını kontrol eder."""
    targets = [
        acc for acc in db.get_all_detected()
        if acc.get("status") in ("NEW", "SUSPICIOUS", "REPORTED")
        and not acc.get("user_marked")
    ]
    if not targets:
        return 0

    console.print(f"\n[bold yellow]🧹 Mevcut {len(targets)} şüpheli/raporlu hesap yeniden doğrulanıyor...[/bold yellow]")
    closed_count = 0

    async def check_one(acc: dict):
        nonlocal closed_count
        try:
            res = await checker.check_by_platform(
                acc.get("platform", ""),
                acc.get("username", ""),
                url=acc.get("url", ""),
            )
            if isinstance(res, dict) and not res.get("exists") and res.get("confirmed_missing"):
                db.update_account_status(
                    acc["key"],
                    "TAKEN_DOWN",
                    "Hesap kapatılmış (otomatik doğrulama)",
                )
                closed_count += 1
                console.print(f"  [dim]✓ Kapatılmış, listeden düşüldü:[/dim] [{acc.get('platform')}] {_format_handle(acc.get('username', ''))}")
        except Exception as exc:
            console.print(f"  [dim]! Yeniden doğrulama hatası ({acc.get('key')}): {exc}[/dim]")

    batch_size = 20
    for i in range(0, len(targets), batch_size):
        await asyncio.gather(*(check_one(a) for a in targets[i:i + batch_size]))

    console.print(f"  [green]✓[/green] Toplam {closed_count} kapatılmış hesap 'Kapatıldı' bölümüne taşındı.")
    return closed_count


async def main():
    console = Console()
    console.print(Panel.fit(
        "[bold cyan]🛡️ SAHTE HESAP AVCISI (Universal Impersonation Radar)[/bold cyan]\n"
        "[dim]Sosyal Medya Taklit & Typosquatting Profil Avcısı[/dim]",
        border_style="cyan"
    ))

    # 1. Yapılandırmayı Yükle
    config = load_config(CONFIG_PATH)
    targets = config.get("targets") or {}
    if not isinstance(targets, dict):
        targets = {}
    full_names = [str(x).strip() for x in (targets.get("full_names") or []) if x is not None and str(x).strip()]
    base_handles = [str(x).strip() for x in (targets.get("base_handles") or []) if x is not None and str(x).strip()]
    context_keywords = [str(x).strip() for x in (targets.get("context_keywords") or []) if x is not None and str(x).strip()]
    legitimate_accounts = [str(x).strip() for x in (config.get("legitimate_accounts") or []) if x is not None and str(x).strip()]
    settings = config.get("settings") or {}
    if not isinstance(settings, dict):
        settings = {}

    # Kullanıcı henüz ayar yapmamışsa uyar
    if not base_handles or (base_handles == ["ornekrumuz"] and full_names == ["Örnek Ad Soyad"]):
        console.print("[bold yellow]⚠️ DİKKAT: Henüz taranacak kişi bilgileri tanımlanmamış![/bold yellow]")
        console.print("[dim]Lütfen 'app_gui.py' üzerinden veya 'config.yaml' dosyasından taranacak isim ve rumuzları giriniz.[/dim]\n")

    depth = str(settings.get("depth") or "standard").strip().lower()
    enable_osint = bool(settings.get("enable_osint", True))
    enable_direct = bool(settings.get("enable_direct_check", True))
    try:
        concurrency = max(1, min(64, int(settings.get("concurrency") or 12)))
    except (TypeError, ValueError):
        concurrency = 12
    try:
        timeout = max(1.0, float(settings.get("timeout") or 5.0))
    except (TypeError, ValueError):
        timeout = 5.0
    enabled_platforms = settings.get("platforms") or {}
    if not isinstance(enabled_platforms, dict):
        enabled_platforms = {}
    google_alerts_rss_urls = settings.get("google_alerts_rss_urls") or []
    if not isinstance(google_alerts_rss_urls, list):
        google_alerts_rss_urls = []
    no_open_report = "--no-open-report" in sys.argv
    only_cleanup = "--temizle" in sys.argv

    # 2. Modülleri Başlat
    name_matcher = NameMatcher(full_names, base_handles, context_keywords)
    db = AccountDatabase(DB_PATH)
    db.set_legitimate_accounts(legitimate_accounts)
    report_builder = ReportBuilder(REPORTS_DIR)

    newly_found_accounts: List[Dict] = []

    if only_cleanup:
        async with PlatformChecker(
            concurrency=concurrency,
            timeout=timeout,
            enabled_platforms=enabled_platforms,
        ) as checker:
            await recheck_closed_accounts(db, checker, console)
        all_accounts = db.get_all_detected()
        html_file = report_builder.generate_html_report(
            all_accounts,
            full_names,
            base_handles,
            last_scan_id=db.get_last_scan_id(),
        )
        file_uri = _as_file_uri(html_file)
        console.print(f"[bold green]📄 Güncel HTML Raporu Hazır:[/bold green] [link={file_uri}]{file_uri}[/link]")
        return

    scan_id = db.start_scan()

    # 3. Adım 0: Mevcut şüpheli/raporlu hesaplardan kapatılanları otomatik temizle
    async with PlatformChecker(
        concurrency=concurrency,
        timeout=timeout,
        enabled_platforms=enabled_platforms,
    ) as checker:
        await recheck_closed_accounts(db, checker, console)

        # 3. Adım 1: Arama Motoru OSINT ve Google Alerts RSS Taraması
        osint = OsintSearcher(timeout=max(timeout, 8.0))
        osint_results = []
        if google_alerts_rss_urls:
            rss_results = osint.fetch_google_alerts_rss(google_alerts_rss_urls)
            console.print(f"  [green]✓[/green] Google Alerts RSS ile {len(rss_results)} kayıt okundu.")
            osint_results.extend(rss_results)

        if enable_osint and (full_names or base_handles):
            console.print("\n[bold yellow]🔍 1. Aşama: Sosyal Ağlarda İsim ve Biyografi OSINT Taraması Yapılıyor...[/bold yellow]")
            ddg_results = osint.find_social_profiles(
                full_names,
                base_handles,
                enabled_platforms=enabled_platforms,
            )
            osint_results.extend(ddg_results)
            console.print(f"  [green]✓[/green] OSINT ile {len(ddg_results)} potansiyel profil indekslendi.")
            if osint.rate_limited:
                console.print("  [bold yellow]⚠️ DuckDuckGo hız limiti algılandı (OSINT eksik dönmüş olabilir).[/bold yellow]")

        for item in osint_results:
            is_new, acc = db.add_or_update_account(
                platform=item["platform"],
                username=item["username"],
                url=item["url"],
                display_name=item.get("display_name", ""),
                bio=item.get("bio", ""),
                discovery_source=item.get("source", "osint_search"),
                scan_id=scan_id,
            )
            if is_new:
                _evaluate_and_record(db, name_matcher, acc, newly_found_accounts)

        # 4. Adım 2: Akıllı Varyasyon & Typosquatting Üretimi
        console.print(f"\n[bold yellow]🧠 2. Aşama: Akıllı Varyasyonlar ve Typosquatting İhtimalleri Üretiliyor (Mod: {depth})...[/bold yellow]")
        generator = UsernamePermutationGenerator(
            base_handles=base_handles,
            full_names=full_names,
            context_keywords=context_keywords
        )
        variations = sorted(list(generator.generate(depth=depth)))
        console.print(f"  [green]✓[/green] Toplam {len(variations)} farklı kullanıcı adı varyasyonu hesaplandı.")
        if variations:
            console.print(f"  [dim]Örnekler: {', '.join(variations[:8])}...[/dim]")

        # 5. Adım 3: Platformlarda Doğrudan Varlık Kontrolü
        if enable_direct and variations:
            console.print("\n[bold yellow]⚡ 3. Aşama: Varyasyonlar Platformlarda Asenkron Taranıyor...[/bold yellow]")

            with Progress(
                SpinnerColumn(),
                TextColumn("[progress.description]{task.description}"),
                BarColumn(),
                TaskProgressColumn(),
                console=console
            ) as progress:
                task = progress.add_task("[cyan]Kullanıcı adları denetleniyor...", total=len(variations))

                async def scan_single(candidate):
                    try:
                        results = await checker.check_all_platforms(candidate)
                        for res in results:
                            is_new, acc = db.add_or_update_account(
                                platform=res["platform"],
                                username=res["username"],
                                url=res["url"],
                                display_name=res.get("display_name", ""),
                                bio=res.get("bio", ""),
                                discovery_source="direct_scan",
                                scan_id=scan_id,
                            )
                            if is_new:
                                eval_status, _ = _evaluate_and_record(db, name_matcher, acc, newly_found_accounts)
                                if eval_status != "IGNORED_INNOCENT":
                                    progress.console.print(
                                        f"  [red]🚨 YENİ ŞÜPHELİ:[/red] [{res['platform']}] "
                                        f"{_format_handle(res['username'])} ({res.get('display_name', '')})"
                                    )
                    except Exception as exc:
                        progress.console.print(f"  [dim]! Tarama hatası ({candidate}): {exc}[/dim]")
                    finally:
                        progress.advance(task)

                batch_size = 30
                for i in range(0, len(variations), batch_size):
                    batch = variations[i:i+batch_size]
                    await asyncio.gather(*(scan_single(cand) for cand in batch))

    # 6. Raporlama
    all_accounts = db.get_all_detected()
    console.print("\n")
    report_builder.print_console_summary(newly_found_accounts, all_accounts)

    html_file = report_builder.generate_html_report(
        all_accounts,
        full_names,
        base_handles,
        last_scan_id=scan_id,
    )
    file_uri = _as_file_uri(html_file)
    console.print(f"[bold green]📄 Görsel HTML Raporu Hazır:[/bold green] [link={file_uri}]{file_uri}[/link]")

    if newly_found_accounts:
        should_open_report = bool(settings.get("auto_open_report_on_new", True)) and not no_open_report
        if settings.get("desktop_notification", True):
            notify_new_accounts(
                newly_found_accounts,
                sound=bool(settings.get("notification_sound", True)),
                opening_report=should_open_report,
            )
        if should_open_report:
            try:
                webbrowser.open(file_uri)
            except Exception as exc:
                console.print(f"  [dim]! Rapor tarayıcıda açılamadı: {exc}[/dim]")


if __name__ == "__main__":
    if "--test-bildirim" in sys.argv:
        ok = send_desktop_notification(
            "Sahte Hesap Avcısı Test Bildirimi",
            "Bilgisayar uyarıları çalışıyor. Yeni şüpheli hesap bulunduğunda burada bildirim alacaksınız.",
            sound=True,
        )
        raise SystemExit(0 if ok else 1)
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n[!] Tarama kullanıcı tarafından durduruldu.", file=sys.stderr)
        raise SystemExit(130)
    except Exception as exc:
        print(f"[HATA] Tarama tamamlanamadı: {exc}", file=sys.stderr)
        raise SystemExit(1)
