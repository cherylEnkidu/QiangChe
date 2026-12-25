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

    def test_init_and_edit(self):
        self.setup_mode("--init")
        self.assertEqual(auto_enter.load_config(), auto_enter.DEFAULT_CONFIG)
        auto_enter.save_config({"home": -7, "work": 3, "extra": "fixture"})
        with contextlib.redirect_stdout(io.StringIO()):
            auto_enter.handle_set(["work", "11"])
        self.setup_mode("--init")
        self.assertEqual(auto_enter.load_config(), {"home": -7, "work": 11, "extra": "fixture"})
        self.assertEqual(self.local.stat().st_mode & 0o777, 0o600)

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
        self.assertEqual(self.local.read_bytes(), raw)
        self.assertEqual(preset.read_bytes(), raw)
        backups = list((self.home / ".auto-enter/backups").iterdir())
        self.assertEqual(len(backups), 1)
        manifest = json.loads((backups[0] / "locations.json").read_text())
        for rel, path in manifest.items():
            self.assertEqual((backups[0] / rel).read_bytes(), Path(path).read_bytes())
        preset.write_text('{"work":1}')
        with self.assertRaises(ValueError):
            self.setup_mode("--migrate")
        self.assertEqual(self.local.read_bytes(), raw)

    def test_busy_and_invalid_presets(self):
        with patch.object(install_config, "active_processes", return_value=1), self.assertRaises(ValueError):
            self.setup_mode("--init")
        self.assertFalse(self.local.exists())
        (self.home / ".auto_enter_config.json").write_text("[]")
        with self.assertRaises(ValueError):
            self.setup_mode("--migrate")
        self.assertFalse(self.local.exists())


class TimerTests(unittest.TestCase):
    def test_dry_run_and_compensation(self):
        for measured, expected in [(0, 0), (9, 13)]:
            with self.subTest(measured=measured), patch.object(sys, "argv", [
                "timer", "-t", "12:00", "--wechat-rtt", "--rtt-stat", "avg",
                "--extra-lead-ms", "4", "--dry-run"
            ]), patch.object(auto_enter, "parse_target", return_value=100), patch.object(
                auto_enter.time, "time", side_effect=[80, 80, 91, 95, 100, 100]
            ), patch.object(auto_enter.time, "sleep"), patch.object(
                subprocess, "check_output", return_value=str(measured).encode()
            ) as probe, patch.object(auto_enter, "prepare_macos_return") as backend, contextlib.redirect_stdout(io.StringIO()) as out:
                auto_enter.main()
                self.assertIn("模拟触发时间", out.getvalue())
                self.assertIn(f"Lead Time:   {expected} ms", out.getvalue())
                self.assertEqual(probe.call_args.args[0][-1], "avg")
                backend.assert_not_called()

    def test_explicit_clock(self):
        target = datetime.datetime.fromtimestamp(auto_enter.parse_target("12:34:56.007"))
        self.assertEqual(target.time(), datetime.time(12, 34, 56, 7000))

    def test_targeted_return_uses_selected_process(self):
        from unittest.mock import Mock
        quartz, appkit, gui = Mock(), Mock(), Mock()
        client = Mock()
        appkit.NSRunningApplication.runningApplicationsWithBundleIdentifier_.return_value = [client]
        client.processIdentifier.return_value = 7
        client.isTerminated.return_value = False
        quartz.CGEventCreateKeyboardEvent.side_effect = ["down", "up"]
        with patch.dict(sys.modules, {"Quartz": quartz, "AppKit": appkit, "pyautogui": gui}):
            press, _ = auto_enter.prepare_macos_return(target_wechat=True)
            press()
        gui.failSafeCheck.assert_called_once()
        self.assertEqual([c.args for c in quartz.CGEventPostToPid.call_args_list],
                         [(7, "down"), (7, "up")])
        quartz.CGEventPost.assert_not_called()
