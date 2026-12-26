import asyncio
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

from core.database import AccountDatabase, _canonicalize_url
from core.desktop_notifier import _ps_single_quote, _send_linux_notification, send_desktop_notification
from core.generator import UsernamePermutationGenerator
from core.image_radar import ImageRadar
from core.name_matcher import NameMatcher
from core.osint_searcher import OsintSearcher
from core.platform_checker import PlatformChecker
from core.report_builder import ReportBuilder
import run_scanner


class TestDatabaseFixes(unittest.TestCase):
    def test_whitelist_does_not_match_substring(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = AccountDatabase(os.path.join(tmp, "db.json"))
            db.set_legitimate_accounts(["https://www.instagram.com/ayilmaz/"])
            self.assertTrue(db.is_legitimate("Instagram", "ayilmaz", "https://instagram.com/ayilmaz"))
            self.assertFalse(db.is_legitimate("Instagram", "ayilmaz_sahte", "https://www.instagram.com/ayilmaz_sahte/"))
            self.assertFalse(db.is_legitimate("Instagram", "ayilmaz2", "https://www.instagram.com/ayilmaz2"))

    def test_set_legitimate_accounts_reevaluates_existing(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = AccountDatabase(os.path.join(tmp, "db.json"))
            db.add_or_update_account("Instagram", "aysekaya", "https://www.instagram.com/aysekaya/")
            self.assertEqual(db.data["detected_accounts"]["instagram:aysekaya"]["status"], "NEW")

            db.set_legitimate_accounts(["aysekaya"])
            self.assertEqual(db.data["detected_accounts"]["instagram:aysekaya"]["status"], "WHITELISTED")

            db.set_legitimate_accounts([])
            self.assertEqual(db.data["detected_accounts"]["instagram:aysekaya"]["status"], "NEW")

    def test_taken_down_account_reactivation_triggers_alert(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = AccountDatabase(os.path.join(tmp, "db.json"))
            db.add_or_update_account("Instagram", "sahte_hesap", "https://www.instagram.com/sahte_hesap/")
            db.update_account_status("instagram:sahte_hesap", "TAKEN_DOWN", "Kapandı")
            is_new, acc = db.add_or_update_account("Instagram", "sahte_hesap", "https://www.instagram.com/sahte_hesap/")
            self.assertTrue(is_new)
            self.assertEqual(acc["status"], "NEW")
            self.assertIn("yeniden aktif", acc["notes"])

    def test_export_evidence_creates_txt_and_csv(self):
        with tempfile.TemporaryDirectory() as tmp:
            txt_p, csv_p = AccountDatabase.export_evidence(
                tmp,
                [
                    {
                        "platform": "Instagram",
                        "username": "sahte1",
                        "status": "SUSPICIOUS",
                        "url": "https://www.instagram.com/sahte1/",
                        "display_name": "Sahte Hesap",
                        "bio": "Açıklama\nSatır 2",
                        "first_detected_at": "2026-12-25T03:00:00",
                        "last_seen_at": "2026-12-25T03:10:00",
                        "notes": "Test notu",
                    }
                ],
            )
            self.assertTrue(os.path.exists(txt_p))
            self.assertTrue(os.path.exists(csv_p))
            self.assertIn("sahte1", Path(txt_p).read_text(encoding="utf-8"))
            self.assertIn("sahte1", Path(csv_p).read_text(encoding="utf-8-sig"))

    def test_user_marked_decisions_are_never_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = AccountDatabase(os.path.join(tmp, "db.json"))
            for status in ("IGNORED_INNOCENT", "WHITELISTED", "REPORTED", "TAKEN_DOWN"):
                uname = f"user_{status.lower()}"
                db.add_or_update_account("Instagram", uname, f"https://www.instagram.com/{uname}/")
                db.update_account_status(f"instagram:{uname}", status, "Elle işaretlendi", user_marked=True)

                is_new, acc = db.add_or_update_account(
                    "Instagram",
                    uname,
                    f"https://www.instagram.com/{uname}/",
                    scan_id="scan-2",
                )
                self.assertFalse(is_new, f"{status} must not re-alert")
                self.assertEqual(acc["status"], status, f"{status} must stay locked")
                self.assertEqual(acc["notes"], "Elle işaretlendi")
                self.assertEqual(acc["last_scan_id"], "scan-2")

    def test_set_legitimate_preserves_user_marked_whitelist(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = AccountDatabase(os.path.join(tmp, "db.json"))
            db.add_or_update_account("Instagram", "benim_hesap", "https://www.instagram.com/benim_hesap/")
            db.update_account_status("instagram:benim_hesap", "WHITELISTED", user_marked=True)
            db.set_legitimate_accounts([])
            self.assertEqual(db.data["detected_accounts"]["instagram:benim_hesap"]["status"], "WHITELISTED")

    def test_start_scan_tracks_last_scan_id(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = AccountDatabase(os.path.join(tmp, "db.json"))
            sid = db.start_scan("2026-12-25T04:00:00")
            self.assertEqual(db.get_last_scan_id(), sid)
            db.add_or_update_account("Instagram", "yeni_hesap", "https://www.instagram.com/yeni_hesap/", scan_id=sid)
            self.assertEqual(db.data["detected_accounts"]["instagram:yeni_hesap"]["last_scan_id"], sid)


class TestPlatformCheckerFixes(unittest.TestCase):
    def test_enabled_platforms_filter(self):
        checker = PlatformChecker(enabled_platforms={"instagram": True, "tiktok": False, "youtube": False})
        self.assertTrue(checker._is_enabled("instagram"))
        self.assertFalse(checker._is_enabled("tiktok"))
        self.assertFalse(checker._is_enabled("youtube"))

    def test_youtube_404_with_og_title_rejected(self):
        mock_resp = MagicMock()
        mock_resp.status_code = 404
        mock_resp.text = '<html><head><meta property="og:title" content="Not Found"></head></html>'
        mock_client = AsyncMock()
        mock_client.get.return_value = mock_resp
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = False

        checker = PlatformChecker()
        with patch("core.platform_checker.httpx.AsyncClient", return_value=mock_client):
            res = asyncio.run(checker.check_youtube("missingchannel"))
        self.assertFalse(res["exists"])

    def test_instagram_generic_login_og_title_rejected(self):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.text = '<html><head><meta property="og:title" content="Instagram"></head></html>'
        mock_client = AsyncMock()
        mock_client.get.return_value = mock_resp
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = False

        checker = PlatformChecker()
        with patch("core.platform_checker.httpx.AsyncClient", return_value=mock_client):
            res = asyncio.run(checker.check_instagram("someuser"))
        self.assertFalse(res["exists"])

    def test_check_by_platform_confirmed_missing_vs_rate_limit(self):
        mock_404 = MagicMock()
        mock_404.status_code = 404
        mock_404.text = ""
        mock_client_404 = AsyncMock()
        mock_client_404.get.return_value = mock_404
        mock_client_404.__aenter__.return_value = mock_client_404
        mock_client_404.__aexit__.return_value = False

        mock_429 = MagicMock()
        mock_429.status_code = 429
        mock_429.text = ""
        mock_client_429 = AsyncMock()
        mock_client_429.get.return_value = mock_429
        mock_client_429.__aenter__.return_value = mock_client_429
        mock_client_429.__aexit__.return_value = False

        checker = PlatformChecker()
        with patch("core.platform_checker.httpx.AsyncClient", return_value=mock_client_404):
            r404 = asyncio.run(checker.check_by_platform("Instagram", "closedacc"))
        self.assertFalse(r404["exists"])
        self.assertTrue(r404["confirmed_missing"])

        with patch("core.platform_checker.httpx.AsyncClient", return_value=mock_client_429):
            r429 = asyncio.run(checker.check_by_platform("Instagram", "rateacc"))
        self.assertFalse(r429["exists"])
        self.assertFalse(r429["confirmed_missing"])

    def test_shared_async_client_context_manager(self):
        async def _run():
            async with PlatformChecker(concurrency=4, timeout=3.0) as checker:
                self.assertIsNotNone(checker._client)
            self.assertIsNone(checker._client)

        asyncio.run(_run())

    def test_facebook_canonicalizes_dot_variants(self):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.url = "https://www.facebook.com/ahmet.yilmaz/"
        mock_resp.text = (
            '<html><head><title>Ahmet Yılmaz</title>'
            '<meta property="og:url" content="https://www.facebook.com/ahmet.yilmaz/"></head>'
            '<body></body></html>'
        )
        mock_client = AsyncMock()
        mock_client.get.return_value = mock_resp
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = False

        checker = PlatformChecker()
        with patch("core.platform_checker.httpx.AsyncClient", return_value=mock_client):
            res = asyncio.run(checker.check_facebook("a.h.metyilmaz"))
        self.assertTrue(res["exists"])
        self.assertEqual(res["username"], "ahmet.yilmaz")
        self.assertEqual(res["url"], "https://www.facebook.com/ahmet.yilmaz/")


class TestGeneratorAndMatcherFixes(unittest.TestCase):
    def test_generator_ascii_and_clean_edges(self):
        gen = UsernamePermutationGenerator(
            base_handles=["çağla_"],
            full_names=["Çağla Şeker"],
            context_keywords=["İstanbul"],
        )
        res = gen.generate(depth="standard")
        self.assertTrue(len(res) > 0)
        for cand in res:
            self.assertTrue(cand.isascii(), f"Non-ASCII candidate: {cand}")
            self.assertFalse(cand.startswith("."), f"Leading dot: {cand}")
            self.assertFalse(cand.endswith("."), f"Trailing dot: {cand}")
            self.assertFalse(cand.startswith("-"), f"Leading dash: {cand}")

    def test_generator_preserves_underscores_and_54_variants(self):
        gen = UsernamePermutationGenerator(
            base_handles=["aysekaya"],
            full_names=["Ayşe Kaya"],
            context_keywords=["ankara"],
        )
        res = gen.generate(depth="standard")
        for expected in (
            "_aysekaya",
            "aysekaya_",
            "_aysekaya_",
            "aysekayaa",
            "aysekay",
            "ayse.kaya.54",
        ):
            self.assertIn(expected, res)

    def test_name_matcher_dynamic_base_handles(self):
        matcher = NameMatcher(
            full_names=["Ayşe Kaya"],
            base_handles=["aysekaya"],
            context_keywords=["ankara"],
        )
        status, _ = matcher.evaluate("aysekaya_fan", "Ayşe Demir")
        self.assertEqual(status, "SUSPICIOUS")

    def test_name_matcher_detects_bio_full_name_and_defamation(self):
        matcher = NameMatcher(
            full_names=["Ayşe Kaya"],
            base_handles=["aysekaya"],
            context_keywords=["ankara"],
        )
        s1, r1 = matcher.evaluate("rastgele_kullanici99", "Gece Kusu", bio="Ayşe Kaya resmi sayfası")
        self.assertEqual(s1, "SUSPICIOUS")
        self.assertIn("biyografi", r1.lower())

        s2, r2 = matcher.evaluate("ifsa_99", "Hesap", bio="Kaya ifşa ve yalanları")
        self.assertEqual(s2, "SUSPICIOUS")
        self.assertIn("Biyografi", r2)


class TestOsintFixes(unittest.TestCase):
    def test_extract_username_facebook_profile_php(self):
        osint = OsintSearcher()
        u = osint._extract_username("Facebook", "https://www.facebook.com/profile.php?id=100012345678")
        self.assertEqual(u, "profile.php?id=100012345678")

    def test_parse_google_alerts_xml_unwraps_redirect(self):
        osint = OsintSearcher()
        atom = """<?xml version="1.0" encoding="UTF-8"?>
        <feed xmlns="http://www.w3.org/2005/Atom">
          <entry>
            <title>&lt;b&gt;Ayşe Kaya&lt;/b&gt; - Instagram</title>
            <link href="https://www.google.com/url?rct=j&amp;url=https://www.instagram.com/aysekaya_fake/&amp;ct=ga"/>
            <content>Taklit profil</content>
          </entry>
        </feed>""".encode("utf-8")
        parsed = osint.parse_google_alerts_xml(atom)
        self.assertEqual(len(parsed), 1)
        self.assertEqual(parsed[0]["platform"], "Instagram")
        self.assertEqual(parsed[0]["username"], "aysekaya_fake")
        self.assertEqual(parsed[0]["url"], "https://www.instagram.com/aysekaya_fake/")


class TestReportBuilderFixes(unittest.TestCase):
    def test_html_report_escapes_xss(self):
        with tempfile.TemporaryDirectory() as tmp:
            rb = ReportBuilder(tmp)
            report_path = rb.generate_html_report(
                accounts=[
                    {
                        "platform": "Instagram",
                        "username": "bad<script>alert(1)</script>",
                        "url": 'https://instagram.com/bad" onclick="alert(1)',
                        "display_name": "<img src=x onerror=alert(1)>",
                        "bio": "<b>bio</b>",
                        "notes": "<script>x()</script>",
                        "status": "SUSPICIOUS",
                        "first_detected_at": "2026-12-25T03:00:00",
                    }
                ],
                target_names=["<Target>"],
                base_handles=["<handle>"],
            )
            html_text = Path(report_path).read_text(encoding="utf-8")
            self.assertNotIn("<script>alert(1)</script>", html_text)
            self.assertNotIn("<img src=x onerror=alert(1)>", html_text)
            self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", html_text)
            self.assertIn("&lt;Target&gt;", html_text)

    def test_html_report_separates_latest_scan_from_older_entries(self):
        with tempfile.TemporaryDirectory() as tmp:
            rb = ReportBuilder(tmp)
            report_path = rb.generate_html_report(
                accounts=[
                    {
                        "platform": "Instagram",
                        "username": "yeni_sahte",
                        "url": "https://www.instagram.com/yeni_sahte/",
                        "display_name": "Yeni",
                        "status": "SUSPICIOUS",
                        "last_scan_id": "scan-new",
                        "first_detected_at": "2026-12-25T04:00:00",
                    },
                    {
                        "platform": "Instagram",
                        "username": "eski_kayit",
                        "url": "https://www.instagram.com/eski_kayit/",
                        "display_name": "Eski",
                        "status": "SUSPICIOUS",
                        "last_scan_id": "scan-old",
                        "first_detected_at": "2026-10-16T00:00:00",
                    },
                ],
                target_names=["Ahmet Yılmaz"],
                base_handles=["ahmetyilmaz"],
                last_scan_id="scan-new",
            )
            html_text = Path(report_path).read_text(encoding="utf-8")
            main_section = html_text.split("<!-- 1.5 BÖLÜM:")[0]
            older_section = html_text.split("<!-- 1.5 BÖLÜM:")[1]
            self.assertIn("yeni_sahte", main_section)
            self.assertNotIn("eski_kayit", main_section)
            self.assertIn("eski_kayit", older_section)


class TestLinuxNotifier(unittest.TestCase):
    def test_linux_notify_uses_notify_send(self):
        with patch("core.desktop_notifier.shutil.which", side_effect=lambda x: "/usr/bin/notify-send" if x == "notify-send" else None):
            with patch("core.desktop_notifier.subprocess.Popen") as mock_popen:
                ok = _send_linux_notification("Başlık", "Mesaj", sound=True)
        self.assertTrue(ok)
        mock_popen.assert_called_once()
        cmd = mock_popen.call_args[0][0]
        self.assertEqual(cmd[0], "/usr/bin/notify-send")
        self.assertIn("--", cmd)

    def test_linux_notify_option_injection_guarded(self):
        with patch("core.desktop_notifier.shutil.which", side_effect=lambda x: "/usr/bin/notify-send" if x == "notify-send" else None):
            with patch("core.desktop_notifier.subprocess.Popen") as mock_popen:
                ok = _send_linux_notification("--bad-flag", "Mesaj", sound=False)
        self.assertTrue(ok)
        cmd = mock_popen.call_args[0][0]
        sep_idx = cmd.index("--")
        self.assertEqual(cmd[sep_idx + 1], "--bad-flag")

    def test_ps_single_quote_escapes_curly_quotes_and_null_bytes(self):
        quoted = _ps_single_quote("Ahmet\u2019in \u2018hesabı\u2019 'test'\x00")
        self.assertEqual(quoted, "'Ahmet''in ''hesabı'' ''test'''")
        self.assertNotIn("\x00", quoted)
        self.assertNotIn("\u2019", quoted)
        self.assertNotIn("\u2018", quoted)

    def test_windows_notification_non_empty_message_fallback(self):
        with patch("core.desktop_notifier.sys.platform", "win32"):
            with patch("core.desktop_notifier.subprocess.Popen") as mock_popen:
                ok = send_desktop_notification("", "", sound=False)
        self.assertTrue(ok)
        mock_popen.assert_called_once()


class TestAuditRegressionSuite(unittest.TestCase):
    def test_facebook_profile_php_id_canonicalization_strict(self):
        self.assertEqual(
            _canonicalize_url("https://www.facebook.com/profile.php?id=1000111111&sk=about"),
            "facebook.com/profile.php?id=1000111111",
        )
        self.assertEqual(
            _canonicalize_url("https://m.facebook.com/profile.php?Id=1000111111"),
            "facebook.com/profile.php?id=1000111111",
        )
        self.assertEqual(
            _canonicalize_url("https://mbasic.facebook.com/people/Ahmet-Yilmaz/1000111111/"),
            "facebook.com/profile.php?id=1000111111",
        )
        self.assertEqual(_canonicalize_url("https://www.facebook.com/profile.php"), "")

        with tempfile.TemporaryDirectory() as tmp:
            db = AccountDatabase(os.path.join(tmp, "db.json"))
            db.set_legitimate_accounts(["https://www.facebook.com/profile.php?id=1000111111"])
            self.assertTrue(
                db.is_legitimate("Facebook", "profile.php?id=1000111111", "https://m.facebook.com/profile.php?ID=1000111111&mibextid=1")
            )
            self.assertFalse(
                db.is_legitimate("Facebook", "profile.php?id=9999999999", "https://www.facebook.com/profile.php?id=9999999999")
            )
            self.assertFalse(
                db.is_legitimate("Facebook", "profile.php", "https://www.facebook.com/profile.php")
            )

    def test_canonicalize_url_variants_and_cross_platform_isolation(self):
        self.assertEqual(_canonicalize_url("HTTP://WWW.INSTAGRAM.COM/AhmetYilmaz06/?igsh=abc#top"), "instagram.com/ahmetyilmaz06")
        self.assertEqual(_canonicalize_url("https://m.instagram.com/AYİLMAZ/"), "instagram.com/ayilmaz")
        self.assertEqual(_canonicalize_url("https://mobile.twitter.com/ayilmaz/"), "x.com/ayilmaz")
        self.assertEqual(_canonicalize_url("https://fb.com/ayilmaz/"), "facebook.com/ayilmaz")
        self.assertEqual(_canonicalize_url("www.instagram.com/ayilmaz"), "instagram.com/ayilmaz")

        with tempfile.TemporaryDirectory() as tmp:
            db = AccountDatabase(os.path.join(tmp, "db.json"))
            db.set_legitimate_accounts(["https://www.instagram.com/ayilmaz"])
            self.assertTrue(db.is_legitimate("Instagram", "ayilmaz", "http://m.instagram.com/AYILMAZ/?hl=tr"))
            self.assertFalse(db.is_legitimate("Facebook", "ayilmaz", "https://www.facebook.com/ayilmaz/"))
            self.assertFalse(db.is_legitimate("TikTok", "ayilmaz", "https://www.tiktok.com/@ayilmaz"))

    def test_database_save_bare_filename_and_user_marked_protection(self):
        with tempfile.TemporaryDirectory() as tmp:
            old_cwd = os.getcwd()
            try:
                os.chdir(tmp)
                db = AccountDatabase("bare_db.json")
                db.add_or_update_account("Instagram", "fake_locked", "https://www.instagram.com/fake_locked/")
                db.update_account_status("instagram:fake_locked", "REPORTED", "Şikayet edildi", user_marked=True)
                self.assertTrue(db.data["detected_accounts"]["instagram:fake_locked"]["reported"])

                # Automated update (user_marked=None) must NOT overwrite user_marked=True
                db.update_account_status("instagram:fake_locked", "TAKEN_DOWN", "Otomatik")
                self.assertEqual(db.data["detected_accounts"]["instagram:fake_locked"]["status"], "REPORTED")
                self.assertEqual(db.data["detected_accounts"]["instagram:fake_locked"]["notes"], "Şikayet edildi")

                # Explicit user override (user_marked=True) MUST succeed
                db.update_account_status("instagram:fake_locked", "TAKEN_DOWN", "Kullanıcı kapattı", user_marked=True)
                self.assertEqual(db.data["detected_accounts"]["instagram:fake_locked"]["status"], "TAKEN_DOWN")
                self.assertTrue(os.path.exists(os.path.join(tmp, "bare_db.json")))
            finally:
                os.chdir(old_cwd)

    def test_database_legacy_schema_and_corrupt_backup_and_csv_sanitization(self):
        with tempfile.TemporaryDirectory() as tmp:
            legacy_path = os.path.join(tmp, "legacy.json")
            Path(legacy_path).write_text(
                json.dumps({"legitimate_accounts": [], "detected_accounts": {}, "last_scan_time": None}),
                encoding="utf-8",
            )
            db = AccountDatabase(legacy_path)
            self.assertIsNone(db.get_last_scan_id())
            self.assertIn("last_scan_id", db.data)

            corrupt_path = os.path.join(tmp, "corrupt.json")
            Path(corrupt_path).write_text("{broken json", encoding="utf-8")
            db_corrupt = AccountDatabase(corrupt_path)
            self.assertEqual(db_corrupt.data["detected_accounts"], {})
            backups = list(Path(tmp).glob("corrupt.json.corrupt.*.bak"))
            self.assertEqual(len(backups), 1)

            txt_p, csv_p = AccountDatabase.export_evidence(
                tmp,
                [
                    {
                        "platform": "Instagram",
                        "username": "evil1",
                        "status": "SUSPICIOUS",
                        "url": "https://www.instagram.com/evil1/",
                        "display_name": "=CMD|' /C calc'!A0",
                        "bio": "Line1\r\nLine2",
                        "first_detected_at": "2026-12-25T03:00:00",
                        "last_seen_at": "2026-12-25T03:10:00",
                        "notes": "+1+1",
                    },
                    {
                        "platform": "Facebook",
                        "username": "profile.php?id=1000999",
                        "status": "SUSPICIOUS",
                        "url": "https://www.facebook.com/profile.php?id=1000999",
                        "display_name": "FB Fake",
                        "bio": "",
                        "first_detected_at": "2026-12-25T03:00:00",
                        "last_seen_at": "2026-12-25T03:10:00",
                        "notes": "",
                    },
                ],
            )
            csv_text = Path(csv_p).read_text(encoding="utf-8-sig")
            txt_text = Path(txt_p).read_text(encoding="utf-8")
            self.assertIn("'=CMD|", csv_text)
            self.assertIn("'+1+1", csv_text)
            self.assertNotIn("\r\nLine2", txt_text)
            self.assertIn("[Facebook] profile.php?id=1000999", txt_text)
            self.assertNotIn("@profile.php?id=1000999", txt_text)

    def test_generator_nfd_no_double_dots_and_distinct_depths(self):
        gen = UsernamePermutationGenerator(
            base_handles=["@ahmetyilmaz", "aysekaya.06", "C\u0327ag\u0306la"],
            full_names=["I\u0307smail I\u0307s\u0327ik", "Ahmet Yılmaz"],
            context_keywords=["I\u0307stanbul"],
        )
        quick = gen.generate(depth="quick")
        standard = gen.generate(depth="standard")
        deep = gen.generate(depth="deep")
        self.assertLess(len(quick), len(standard))
        self.assertLess(len(standard), len(deep))
        self.assertIn("istanbulahmetyilmaz", standard)
        self.assertIn("cagla", standard)
        for cand in deep:
            self.assertNotIn("..", cand, f"Consecutive dots found: {cand}")
            self.assertTrue(cand.isascii(), f"Non-ASCII candidate: {cand}")
            self.assertFalse(cand.startswith("@"))

    def test_name_matcher_turkish_casing_underscores_titles_and_multi_target(self):
        matcher = NameMatcher(
            full_names=["Ahmet Yılmaz", "Ayşe Kaya"],
            base_handles=["ayilmaz", "ahmetyilmaz", "aysekaya", "___"],
            context_keywords=["avukat", "ankara", "ankarali"],
        )
        # Critical Turkish uppercase İ & NFD & underscore & title/context & generic label impersonators
        suspicious_cases = [
            ("random99", "AHMET YILMAZ", ""),
            ("random99", "AYŞE KAYA", ""),
            ("random99", "AHMET YI\u0307LMAZ", ""),
            ("random99", "Ahmet_Yilmaz", ""),
            ("hesap99", "İFŞA YILMAZ", ""),
            ("hesap99", "Hesap", "Ahmet Yılmaz dolandırıcıdır ifşaları burada"),
            ("random99", "Resmi Ahmet", ""),
            ("random99", "Avukat Ahmet", ""),
            ("random99", "T.C. Ahmet", ""),
            ("avukat_ahmet", "avukat_Ahmet", ""),
            ("ankarali.ahmet", "ankarali ahmet", ""),
            ("ayil.lmaz", "Resmi Hesap", ""),
            ("ahmetyilmaz_fake", "Mehmet Demir", ""),
            ("ayilmaz_fake", "Mehmet Demir", ""),
            ("ayilmaz_resmi", "Ankara Haber", ""),
            ("ayilmaz1", "Eyilmaz (@Eyilmaz1) / X", ""),
        ]
        for uname, dname, bio in suspicious_cases:
            status, reason = matcher.evaluate(uname, dname, bio=bio)
            self.assertEqual(status, "SUSPICIOUS", f"Expected SUSPICIOUS for ({uname}, {dname}, {bio}), got {status}: {reason}")

        # Innocent accounts must stay IGNORED_INNOCENT
        innocent_cases = [
            ("yil.maze", "Esra Yılmaz", ""),
            ("a_yilmaz", "TC Elif Özmen Yılmaz", ""),
            ("a_yilmaz", "T.C. Elif Özmen Yılmaz", ""),
            ("dyilmaze", "Denis Yılmazević", ""),
            ("yilm.aze", "beach. com", ""),
            ("avukatahmet", "Ahmet Oktay", ""),
            ("ayilma", "Ediz Balota", ""),
            ("aylmaz", "elif düzdar", ""),
        ]
        for uname, dname, bio in innocent_cases:
            status, reason = matcher.evaluate(uname, dname, bio=bio)
            self.assertEqual(status, "IGNORED_INNOCENT", f"Expected IGNORED_INNOCENT for ({uname}, {dname}), got {status}: {reason}")

        # Turkish target names with İ/I/ı/ş
        tr_matcher = NameMatcher(["İsmail Işık"], ["ismailisik"])
        self.assertEqual(tr_matcher.evaluate("rnd1", "İSMAİL IŞIK")[0], "SUSPICIOUS")
        self.assertEqual(tr_matcher.evaluate("rnd1", "ISMAIL ISIK")[0], "SUSPICIOUS")

        # Multi-target with different surnames must NOT cross-pair FirstA + LastB
        multi = NameMatcher(["Ahmet Yılmaz", "Ahmet Yılmaz"], ["ahmetyilmaz", "ahmetyilmaz"])
        self.assertEqual(multi.evaluate("rnd1", "Ahmet Kaya")[0], "IGNORED_INNOCENT")
        self.assertEqual(multi.evaluate("rnd1", "Mehmet Yılmaz")[0], "IGNORED_INNOCENT")
        self.assertEqual(multi.evaluate("rnd1", "Ahmet Yılmaz")[0], "SUSPICIOUS")
        self.assertEqual(multi.evaluate("rnd1", "Ahmet Yılmaz")[0], "SUSPICIOUS")

    def test_platform_checker_facebook_pipe_title_people_url_and_tiktok_generic(self):
        # Facebook "| Facebook" suffix + /people/Name/<id> canonicalization
        fb_resp = MagicMock()
        fb_resp.status_code = 200
        fb_resp.url = "https://www.facebook.com/people/Ahmet-Yilmaz/100012345678/"
        fb_resp.text = (
            '<html><head><title>Ahmet Yılmaz | Facebook</title>'
            '<meta property="og:url" content="https://www.facebook.com/people/Ahmet-Yilmaz/100012345678/">'
            '<meta property="og:description" content="Ankara profil"></head><body></body></html>'
        )
        fb_client = AsyncMock()
        fb_client.get.return_value = fb_resp
        fb_client.__aenter__.return_value = fb_client
        fb_client.__aexit__.return_value = False

        checker = PlatformChecker()
        with patch("core.platform_checker.httpx.AsyncClient", return_value=fb_client):
            res = asyncio.run(checker.check_facebook("ahmetyilmaz"))
        self.assertTrue(res["exists"])
        self.assertEqual(res["display_name"], "Ahmet Yılmaz")
        self.assertEqual(res["username"], "profile.php?id=100012345678")
        self.assertEqual(res["url"], "https://www.facebook.com/profile.php?id=100012345678")
        self.assertEqual(res["bio"], "Ankara profil")

        # Facebook bare profile.php or non-http og:url must NOT be trusted as canon_url
        fb_bad_og = MagicMock()
        fb_bad_og.status_code = 200
        fb_bad_og.url = "https://www.facebook.com/real_fake_handle"
        fb_bad_og.text = (
            '<html><head><title>Ahmet Yılmaz | Facebook</title>'
            '<meta property="og:url" content="https://www.facebook.com/profile.php"></head><body></body></html>'
        )
        fb_bad_og_client = AsyncMock()
        fb_bad_og_client.get.return_value = fb_bad_og
        fb_bad_og_client.__aenter__.return_value = fb_bad_og_client
        fb_bad_og_client.__aexit__.return_value = False
        with patch("core.platform_checker.httpx.AsyncClient", return_value=fb_bad_og_client):
            res_bad_og = asyncio.run(checker.check_facebook("real_fake_handle"))
        self.assertTrue(res_bad_og["exists"])
        self.assertEqual(res_bad_og["username"], "real_fake_handle")
        self.assertEqual(res_bad_og["url"], "https://www.facebook.com/real_fake_handle")

        # Facebook Turkish uppercase missing body
        fb_miss = MagicMock()
        fb_miss.status_code = 200
        fb_miss.url = "https://www.facebook.com/deleteduser"
        fb_miss.text = "<html><head><title>Facebook</title></head><body>BU İÇERİK ŞU ANDA KULLANILAMIYOR</body></html>"
        fb_miss_client = AsyncMock()
        fb_miss_client.get.return_value = fb_miss
        fb_miss_client.__aenter__.return_value = fb_miss_client
        fb_miss_client.__aexit__.return_value = False
        with patch("core.platform_checker.httpx.AsyncClient", return_value=fb_miss_client):
            res_miss = asyncio.run(checker.check_facebook("deleteduser"))
        self.assertFalse(res_miss["exists"])
        self.assertTrue(res_miss["confirmed_missing"])

        # TikTok generic "TikTok - Make Your Day" must NOT report exists=True
        tt_generic = MagicMock()
        tt_generic.status_code = 200
        tt_generic.url = "https://www.tiktok.com/@ghostuser"
        tt_generic.text = '<html><head><meta property="og:title" content="TikTok - Make Your Day"></head></html>'
        tt_client = AsyncMock()
        tt_client.get.return_value = tt_generic
        tt_client.__aenter__.return_value = tt_client
        tt_client.__aexit__.return_value = False
        with patch("core.platform_checker.httpx.AsyncClient", return_value=tt_client):
            res_tt = asyncio.run(checker.check_tiktok("ghostuser"))
        self.assertFalse(res_tt["exists"])

        # TikTok curly apostrophe "Couldn’t find this account" must set confirmed_missing=True
        tt_curly = MagicMock()
        tt_curly.status_code = 200
        tt_curly.url = "https://www.tiktok.com/@goneuser"
        tt_curly.text = '<html><head><meta property="og:title" content="Couldn\u2019t find this account"></head></html>'
        tt_curly_client = AsyncMock()
        tt_curly_client.get.return_value = tt_curly
        tt_curly_client.__aenter__.return_value = tt_curly_client
        tt_curly_client.__aexit__.return_value = False
        with patch("core.platform_checker.httpx.AsyncClient", return_value=tt_curly_client):
            res_tt_curly = asyncio.run(checker.check_tiktok("goneuser"))
        self.assertFalse(res_tt_curly["exists"])
        self.assertTrue(res_tt_curly["confirmed_missing"])

        # Instagram meta og:description without content attr must not crash with KeyError
        ig_resp = MagicMock()
        ig_resp.status_code = 200
        ig_resp.url = "https://www.instagram.com/fakeuser/"
        ig_resp.text = (
            '<html><head><meta property="og:title" content="Ahmet Yılmaz (@fakeuser) • Instagram">'
            '<meta property="og:description"></head></html>'
        )
        ig_client = AsyncMock()
        ig_client.get.return_value = ig_resp
        ig_client.__aenter__.return_value = ig_client
        ig_client.__aexit__.return_value = False
        with patch("core.platform_checker.httpx.AsyncClient", return_value=ig_client):
            res_ig = asyncio.run(checker.check_instagram("fakeuser"))
        self.assertTrue(res_ig["exists"])
        self.assertEqual(res_ig["bio"], "")

    def test_osint_google_alerts_cdata_tr_domain_multi_link_and_spoofing(self):
        osint = OsintSearcher()
        atom = """\ufeff<?xml version="1.0" encoding="UTF-8"?>
        <feed xmlns="http://www.w3.org/2005/Atom">
          <entry>
            <title><![CDATA[<b>Ahmet &amp; Ayşe</b> &#39;Yılmaz&#39;]]></title>
            <link rel="self" href="https://www.google.com/alerts/feed/123"/>
            <link rel="alternate" href="https://www.google.com.tr/url?rct=j&amp;url=https://www.instagram.com/ahmet_fake/&amp;ct=ga"/>
            <link rel="related" href="https://example.com/unrelated"/>
            <content><![CDATA[Taklit &amp; <i>sahte</i> profil]]></content>
          </entry>
          <entry>
            <title>Bad JS</title>
            <link href="javascript:alert(1)"/>
          </entry>
        </feed>""".encode("utf-8")
        parsed = osint.parse_google_alerts_xml(atom)
        self.assertEqual(len(parsed), 1)
        self.assertEqual(parsed[0]["platform"], "Instagram")
        self.assertEqual(parsed[0]["username"], "ahmet_fake")
        self.assertEqual(parsed[0]["display_name"], "Ahmet & Ayşe 'Yılmaz'")
        self.assertEqual(parsed[0]["bio"], "Taklit & sahte profil")

        # Spoofed domain, Snapchat username extraction, FB /people/ extraction, bare profile.php rejection
        self.assertEqual(osint._detect_platform("https://evilinstagram.com/ahmetyilmaz"), "Web")
        self.assertFalse(osint._is_valid_profile_url("Instagram", "https://evilinstagram.com/ahmetyilmaz"))
        self.assertEqual(osint._extract_username("Snapchat", "https://www.snapchat.com/add/ayilmaz"), "ayilmaz")
        self.assertEqual(
            osint._extract_username("Facebook", "https://www.facebook.com/people/Ahmet-Yilmaz/1000555666/"),
            "profile.php?id=1000555666",
        )
        self.assertFalse(osint._is_valid_profile_url("Facebook", "https://www.facebook.com/profile.php"))

        # DDG anomaly challenge page stops further queries
        mock_ddg_resp = MagicMock()
        mock_ddg_resp.status_code = 200
        mock_ddg_resp.text = "<html><body>Unfortunately, bots use DuckDuckGo too. anomaly.js</body></html>"
        mock_client = MagicMock()
        mock_client.post.return_value = mock_ddg_resp
        mock_client.__enter__.return_value = mock_client
        mock_client.__exit__.return_value = False
        with patch("core.osint_searcher.httpx.Client", return_value=mock_client):
            osint.find_social_profiles(
                ["Ahmet Yılmaz", "Ayşe Kaya"],
                ["ahmetyilmaz", "aysekaya"],
                enabled_platforms={"instagram": True, "facebook": True, "tiktok": True},
            )
        self.assertTrue(osint.rate_limited)
        self.assertEqual(mock_client.post.call_count, 1)

    def test_report_builder_blocks_javascript_url_and_renders_reported_taken_down(self):
        with tempfile.TemporaryDirectory() as tmp:
            rb = ReportBuilder(tmp)
            report_path = rb.generate_html_report(
                accounts=[
                    {
                        "platform": "Instagram",
                        "username": "evil_js",
                        "url": "javascript:alert(1)",
                        "display_name": "Evil",
                        "bio": None,
                        "notes": None,
                        "status": "SUSPICIOUS",
                        "first_detected_at": None,
                    },
                    {
                        "platform": "Facebook",
                        "username": "profile.php?id=1000123",
                        "url": "https://www.facebook.com/profile.php?id=1000123",
                        "display_name": "Şikayetli",
                        "status": "REPORTED",
                        "notes": "Şikayet edildi",
                        "first_detected_at": "2026-12-25T04:00:00",
                    },
                    {
                        "platform": "Instagram",
                        "username": "kapanan_hesap",
                        "url": "https://www.instagram.com/kapanan_hesap/",
                        "display_name": "Kapandı",
                        "status": "TAKEN_DOWN",
                        "notes": "Kapatıldı",
                        "first_detected_at": "2026-12-25T04:00:00",
                    },
                ],
                target_names=["Ahmet Yılmaz"],
                base_handles=["ahmetyilmaz"],
            )
            html_text = Path(report_path).read_text(encoding="utf-8")
            self.assertNotIn('href="javascript:alert(1)"', html_text)
            self.assertIn('href="#"', html_text)
            self.assertIn('rel="noopener noreferrer"', html_text)
            self.assertIn("Şikayet Edilen Hesaplar (1)", html_text)
            self.assertIn("Kapatılan / Kaldırılan Hesaplar (1)", html_text)
            self.assertIn("<strong>profile.php?id=1000123</strong>", html_text)
            self.assertNotIn("@profile.php?id=1000123", html_text)

    def test_run_scanner_paths_config_recheck_lock_and_reactivation_notes(self):
        self.assertTrue(os.path.isabs(run_scanner.CONFIG_PATH))
        self.assertTrue(os.path.isabs(run_scanner.DB_PATH))
        self.assertTrue(os.path.isabs(run_scanner.REPORTS_DIR))
        self.assertEqual(os.path.dirname(run_scanner.CONFIG_PATH), run_scanner.SCRIPT_DIR)

        with tempfile.TemporaryDirectory() as tmp:
            empty_cfg = os.path.join(tmp, "empty.yaml")
            Path(empty_cfg).write_text("", encoding="utf-8")
            self.assertEqual(run_scanner.load_config(empty_cfg), {})

            bad_cfg = os.path.join(tmp, "bad.yaml")
            Path(bad_cfg).write_text("- item1\n- item2\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                run_scanner.load_config(bad_cfg)

            # recheck_closed_accounts must skip user_marked=True accounts
            db = AccountDatabase(os.path.join(tmp, "db.json"))
            db.add_or_update_account("Instagram", "locked_rep", "https://www.instagram.com/locked_rep/")
            db.update_account_status("instagram:locked_rep", "REPORTED", "Elle şikayet", user_marked=True)
            db.add_or_update_account("Instagram", "auto_susp", "https://www.instagram.com/auto_susp/")
            db.update_account_status("instagram:auto_susp", "SUSPICIOUS", "Otomatik")

            fake_checker = MagicMock()
            fake_checker.check_by_platform = AsyncMock(
                return_value={"platform": "Instagram", "username": "x", "exists": False, "confirmed_missing": True}
            )
            fake_console = MagicMock()
            closed = asyncio.run(run_scanner.recheck_closed_accounts(db, fake_checker, fake_console))
            self.assertEqual(closed, 1)
            self.assertEqual(db.data["detected_accounts"]["instagram:locked_rep"]["status"], "REPORTED")
            self.assertEqual(db.data["detected_accounts"]["instagram:auto_susp"]["status"], "TAKEN_DOWN")

            # Reactivation preserves warning note even when NameMatcher returns SUSPICIOUS
            is_new, acc = db.add_or_update_account(
                "Instagram", "auto_susp", "https://www.instagram.com/auto_susp/", display_name="Ahmet Yılmaz"
            )
            self.assertTrue(is_new)
            nm = NameMatcher(["Ahmet Yılmaz"], ["ahmetyilmaz"])
            newly = []
            st, reason = run_scanner._evaluate_and_record(db, nm, acc, newly)
            self.assertEqual(st, "SUSPICIOUS")
            self.assertIn("yeniden aktif oldu", reason.lower())
            self.assertEqual(len(newly), 1)

    def test_image_radar_handles_empty_url(self):
        radar = ImageRadar()
        links = radar.get_reverse_search_links("")
        self.assertIn("FaceCheck.ID (Yapay Zeka Yüz Tanıma)", links)
        self.assertNotIn("Google Lens", links)
        full_links = radar.get_reverse_search_links("https://www.ahmetyilmaz.tr/favicon.ico")
        self.assertIn("Google Lens", full_links)


if __name__ == "__main__":
    unittest.main()
