"""Profile configuration, cross-process locks and persistent task cleanup; no accounts."""

import asyncio
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from agents.codex.app_server import AppServer
from agents.codex.config import CodexError, restricted_config
from agents.settings import Settings
from mcp_server.browser.profile import ProfileBusy, ProfileLease, browser_arguments, profile_directory
from mcp_server.server import Metrics


class BrowserProfileTests(unittest.TestCase):
    def test_isolated_arguments_are_mutually_exclusive_with_profile(self):
        args = browser_arguments()
        self.assertIn("--isolated", args)
        self.assertIn("--headless", args)
        self.assertNotIn("--user-data-dir", args)
        with self.assertRaises(ValueError):
            browser_arguments("isolated", Path("unused"))

    def test_persistent_is_dedicated_and_headed_setup_is_visible(self):
        with tempfile.TemporaryDirectory() as root:
            directory = Path(root) / "profile"
            args = browser_arguments("persistent", directory, headed=True)
            self.assertIn("--user-data-dir", args)
            self.assertNotIn("--isolated", args)
            self.assertNotIn("--headless", args)
            self.assertIn("none", args)

    def test_profile_inside_repository_is_rejected(self):
        with self.assertRaises(ValueError):
            profile_directory(Path(__file__).resolve().parents[2] / "tests" / "artifacts" / "profile")

    def test_existing_non_call2cart_profile_is_not_adopted(self):
        with tempfile.TemporaryDirectory() as root:
            directory = Path(root) / "personal-profile"
            directory.mkdir()
            (directory / "Local State").write_text("fixture", encoding="utf-8")
            with self.assertRaises(ValueError):
                with ProfileLease(directory):
                    pass
            self.assertEqual((directory / "Local State").read_text(), "fixture")

    def test_two_independent_processes_conflict_and_can_reuse_after_release(self):
        code = "import sys; from pathlib import Path; from mcp_server.browser.profile import ProfileLease,ProfileBusy;\ntry:\n with ProfileLease(Path(sys.argv[1])): print('acquired')\nexcept ProfileBusy:\n print('busy')"
        with tempfile.TemporaryDirectory() as root:
            directory = Path(root) / "profile"
            with ProfileLease(directory):
                conflict = subprocess.run([sys.executable, "-c", code, str(directory)], capture_output=True, text=True, check=True)
                self.assertEqual(conflict.stdout.strip(), "busy")
            reuse = subprocess.run([sys.executable, "-c", code, str(directory)], capture_output=True, text=True, check=True)
            self.assertEqual(reuse.stdout.strip(), "acquired")
            self.assertTrue(directory.is_dir())

    def test_environment_defaults_and_mcp_arguments(self):
        with patch.dict(os.environ, {"CALL2CART_CODEX_BROWSER_MODE": "isolated"}):
            self.assertEqual(Settings.from_env().browser_mode, "isolated")
        with tempfile.TemporaryDirectory() as root:
            settings = Settings(browser_mode="persistent", browser_profile_dir=str(Path(root) / "profile"))
            args = restricted_config(Path(root) / "output", settings, {})["mcp_servers.call2cart"]["args"]
            self.assertIn("persistent", args)
            self.assertNotIn("--isolated", args)
            self.assertIn("--profile-dir", args)


class PersistentProtocolTests(unittest.IsolatedAsyncioTestCase):
    async def test_clean_close_preserves_profile_and_releases_lease(self):
        with tempfile.TemporaryDirectory() as root:
            directory = Path(root) / "profile"
            settings = Settings(browser_mode="persistent", browser_profile_dir=str(directory), cleanup_timeout=2)
            client = AppServer(settings, Path(root) / "output", lambda *a: None,
                               command=[sys.executable, str(Path(__file__).parents[1] / "support" / "fake_codex.py"), "normal"])
            try:
                self.assertEqual(await client.execute("fixture"), "completed")
                with self.assertRaises(ProfileBusy):
                    with ProfileLease(directory):
                        pass
            finally:
                await client.close()
            self.assertTrue(client.metrics["browser_close_ack"])
            self.assertTrue(client.metrics["thread_unloaded"])
            self.assertTrue(directory.is_dir())
            with ProfileLease(directory):
                pass

    async def test_busy_profile_is_a_clear_error_before_starting_codex(self):
        with tempfile.TemporaryDirectory() as root:
            directory = Path(root) / "profile"
            with ProfileLease(directory):
                settings = Settings(browser_mode="persistent", browser_profile_dir=str(directory))
                client = AppServer(settings, Path(root) / "output", lambda *a: None)
                try:
                    with self.assertRaises(CodexError) as caught, patch("agents.codex.app_server.shutil.which", return_value="codex"):
                        await client.execute("fixture")
                    self.assertEqual(caught.exception.code, "profile_busy")
                    self.assertIsNone(client.process)
                finally:
                    await client.close()

    async def test_authenticated_snapshots_cannot_be_saved_to_file(self):
        from types import SimpleNamespace
        from fastmcp.exceptions import ToolError
        with tempfile.TemporaryDirectory() as root:
            metrics = Metrics(Path(root) / "metrics.jsonl", persistent=True)
            context = SimpleNamespace(message=SimpleNamespace(name="browser_snapshot", arguments={"filename": "private.yml"}))
            async def should_not_run(context):
                self.fail("A file-writing tool call was forwarded")
            with self.assertRaises(ToolError):
                await metrics.on_call_tool(context, should_not_run)
