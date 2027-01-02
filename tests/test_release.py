"""Offline tests. No keyboard backend or live network probe is used."""
import contextlib
import datetime
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import auto_enter
from scripts import install_config


class InstallationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.repo = self.home / "clone"
        self.repo.mkdir()
        (self.repo / ".git").mkdir()
        shutil.copyfile(install_config.ROOT / "config.example.json", self.repo / "config.example.json")
        self.local = self.repo / "config.local.json"
        for binding in (patch.object(install_config, "ROOT", self.repo),
                        patch.object(install_config, "LOCAL", self.local),
                        patch.object(install_config, "SYSTEM_APPS", self.home / "apps"),
                        patch.object(Path, "home", return_value=self.home),
                        patch.object(install_config, "active_processes", return_value=0),
                        patch.object(auto_enter, "CONFIG_PATH", self.local)):
            binding.start()
            self.addCleanup(binding.stop)

    def setup_mode(self, mode):
        with patch.object(sys, "argv", ["setup", mode]), contextlib.redirect_stdout(io.StringIO()):
            install_config.main()

    def test_discover_renamed_and_legacy_apps(self):
        apps = [self.repo / name for name in ("抢车助手.app", "AutoEnterApp.app")]
        for app in apps:
            app.mkdir()
        self.assertCountEqual(install_config.discover(None), apps)

    def test_init_and_edit(self):
        self.setup_mode("--init")
        self.assertEqual(auto_enter.load_config(), {"default": 80, "dynamic": 0})
        self.local.write_text(json.dumps({"home": -7, "work": 3, "extra": "fixture"}))
        self.assertEqual(auto_enter.load_config(), {"default": -7, "extra": "fixture"})
        with contextlib.redirect_stdout(io.StringIO()), patch.object(sys, "argv", ["timer", "set", "11"]):
            auto_enter.main()
        self.setup_mode("--init")
        self.assertEqual(json.loads(self.local.read_bytes()), {"extra": "fixture", "default": 11})
        self.assertEqual(self.local.stat().st_mode & 0o777, 0o600)

    def test_new_default_survives_legacy_fields(self):
        self.local.write_text('{"default":0,"home":-7,"work":3}')
        self.assertEqual(auto_enter.load_config(), {"default": 0})

    def test_http_install_and_rollback_material(self):
        old = self.home / "Downloads/QiangChe"
        old.mkdir(parents=True)
        entry = old / "auto_enter.py"
        entry.write_text("# synthetic legacy application")
        preset = self.home / ".auto_enter_config.json"
        raw = b'{"home":11, "work":-8, "fixture":true}\n'
        preset.write_bytes(raw)
        with self.assertRaises(ValueError):
            self.setup_mode("--init")
        self.setup_mode("--migrate")
        self.setup_mode("--migrate")
        self.assertEqual(json.loads(self.local.read_bytes()), {"default": 11, "fixture": True})
        self.assertEqual(preset.read_bytes(), raw)
        backups = list((self.home / ".auto-enter/backups").iterdir())
        self.assertEqual(len(backups), 1)
        manifest = json.loads((backups[0] / "locations.json").read_text())
        for rel, path in manifest.items():
            self.assertEqual((backups[0] / rel).read_bytes(), Path(path).read_bytes())
        preset.write_text('{"work":1}')
        with self.assertRaises(ValueError):
            self.setup_mode("--migrate")
        self.assertEqual(json.loads(self.local.read_bytes()), {"default": 11, "fixture": True})

    def test_busy_and_invalid_presets(self):
        with patch.object(install_config, "active_processes", return_value=1), self.assertRaises(ValueError):
            self.setup_mode("--init")
        self.assertFalse(self.local.exists())
        (self.home / ".auto_enter_config.json").write_text("[]")
        with self.assertRaises(ValueError):
            self.setup_mode("--migrate")
        self.assertFalse(self.local.exists())


class ProcessTests(unittest.TestCase):
    def test_recognize_both_executable_names(self):
        output = "1 /Apps/抢车助手.app/Contents/MacOS/抢车助手\n2 /Apps/AutoEnterApp.app/Contents/MacOS/AutoEnterApp\n"
        with patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 0, stdout=output)):
            self.assertEqual(install_config.active_processes(), 2)


class TimerTests(unittest.TestCase):
    def test_dry_run_and_compensation(self):
        for measured in (0, 9):
            with self.subTest(measured=measured), patch.object(sys, "argv", [
                "timer", "-t", "12:00", "--wechat-rtt", "--dry-run"
            ]), patch.object(auto_enter, "load_config", return_value={"default": 80, "dynamic": 20}), patch.object(auto_enter, "parse_target", return_value=100), patch.object(
                auto_enter.time, "time", side_effect=[75, 80, 91, 95, 100, 100]
            ), patch.object(auto_enter.time, "sleep"), patch.object(
                subprocess, "check_output", return_value=str(measured).encode()
            ), patch.object(auto_enter, "prepare_macos_return") as backend, contextlib.redirect_stdout(io.StringIO()) as out:
                auto_enter.main()
                self.assertIn("模拟触发时间", out.getvalue())
                self.assertIn(f"提前量 {20 + measured} ms，计划触发", out.getvalue())
                backend.assert_not_called()

    def test_saved_default_and_debug_override(self):
        with tempfile.TemporaryDirectory() as root, patch.object(
            auto_enter, 'CONFIG_PATH', Path(root)/'config.local.json'
        ), patch.object(auto_enter, 'next_hour', return_value=100), patch.object(
            auto_enter.time, 'time', return_value=10
        ), patch.object(auto_enter, 'countdown') as countdown, contextlib.redirect_stdout(io.StringIO()):
            auto_enter.save_default(-5)
            with patch.object(sys, 'argv', ['timer', '-n', '-l', '20', '--dry-run']):
                auto_enter.main()
                countdown.assert_called_once_with(99.98)
            with patch.object(sys, 'argv', ['timer', '-n', '--dry-run']):
                auto_enter.main()
                countdown.assert_called_with(100.005)
            self.assertEqual(auto_enter.load_config()["default"], -5)

    def test_dynamic_value_is_independent(self):
        with tempfile.TemporaryDirectory() as root, patch.object(
            auto_enter, 'CONFIG_PATH', Path(root)/'config.local.json'
        ), patch.object(auto_enter, 'next_hour', return_value=100), patch.object(
            auto_enter.time, 'time', return_value=10
        ), patch.object(auto_enter, 'wechat_lead', return_value=6) as probe, patch.object(
            auto_enter, 'countdown'
        ) as countdown, contextlib.redirect_stdout(io.StringIO()):
            auto_enter.save_default(-5)
            with patch.object(sys, 'argv', ['timer', 'set', 'dynamic', '20']):
                auto_enter.main()
            with patch.object(sys, 'argv', ['timer', '-n', '--dynamic', '--dry-run']):
                auto_enter.main()
                probe.assert_called_with(99.98)
                countdown.assert_called_with(99.974)
            with patch.object(sys, 'argv', ['timer', '-n', '--dynamic', '-l', '3000', '--dry-run']):
                auto_enter.main()
                probe.assert_called_with(97)
                countdown.assert_called_with(96.994)
            self.assertEqual(auto_enter.load_config(), {"default": -5, "dynamic": 20})

    def test_whole_hour_only(self):
        now = datetime.datetime(2025, 6, 10, 15, 42, 23)
        for text in ["16", "16:00"]:
            self.assertEqual(auto_enter.parse_target(text, now), auto_enter.next_hour(now))
        midnight = datetime.datetime(2025, 6, 11)
        self.assertEqual(auto_enter.parse_target("00:00", now), midnight.timestamp())
        for text in ["16:01", "16:00:00", "15", "24", "11:30:00.300"]:
            with self.assertRaises(ValueError):
                auto_enter.parse_target(text, now)

    def test_wechat_only_and_prepared_before_fire(self):
        from unittest.mock import Mock
        quartz, appkit, client = Mock(), Mock(), Mock()
        lookup = appkit.NSRunningApplication.runningApplicationsWithBundleIdentifier_
        client.processIdentifier.return_value = 7
        client.isTerminated.return_value = False
        quartz.CGEventCreateKeyboardEvent.side_effect = ["down", "up"]
        with patch.dict(sys.modules, {"Quartz": quartz, "AppKit": appkit}):
            for apps in [[], [client, client]]:
                lookup.return_value = apps
                with self.assertRaises(SystemExit):
                    auto_enter.prepare_macos_return()
            lookup.return_value = [client]
            lookup.reset_mock()
            press = auto_enter.prepare_macos_return()
            self.assertEqual(quartz.CGEventCreateKeyboardEvent.call_count, 2)
            quartz.CGEventPostToPid.assert_not_called()
            press()
            client.isTerminated.return_value = True
            with self.assertRaises(SystemExit):
                press()
        lookup.assert_called_once_with("com.tencent.xinWeChat")
        self.assertEqual([c.args for c in quartz.CGEventPostToPid.call_args_list],
                         [(7, "down"), (7, "up")])
        quartz.CGEventPost.assert_not_called()
        appkit.NSWorkspace.sharedWorkspace.assert_not_called()
