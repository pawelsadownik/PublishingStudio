import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from pypdf import PdfReader

from kdp_studio import studio
from kdp_studio.providers import ProviderError


class StudioWorkflowTests(unittest.TestCase):
    def setUp(self):
        test_directory = Path(__file__).resolve().parents[1] / "tmp" / "workflows" / uuid4().hex
        data = patch.object(studio, "DATA", test_directory)
        data.start()
        self.addCleanup(data.stop)
        self.studio = studio.Studio()

    def wait(self, project_id, *states):
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            project = self.studio.projects.get(project_id)
            if project["job"].get("state") in states and project_id not in self.studio.workers:
                return project
            time.sleep(.025)
        self.fail(f"Worker did not reach {states}.")

    def test_book_generation_pause_resume_and_regeneration(self):
        project = self.studio.create({"profile": "mystery", "language": "pl", "demo": True, "seed": False})
        pid = project["id"]
        with self.assertRaisesRegex(ValueError, "zatwierdź"):
            self.studio.start_job(pid, {"scope": "volume"})
        self.studio.audit(pid, "brief")
        self.studio.approve(pid, "brief")

        calls = threading.Event()
        release = threading.Event()
        normal = studio.editorial.generate_demo

        def delayed(*args, **kwargs):
            calls.set()
            release.wait(5)
            return normal(*args, **kwargs)

        with patch.object(studio.editorial, "generate_demo", side_effect=delayed):
            try:
                self.studio.start_job(pid, {"scope": "volume"})
                self.assertTrue(calls.wait(3))
                self.studio.pause_job(pid)
            finally:
                release.set()
            paused = self.wait(pid, "paused")
        self.assertEqual(len(paused["items"]), 1)
        fresh = studio.Studio()
        self.studio = fresh
        fresh.start_job(pid, {"resume": True})
        project = self.wait(pid, "complete")
        self.assertEqual(len(project["items"]), 24)
        self.assertEqual(project["job"]["done"], 24)
        self.assertEqual(len({item["title"] for item in project["items"]}), 24)

        target = project["items"][0]
        preserved = project["items"][1]
        fresh.approve(pid, "item", preserved["id"])
        fresh.start_job(pid, {"scope": "regenerate", "item": target["id"]})
        proposed = self.wait(pid, "complete")
        self.assertNotEqual(proposed["proposals"][target["id"]]["item"]["blocks"], target["blocks"])
        self.assertEqual(proposed["items"][0], target)
        accepted = fresh.proposal(pid, target["id"], True)
        self.assertEqual(accepted["items"][1], preserved)
        self.assertTrue(fresh.public(accepted)["item_states"][preserved["id"]]["approved"])

    def test_missing_audit_provider_for_live_project(self):
        project = self.studio.create({"profile": "coding", "language": "en"})
        with self.assertRaises(ProviderError) as error:
            self.studio.audit(project["id"], "brief")
        self.assertEqual(error.exception.code, "no_provider")
        self.assertFalse(self.studio.public(self.studio.projects.get(project["id"]))["brief_current"])

    def test_completed_demo_book_can_be_rewritten_and_applied_as_one_version(self):
        project = self.studio.create({"profile": "mystery", "language": "pl", "demo": True})
        pid = project["id"]
        with self.assertRaisesRegex(ValueError, "kompletny"):
            self.studio.start_job(pid, {"scope": "volume"})
        with self.assertRaises(ProviderError) as error:
            self.studio.start_job(pid, {"scope": "rewrite-volume", "use_configured": True})
        self.assertEqual(error.exception.code, "no_provider")
        self.studio.start_job(pid, {"scope": "rewrite-volume"})
        generated = self.wait(pid, "complete")
        self.assertEqual(generated["items"], project["items"])
        self.assertEqual(len(generated["proposals"]), 24)
        accepted = self.studio.proposal(pid, None, True, batch=True)
        self.assertEqual(len(accepted["items"]), 24)
        self.assertNotEqual(accepted["items"], project["items"])
        self.assertFalse(accepted["proposals"])
        self.assertEqual(self.studio.restore(pid)["items"], project["items"])


class DownloadedPDFTests(unittest.TestCase):
    def test_reopen_browser_downloads(self):
        directory = Path(__file__).resolve().parents[1] / "tmp" / "browser"
        dimensions = {
            "mystery": (144, 6, 9, 12.574, 9.25, "Żółć"),
            "coding": (96, 8.5, 11, 17.466, 11.25, "Proof"),
            "adhd": (120, 8, 10, 16.520, 10.25, "Żółć"),
        }
        if not (directory / "mystery-interior.pdf").exists():
            self.skipTest("Browser workflow downloads are not available.")
        for profile, (count, width, height, cover_width, cover_height, edit) in dimensions.items():
            with self.subTest(profile=profile):
                inside = PdfReader(directory / f"{profile}-interior.pdf")
                cover = PdfReader(directory / f"{profile}-cover.pdf")
                self.assertEqual(len(inside.pages), count)
                self.assertEqual(len(cover.pages), 1)
                self.assertAlmostEqual(float(inside.pages[0].mediabox.width) / 72, width, places=3)
                self.assertAlmostEqual(float(inside.pages[0].mediabox.height) / 72, height, places=3)
                self.assertAlmostEqual(float(cover.pages[0].mediabox.width) / 72, cover_width, places=3)
                self.assertAlmostEqual(float(cover.pages[0].mediabox.height) / 72, cover_height, places=3)
                self.assertIn(edit, "\n".join(page.extract_text() for page in inside.pages))
                self.assertIn(str(count), inside.pages[-1].extract_text())
                page = cover.pages[0]
                text = page.extract_text()
                self.assertNotIn("KDP barcode area", text)
                self.assertNotIn("Pole kodu KDP", text)
                self.assertNotIn("/StudioTemplate", page["/Resources"].get("/XObject", {}))


if __name__ == "__main__":
    unittest.main()
