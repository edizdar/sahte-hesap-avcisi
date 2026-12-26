"""
Raporlama ve Arayüz Modülü
Konsol için 'rich' tabloları ve tarayıcıda açılabilecek görsel HTML raporu üretir.
Rapor üzerinde doğrudan Instagram, X, TikTok, Facebook taklit hesap şikayet formu linkleri bulunur.
"""

import html
import os
import sys
import tempfile
import time
from datetime import datetime
from typing import List, Dict, Optional
from urllib.parse import urlparse


def _safe_href(raw_url: str) -> str:
    """Yalnızca http/https URL'lerine izin vererek javascript:/data: XSS saldırılarını engeller."""
    text = str(raw_url or "").strip()
    if not text:
        return "#"
    parsed = urlparse(text)
    if parsed.scheme.lower() in ("http", "https") and parsed.netloc:
        return html.escape(text, quote=True)
    return "#"


def _format_handle_html(username: object) -> str:
    raw = str(username or "-")
    if raw.lower().startswith("profile.php"):
        return html.escape(raw)
    return f"@{html.escape(raw)}"

REPORT_LINKS = {
    "Instagram": "https://help.instagram.com/contact/636276399721841",
    "X (Twitter)": "https://help.twitter.com/forms/impersonation",
    "TikTok": "https://www.tiktok.com/legal/report/feedback",
    "Pinterest": "https://help.pinterest.com/tr/article/report-something-on-pinterest",
    "Snapchat": "https://help.snapchat.com/hc/tr/requests/new?ticket_form_id=360000002843",
    "Facebook": "https://www.facebook.com/help/contact/295309487309948",
    "Telegram": "https://t.me/notoscam",
    "YouTube": "https://support.google.com/youtube/answer/2801947",
    "Threads": "https://help.instagram.com/contact/636276399721841",
    "GitHub": "https://support.github.com/contact/report-abuse"
}

PLATFORM_COLORS = {
    "Instagram": "#E1306C",
    "X (Twitter)": "#1DA1F2",
    "TikTok": "#000000",
    "Pinterest": "#E60023",
    "Snapchat": "#EAB308",
    "Facebook": "#1877F2",
    "Telegram": "#0088cc",
    "YouTube": "#FF0000",
    "Threads": "#101010",
    "GitHub": "#24292e"
}

class ReportBuilder:
    def __init__(self, output_dir: str = "reports"):
        self.output_dir = output_dir or "reports"
        os.makedirs(self.output_dir, exist_ok=True)

    def print_console_summary(self, new_accounts: List[Dict], all_accounts: List[Dict]):
        if sys.stdout is None:
            return
        from rich.console import Console
        from rich.table import Table
        from rich.panel import Panel

        console = Console()

        if new_accounts:
            console.print(Panel(f"[bold red]⚠️ DİKKAT: {len(new_accounts)} YENİ ŞÜPHELİ HESAP TESPİT EDİLDİ![/bold red]", border_style="red"))
            table = Table(title="🚨 Yeni Keşfedilen Sahte/Şüpheli Hesaplar", header_style="bold yellow")
            table.add_column("Platform", style="cyan")
            table.add_column("Kullanıcı Adı", style="bold white")
            table.add_column("Profil Linki", style="blue")
            table.add_column("Profil Başlığı / Ad", style="magenta")
            table.add_column("Şikayet Formu Linki", style="green")

            for acc in new_accounts:
                platform = str(acc.get("platform") or "Bilinmiyor")
                report_link = REPORT_LINKS.get(platform, "#")
                display = str(acc.get("display_name") or "-")[:40]
                table.add_row(
                    platform,
                    str(acc.get("username") or "-"),
                    str(acc.get("url") or "-"),
                    display,
                    report_link
                )
            console.print(table)
        else:
            console.print(Panel("[bold green]✅ Yeni açılmış şüpheli bir hesap tespit edilmedi.[/bold green]", border_style="green"))

        report_path_hint = os.path.join(self.output_dir, "son_tarama.html")
        console.print(f"\n[cyan]ℹ️ Toplam taranan ve takip edilen kayıtlı hesap sayısı: {len(all_accounts)}[/cyan]")
        console.print(f"[dim]Ayrıntılı görsel rapor '{report_path_hint}' dosyasına kaydedildi.[/dim]\n")

    def generate_html_report(
        self,
        accounts: List[Dict],
        target_names: List[str],
        base_handles: List[str],
        last_scan_id: Optional[str] = None,
    ) -> str:
        report_file = os.path.join(self.output_dir, "son_tarama.html")
        timestamp = datetime.now().strftime("%d.%m.%Y %H:%M:%S")

        total = len(accounts)
        whitelist_accounts = [a for a in accounts if a.get("status") == "WHITELISTED"]
        innocent_accounts = [a for a in accounts if a.get("status") == "IGNORED_INNOCENT"]
        all_suspicious = [a for a in accounts if a.get("status") in ["NEW", "SUSPICIOUS"]]
        if last_scan_id:
            suspicious_accounts = [a for a in all_suspicious if a.get("last_scan_id") == last_scan_id]
            older_suspicious_accounts = [a for a in all_suspicious if a.get("last_scan_id") != last_scan_id]
        else:
            suspicious_accounts = all_suspicious
            older_suspicious_accounts = []
        reported_accounts = [a for a in accounts if a.get("status") == "REPORTED"]
        taken_down_accounts = [a for a in accounts if a.get("status") == "TAKEN_DOWN"]

        whitelist_count = len(whitelist_accounts)
        innocent_count = len(innocent_accounts)
        suspicious_count = len(suspicious_accounts)
        older_count = len(older_suspicious_accounts)
        reported_count = len(reported_accounts)
        taken_down_count = len(taken_down_accounts)

        # 1. Şüpheli Hesaplar Tablo Satırları (Ana Tablo)
        suspicious_rows_html = ""
        for acc in suspicious_accounts:
            platform = str(acc.get("platform") or "Bilinmiyor")
            color = PLATFORM_COLORS.get(platform, "#4a5568")
            report_url = _safe_href(REPORT_LINKS.get(platform, "#"))
            e_platform = html.escape(platform)
            e_href = _safe_href(acc.get("url") or "")
            e_url_text = html.escape(str(acc.get("url") or "#"))
            e_display = html.escape(str(acc.get("display_name") or "-"))
            e_notes = html.escape(str(acc.get("notes") or (acc.get("bio") or "")[:60]))
            e_date = html.escape(str(acc.get("first_detected_at") or "")[:16].replace("T", " "))

            suspicious_rows_html += f"""
            <tr>
                <td><span class="platform-pill" style="background-color: {color};">{e_platform}</span></td>
                <td><strong>{_format_handle_html(acc.get("username"))}</strong></td>
                <td><a href="{e_href}" target="_blank" rel="noopener noreferrer" class="profile-link">{e_url_text} 🔗</a></td>
                <td>
                    <div class="name-box"><strong>{e_display}</strong></div>
                    <small class="text-danger" style="color: #f87171;">{e_notes}</small>
                </td>
                <td><span class="badge badge-danger">🚨 ŞÜPHELİ / TAKLİT</span></td>
                <td><small>{e_date}</small></td>
                <td>
                    <a href="{report_url}" target="_blank" rel="noopener noreferrer" class="btn btn-report">🚨 Resmi Şikayet Et</a>
                </td>
            </tr>
            """

        # 2. İsim Benzerliği Olan Masum Kişiler Satırları (Ayrı Bölüm)
        innocent_rows_html = ""
        for acc in innocent_accounts:
            platform = str(acc.get("platform") or "Bilinmiyor")
            color = PLATFORM_COLORS.get(platform, "#4a5568")
            e_platform = html.escape(platform)
            e_href = _safe_href(acc.get("url") or "")
            e_url_text = html.escape(str(acc.get("url") or "#"))
            e_display = html.escape(str(acc.get("display_name") or "-"))
            e_reason = html.escape(str(acc.get("notes") or "Farklı Şahıs"))
            e_date = html.escape(str(acc.get("first_detected_at") or "")[:16].replace("T", " "))

            innocent_rows_html += f"""
            <tr>
                <td><span class="platform-pill" style="background-color: {color};">{e_platform}</span></td>
                <td><strong>{_format_handle_html(acc.get("username"))}</strong></td>
                <td><a href="{e_href}" target="_blank" rel="noopener noreferrer" class="profile-link" style="color:#94a3b8;">{e_url_text} 🔗</a></td>
                <td>
                    <div class="name-box">{e_display}</div>
                    <small class="text-muted">{e_reason}</small>
                </td>
                <td><span class="badge" style="background: rgba(148, 163, 184, 0.2); color: #cbd5e1; border: 1px solid #64748b;">👤 FARKLI ŞAHIS / MASUM</span></td>
                <td><small>{e_date}</small></td>
                <td>
                    <a href="{e_href}" target="_blank" rel="noopener noreferrer" class="btn" style="background:#334155; color:#f8fafc;">🌐 Profili Aç</a>
                </td>
            </tr>
            """

        # 3. Güvenli Beyaz Liste Hesapları
        whitelist_rows_html = ""
        for acc in whitelist_accounts:
            platform = str(acc.get("platform") or "Bilinmiyor")
            color = PLATFORM_COLORS.get(platform, "#4a5568")
            e_platform = html.escape(platform)
            e_href = _safe_href(acc.get("url") or "")
            e_url_text = html.escape(str(acc.get("url") or "#"))
            e_display = html.escape(str(acc.get("display_name") or "-"))
            e_date = html.escape(str(acc.get("first_detected_at") or "")[:16].replace("T", " "))

            whitelist_rows_html += f"""
            <tr>
                <td><span class="platform-pill" style="background-color: {color};">{e_platform}</span></td>
                <td><strong>{_format_handle_html(acc.get("username"))}</strong></td>
                <td><a href="{e_href}" target="_blank" rel="noopener noreferrer" class="profile-link" style="color:#34d399;">{e_url_text} 🔗</a></td>
                <td><div class="name-box">{e_display}</div></td>
                <td><span class="badge badge-success">✅ BANA AİT (ORİJİNAL)</span></td>
                <td><small>{e_date}</small></td>
                <td><span style="color:#10b981; font-weight:600; font-size:12px;">Güvenli</span></td>
            </tr>
            """

        older_rows_html = ""
        for acc in older_suspicious_accounts:
            platform = str(acc.get("platform") or "Bilinmiyor")
            color = PLATFORM_COLORS.get(platform, "#4a5568")
            report_url = _safe_href(REPORT_LINKS.get(platform, "#"))
            e_platform = html.escape(platform)
            e_href = _safe_href(acc.get("url") or "")
            e_url_text = html.escape(str(acc.get("url") or "#"))
            e_display = html.escape(str(acc.get("display_name") or "-"))
            e_notes = html.escape(str(acc.get("notes") or (acc.get("bio") or "")[:60]))
            e_date = html.escape(str(acc.get("first_detected_at") or "")[:16].replace("T", " "))

            older_rows_html += f"""
            <tr>
                <td><span class="platform-pill" style="background-color: {color};">{e_platform}</span></td>
                <td><strong>{_format_handle_html(acc.get("username"))}</strong></td>
                <td><a href="{e_href}" target="_blank" rel="noopener noreferrer" class="profile-link">{e_url_text} 🔗</a></td>
                <td>
                    <div class="name-box"><strong>{e_display}</strong></div>
                    <small class="text-muted">{e_notes}</small>
                </td>
                <td><span class="badge badge-warning">🕰️ ÖNCEKİ TARAMA</span></td>
                <td><small>{e_date}</small></td>
                <td>
                    <a href="{report_url}" target="_blank" rel="noopener noreferrer" class="btn btn-report">🚨 Resmi Şikayet Et</a>
                </td>
            </tr>
            """

        reported_rows_html = ""
        for acc in reported_accounts:
            platform = str(acc.get("platform") or "Bilinmiyor")
            color = PLATFORM_COLORS.get(platform, "#4a5568")
            e_platform = html.escape(platform)
            e_href = _safe_href(acc.get("url") or "")
            e_url_text = html.escape(str(acc.get("url") or "#"))
            e_display = html.escape(str(acc.get("display_name") or "-"))
            e_notes = html.escape(str(acc.get("notes") or "Şikayet edildi"))
            e_date = html.escape(str(acc.get("first_detected_at") or "")[:16].replace("T", " "))

            reported_rows_html += f"""
            <tr>
                <td><span class="platform-pill" style="background-color: {color};">{e_platform}</span></td>
                <td><strong>{_format_handle_html(acc.get("username"))}</strong></td>
                <td><a href="{e_href}" target="_blank" rel="noopener noreferrer" class="profile-link">{e_url_text} 🔗</a></td>
                <td>
                    <div class="name-box">{e_display}</div>
                    <small class="text-muted">{e_notes}</small>
                </td>
                <td><span class="badge badge-warning">📣 ŞİKAYET EDİLDİ</span></td>
                <td><small>{e_date}</small></td>
                <td><a href="{e_href}" target="_blank" rel="noopener noreferrer" class="btn" style="background:#334155; color:#f8fafc;">🌐 Kontrol Et</a></td>
            </tr>
            """

        taken_down_rows_html = ""
        for acc in taken_down_accounts:
            platform = str(acc.get("platform") or "Bilinmiyor")
            color = PLATFORM_COLORS.get(platform, "#4a5568")
            e_platform = html.escape(platform)
            e_href = _safe_href(acc.get("url") or "")
            e_url_text = html.escape(str(acc.get("url") or "#"))
            e_display = html.escape(str(acc.get("display_name") or "-"))
            e_notes = html.escape(str(acc.get("notes") or "Kapatıldı"))
            e_date = html.escape(str(acc.get("first_detected_at") or "")[:16].replace("T", " "))

            taken_down_rows_html += f"""
            <tr>
                <td><span class="platform-pill" style="background-color: {color};">{e_platform}</span></td>
                <td><strong>{_format_handle_html(acc.get("username"))}</strong></td>
                <td><a href="{e_href}" target="_blank" rel="noopener noreferrer" class="profile-link" style="color:#94a3b8;">{e_url_text} 🔗</a></td>
                <td>
                    <div class="name-box">{e_display}</div>
                    <small class="text-muted">{e_notes}</small>
                </td>
                <td><span class="badge" style="background: rgba(16, 185, 129, 0.15); color: #6ee7b7; border: 1px solid #059669;">🗑️ KAPATILDI</span></td>
                <td><small>{e_date}</small></td>
                <td><span style="color:#94a3b8; font-size:12px;">Kaldırıldı</span></td>
            </tr>
            """

        e_target_names = html.escape(", ".join(str(x) for x in target_names))
        e_base_handles = html.escape(", ".join(str(x) for x in base_handles))

        html_content = f"""<!DOCTYPE html>
<html lang="tr">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Sahte Hesap Radar - Güvenlik ve Takip Raporu</title>
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
    <style>
        :root {{
            --bg: #0f172a;
            --card-bg: #1e293b;
            --border: #334155;
            --text: #f8fafc;
            --text-muted: #94a3b8;
            --danger: #ef4444;
            --warning: #f59e0b;
            --success: #10b981;
            --primary: #3b82f6;
        }}
        body {{
            font-family: 'Inter', sans-serif;
            background-color: var(--bg);
            color: var(--text);
            margin: 0;
            padding: 24px;
        }}
        .container {{
            max-width: 1300px;
            margin: 0 auto;
        }}
        .header {{
            display: flex;
            justify-content: space-between;
            align-items: center;
            border-bottom: 1px solid var(--border);
            padding-bottom: 20px;
            margin-bottom: 24px;
        }}
        .header h1 {{
            margin: 0;
            font-size: 26px;
            display: flex;
            align-items: center;
            gap: 12px;
        }}
        .stats-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
            gap: 16px;
            margin-bottom: 28px;
        }}
        .stat-card {{
            background: var(--card-bg);
            border: 1px solid var(--border);
            border-radius: 12px;
            padding: 20px;
        }}
        .stat-card .label {{
            font-size: 13px;
            color: var(--text-muted);
            text-transform: uppercase;
            letter-spacing: 0.5px;
        }}
        .stat-card .value {{
            font-size: 28px;
            font-weight: 700;
            margin-top: 6px;
        }}
        .stat-danger {{ color: var(--danger); }}
        .stat-warning {{ color: var(--warning); }}
        .stat-success {{ color: var(--success); }}
        .stat-primary {{ color: var(--primary); }}
        
        .targets-panel {{
            background: #1e293b;
            border: 1px dashed var(--border);
            border-radius: 10px;
            padding: 14px 20px;
            margin-bottom: 24px;
            font-size: 14px;
            display: flex;
            gap: 30px;
        }}
        table {{
            width: 100%;
            border-collapse: collapse;
            background: var(--card-bg);
            border-radius: 12px;
            overflow: hidden;
            border: 1px solid var(--border);
            margin-bottom: 24px;
        }}
        th, td {{
            padding: 14px 16px;
            text-align: left;
            border-bottom: 1px solid var(--border);
        }}
        th {{
            background: #273548;
            font-size: 12px;
            text-transform: uppercase;
            letter-spacing: 0.5px;
            color: var(--text-muted);
        }}
        tr:hover {{
            background-color: #243044;
        }}
        .platform-pill {{
            display: inline-block;
            padding: 4px 10px;
            border-radius: 20px;
            color: #fff;
            font-size: 12px;
            font-weight: 600;
        }}
        .badge {{
            display: inline-block;
            padding: 4px 8px;
            border-radius: 6px;
            font-size: 11px;
            font-weight: 700;
        }}
        .badge-danger {{ background: rgba(239, 68, 68, 0.2); color: #f87171; border: 1px solid #ef4444; }}
        .badge-success {{ background: rgba(16, 185, 129, 0.2); color: #34d399; border: 1px solid #10b981; }}
        .badge-warning {{ background: rgba(245, 158, 11, 0.2); color: #fbbf24; border: 1px solid #f59e0b; }}
        .profile-link {{
            color: #60a5fa;
            text-decoration: none;
            word-break: break-all;
        }}
        .profile-link:hover {{
            text-decoration: underline;
        }}
        .btn {{
            display: inline-block;
            padding: 6px 12px;
            border-radius: 6px;
            text-decoration: none;
            font-size: 12px;
            font-weight: 600;
            transition: 0.2s;
        }}
        .btn-report {{
            background: #ef4444;
            color: white;
        }}
        .btn-report:hover {{
            background: #dc2626;
        }}
        .text-muted {{ color: var(--text-muted); }}
        .info-box {{
            background: #172554;
            border: 1px solid #1d4ed8;
            border-radius: 10px;
            padding: 16px 20px;
            margin-top: 24px;
            font-size: 13.5px;
            line-height: 1.6;
        }}
        details {{
            margin-bottom: 24px;
            background: var(--card-bg);
            border: 1px solid var(--border);
            border-radius: 12px;
            padding: 14px 18px;
        }}
        details summary {{
            cursor: pointer;
            font-size: 15px;
            font-weight: 600;
            user-select: none;
            outline: none;
        }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <div>
                <h1>🛡️ Sahte Hesap Takip & Güvenlik Raporu</h1>
                <small class="text-muted">Son Tarama Zamanı: {timestamp}</small>
            </div>
            <div>
                <button onclick="window.location.reload()" style="background:#3b82f6; color:white; border:none; padding:8px 16px; border-radius:6px; cursor:pointer; font-weight:600;">🔄 Raporu Yenile</button>
            </div>
        </div>

        <div class="targets-panel">
            <div><strong>🎯 Hedef İsimler:</strong> {e_target_names}</div>
            <div><strong>🏷️ Temel Rumuzlar:</strong> {e_base_handles}</div>
        </div>

        <div class="stats-grid">
            <div class="stat-card">
                <div class="label">🚨 Gerçek Şüpheliler</div>
                <div class="value stat-danger">{suspicious_count}</div>
            </div>
            <div class="stat-card">
                <div class="label">👤 Masum / İsim Benzeri</div>
                <div class="value" style="color: #94a3b8;">{innocent_count}</div>
            </div>
            <div class="stat-card">
                <div class="label">✅ Bana Ait (Güvenli)</div>
                <div class="value stat-success">{whitelist_count}</div>
            </div>
            <div class="stat-card">
                <div class="label">Toplam Taranan Profil</div>
                <div class="value stat-primary">{total}</div>
            </div>
        </div>

        <!-- 1. BÖLÜM: GERÇEK ŞÜPHELİ HESAPLAR (ANA TABLO) -->
        <h2 style="font-size: 18px; color: #f87171; margin-bottom: 12px; display:flex; align-items:center; gap:8px;">
            🚨 Doğrulanmış Şüpheli & Taklit Hesaplar ({suspicious_count})
        </h2>
        <p style="color: #94a3b8; font-size: 13.5px; margin-top: 0; margin-bottom: 14px;">
            Bu tablodaki hesaplar profil adı ({e_target_names}) veya kullanıcı adı taklidi açısından doğrudan şüpheli olarak tespit edilmiştir. Yanlarındaki kırmızı butonla resmi şikayette bulunabilirsiniz.
        </p>

        <table>
            <thead>
                <tr>
                    <th>Platform</th>
                    <th>Kullanıcı Adı</th>
                    <th>Profil Bağlantısı</th>
                    <th>Profil Adı / Detay</th>
                    <th>Durum</th>
                    <th>Tespit Tarihi</th>
                    <th>İşlem</th>
                </tr>
            </thead>
            <tbody>
                {suspicious_rows_html if suspicious_rows_html else '<tr><td colspan="7" style="text-align:center; padding:30px; color:#10b981; font-weight:600;">✅ Harika! Adınıza açılmış herhangi bir şüpheli taklit hesap bulunamadı.</td></tr>'}
            </tbody>
        </table>

        <!-- 1.5 BÖLÜM: ÖNCEKİ TARAMALARDAN KALANLAR (GİZLENEBİLİR BÖLÜM) -->
        {f'''
        <details>
            <summary style="color: #fbbf24;">
                🕰️ Önceki Taramalardan Kalan Şüpheli Kayıtlar ({older_count}) - Görmek İçin Tıklayın
            </summary>
            <p style="color: #94a3b8; font-size: 13px; margin: 10px 0;">
                <em>Not: Bu kayıtlar son taramada görülmedi; daha önceki taramalardan veritabanında kalmış olabilir. Kapattırdıklarınızı arayüzde "Kapatıldı" olarak işaretleyebilirsiniz.</em>
            </p>
            <table style="margin-top: 10px;">
                <thead>
                    <tr>
                        <th>Platform</th>
                        <th>Kullanıcı Adı</th>
                        <th>Profil Bağlantısı</th>
                        <th>Profil Adı / Detay</th>
                        <th>Durum</th>
                        <th>Tespit Tarihi</th>
                        <th>İşlem</th>
                    </tr>
                </thead>
                <tbody>
                    {older_rows_html}
                </tbody>
            </table>
        </details>
        ''' if older_rows_html else ''}

        <!-- 2. BÖLÜM: İSİM BENZERLİĞİ OLAN MASUM KİŞİLER (GİZLENEBİLİR BÖLÜM) -->
        {f'''
        <details>
            <summary style="color: #94a3b8;">
                👤 İsim Benzerliği Olan Masum Kişiler & İşletmeler ({innocent_count}) - Görmek İçin Tıklayın
            </summary>
            <p style="color: #64748b; font-size: 13px; margin: 10px 0;">
                <em>Not: Bu hesaplar akıllı filtre tarafından incelenmiş; profil adında açıkça farklı bir şahsın (Örn: Esra Dizdar, Emel Dizdar, Denis Dizdarevic vb.) veya işletmenin (beach. com vb.) adı yazdığı için <strong>şüpheli listesinden çıkarılmış ve güvenli sayılmıştır</strong>.</em>
            </p>
            <table style="margin-top: 10px;">
                <thead>
                    <tr>
                        <th>Platform</th>
                        <th>Kullanıcı Adı</th>
                        <th>Profil Bağlantısı</th>
                        <th>Profil Adı / Gerekçe</th>
                        <th>Durum</th>
                        <th>Tespit Tarihi</th>
                        <th>İşlem</th>
                    </tr>
                </thead>
                <tbody>
                    {innocent_rows_html}
                </tbody>
            </table>
        </details>
        ''' if innocent_rows_html else ''}

        <!-- 3. BÖLÜM: BEYAZ LİSTE (KULLANICININ ORİJİNAL HESAPLARI) -->
        {f'''
        <details>
            <summary style="color: #10b981;">
                ✅ Size Ait Orijinal / Güvenli Hesaplar ({whitelist_count}) - Görmek İçin Tıklayın
            </summary>
            <table style="margin-top: 10px;">
                <thead>
                    <tr>
                        <th>Platform</th>
                        <th>Kullanıcı Adı</th>
                        <th>Profil Bağlantısı</th>
                        <th>Profil Adı</th>
                        <th>Durum</th>
                        <th>Tespit Tarihi</th>
                        <th>İşlem</th>
                    </tr>
                </thead>
                <tbody>
                    {whitelist_rows_html}
                </tbody>
            </table>
        </details>
        ''' if whitelist_rows_html else ''}

        <!-- 4. BÖLÜM: ŞİKAYET EDİLEN HESAPLAR -->
        {f'''
        <details>
            <summary style="color: #fbbf24;">
                📣 Şikayet Edilen Hesaplar ({reported_count}) - Görmek İçin Tıklayın
            </summary>
            <table style="margin-top: 10px;">
                <thead>
                    <tr>
                        <th>Platform</th>
                        <th>Kullanıcı Adı</th>
                        <th>Profil Bağlantısı</th>
                        <th>Profil Adı / Not</th>
                        <th>Durum</th>
                        <th>Tespit Tarihi</th>
                        <th>İşlem</th>
                    </tr>
                </thead>
                <tbody>
                    {reported_rows_html}
                </tbody>
            </table>
        </details>
        ''' if reported_rows_html else ''}

        <!-- 5. BÖLÜM: KAPATILAN HESAPLAR -->
        {f'''
        <details>
            <summary style="color: #6ee7b7;">
                🗑️ Kapatılan / Kaldırılan Hesaplar ({taken_down_count}) - Görmek İçin Tıklayın
            </summary>
            <table style="margin-top: 10px;">
                <thead>
                    <tr>
                        <th>Platform</th>
                        <th>Kullanıcı Adı</th>
                        <th>Profil Bağlantısı</th>
                        <th>Profil Adı / Not</th>
                        <th>Durum</th>
                        <th>Tespit Tarihi</th>
                        <th>İşlem</th>
                    </tr>
                </thead>
                <tbody>
                    {taken_down_rows_html}
                </tbody>
            </table>
        </details>
        ''' if taken_down_rows_html else ''}

        <div class="info-box" style="background: #1e1b4b; border-color: #4338ca; margin-top: 24px;">
            <strong style="color: #a5b4fc; font-size: 15px;">📸 Farklı İsimle Açılıp Adınız veya Fotoğrafınız Kullanılırsa Ne Yapılır?</strong>
            <p style="margin: 8px 0; color: #cbd5e1;">
                Dolandırıcılar bazen kullanıcı adını tamamen farklı yapıp sadece profil fotoğrafınızı kullanırlar. Bu hesapları tespit etmek için:
            </p>
            <div style="display: flex; gap: 12px; flex-wrap: wrap; margin-top: 10px;">
                <a href="https://facecheck.id/" target="_blank" rel="noopener noreferrer" class="btn" style="background:#6366f1; color:white;">🔍 FaceCheck.ID (Yapay Zeka Yüz Dedektifi)</a>
                <a href="https://pimeyes.com/" target="_blank" rel="noopener noreferrer" class="btn" style="background:#8b5cf6; color:white;">👁️ PimEyes (Otomatik Yüz Alarmı & Takip)</a>
                <a href="https://yandex.com/images/" target="_blank" rel="noopener noreferrer" class="btn" style="background:#ec4899; color:white;">🖼️ Yandex Görsel (Yüz Eşleştirme)</a>
                <a href="https://lens.google.com/" target="_blank" rel="noopener noreferrer" class="btn" style="background:#0284c7; color:white;">🔎 Google Lens</a>
            </div>
        </div>

        <div class="info-box">
            <strong>💡 Sahte Hesap Kapattırma Tüyoları:</strong>
            <ul>
                <li><strong>Instagram / Facebook:</strong> Doğrudan şikayet butonunu kullanıp "Beni taklit ediyor" seçeneğinde kimliğinizin ön yüzünü (TC No kapalı şekilde sadece isim ve fotoğraf görünür halde) yüklediğinizde hesaplar genellikle 2 ila 24 saat içinde otomatik kapatılır.</li>
                <li><strong>X (Twitter):</strong> Twitter taklit formunda kendi onaylı e-postanız ve resmi kimlik beyanı ile talep açtığınızda taklitçi hesap askıya alınır.</li>
                <li><strong>TikTok:</strong> TikTok Legal / Feedback formundan "Impersonation / Taklit" seçeneğiyle profil URL'sini ve gerçek hesabınızı belirterek kaldırılmasını sağlayabilirsiniz.</li>
            </ul>
        </div>
    </div>
</body>
</html>"""

        os.makedirs(self.output_dir, exist_ok=True)
        fd, temp_path = tempfile.mkstemp(prefix=".report_", suffix=".tmp", dir=self.output_dir)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(html_content)
            for attempt in range(10):
                try:
                    os.replace(temp_path, report_file)
                    break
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

        return os.path.abspath(report_file)
