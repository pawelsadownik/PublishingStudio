import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4
from zipfile import ZipFile

from PIL import Image
from pypdf import PdfReader, PdfWriter

from kdp_studio import empik, empik_layout, empik_preflight, studio


FIXTURE_ISBN = "9780000000002"
METADATA = {
    "isbn": FIXTURE_ISBN, "category": "Ćwiczenia", "description": "Materiał testowy do kontroli składu.",
    "price_net_pln": "37,50", "release_date": "2027-01-15", "rights_text": True, "rights_assets": True,
    "ai_text": True, "ai_disclosure": "Pomoc AI wykorzystano przy opracowaniu ćwiczeń.",
    "ai_disclosure_approved": True,
}


class EmpikWorkflowTests(unittest.TestCase):
    def setUp(self):
        test_directory = Path(__file__).resolve().parents[1] / "tmp" / "empik-tests" / uuid4().hex
        data = patch.object(studio, "DATA", test_directory)
        data.start()
        self.addCleanup(data.stop)
        self.studio = studio.Studio()

    def create(self, profile):
        source = self.studio.create({"profile": profile, "language": "pl", "demo": True})
        edition = self.studio.create_empik(source["id"], {"language": "pl"})
        return source, edition

    def test_default_formats_and_exact_spines(self):
        cases = (("mystery", "A5", 144, 10.5616), ("coding", "B5", 96, 7.3744), ("adhd", "B5", 120, 8.9680))
        for profile, fmt, pages, spine in cases:
            with self.subTest(profile=profile):
                source, edition = self.create(profile)
                self.assertEqual(self.studio.empik_editions(source["id"])[0]["id"], edition["id"])
                self.assertEqual(edition["empik"]["format"], fmt)
                self.assertEqual(edition["settings"]["pages"], pages)
                self.assertAlmostEqual(float(empik_layout.spine_mm(pages)), spine, places=4)
        self.assertAlmostEqual(float(empik_layout.spine_mm(97)), 7.7728, places=4)
        self.assertTrue(empik.valid_isbn("978-0-00-000000-2"))
        self.assertFalse(empik.valid_isbn("9780000000003"))

    def test_a5_and_b5_packages_are_independent_from_kdp(self):
        cases = (("mystery", [155, 215], [310.5616, 215], 144), ("coding", [175, 245], [347.3744, 245], 96))
        for profile, interior_mm, cover_mm, expected_pages in cases:
            with self.subTest(profile=profile):
                source, edition = self.create(profile)
                pid = edition["id"]
                edited = self.studio.patch(pid, {"title": edition["title"] + " · wydanie testowe", "empik": METADATA})
                current = self.studio.empik.build(edited)
                errors = [item["detail"] for item in current["issues"] if item["severity"] == "error"]
                self.assertEqual(errors, [], errors)
                self.assertEqual(current["status"], "current")
                self.assertEqual(current["pages"], expected_pages)
                self.assertEqual(current["dimensions"]["interior_mm"], interior_mm)
                self.assertAlmostEqual(current["dimensions"]["cover_mm"][0], cover_mm[0], places=4)
                with ZipFile(BytesIO(self.studio.empik.download(edited, "empik.zip"))) as bundle:
                    self.assertEqual(set(bundle.namelist()), set(empik.PACKAGE_FILES))
                    inside = PdfReader(BytesIO(bundle.read("srodek.pdf")))
                    self.assertEqual(len(inside.pages), expected_pages)
                    self.assertIn(FIXTURE_ISBN, inside.pages[1].extract_text())
                    self.assertIn(FIXTURE_ISBN, PdfReader(BytesIO(bundle.read("okladka.pdf"))).pages[0].extract_text())
                    for filename in bundle.namelist():
                        self.assertEqual(bundle.read(filename), self.studio.empik.download(edited, filename))
                    text = bundle.read("dane-publikacji.txt").decode("utf-8-sig")
                    self.assertIn(METADATA["ai_disclosure"], text)
                    self.assertIn("37.50 PLN", text)
                self.assertEqual(self.studio.projects.get(source["id"]), source)
                original_pdf, original_name = self.studio.export(source, "cover")
                self.assertEqual(original_name, f"{profile}-cover.pdf")
                self.assertEqual(len(PdfReader(BytesIO(original_pdf)).pages), 1)

    def test_invalid_isbn_bad_dimension_and_stale_package(self):
        _, edition = self.create("coding")
        pid = edition["id"]
        invalid = self.studio.patch(pid, {"empik": METADATA | {"isbn": "9780000000003"}})
        rejected = self.studio.empik.build(invalid)
        self.assertEqual(rejected["status"], "blocked")
        self.assertTrue(any(check.get("code") == "isbn_invalid" for check in rejected["issues"]))
        edition = self.studio.patch(pid, {"empik": {"isbn": FIXTURE_ISBN}})
        self.assertEqual(self.studio.empik.build(edition)["status"], "current")
        original_inside = self.studio.empik.download(edition, "srodek.pdf")
        cover = self.studio.empik.download(edition, "okladka.pdf")
        front = self.studio.empik.download(edition, "okladka.jpg")
        altered = PdfWriter(clone_from=BytesIO(original_inside))
        altered.pages[0].mediabox.upper_right = (500, 500)
        raw = BytesIO()
        altered.write(raw)
        checks = empik_preflight.verify_empik(raw.getvalue(), cover, front, trim_mm=(165, 235),
                                             spine_mm=7.3744, pages=96, isbn=FIXTURE_ISBN)
        self.assertTrue(any(check["severity"] == "error" and check.get("page") == 1 for check in checks), checks)

        updated = self.studio.patch(pid, {"empik": {"submission_status": "submitted"}})
        self.assertEqual(self.studio.empik.report(updated)["status"], "current")
        updated = self.studio.patch(pid, {"empik": {"blank_pages": 1}})
        stale = self.studio.empik.report(updated)
        self.assertEqual(stale["status"], "stale")
        self.assertEqual(stale["pages"], 97)
        self.assertAlmostEqual(stale["spine_mm"], 7.7728, places=4)
        with self.assertRaises(ValueError):
            self.studio.empik.download(updated, "empik.zip")
        generation = self.studio.empik.build(updated)
        self.assertEqual(generation["status"], "current", generation["issues"])
        self.assertEqual(len(PdfReader(BytesIO(self.studio.empik.download(updated, "srodek.pdf"))).pages), 97)
        self.assertEqual(updated["empik"]["submission_status"], "submitted")

    def test_existing_cover_artwork_is_copied_only_when_requested(self):
        source = self.studio.create({"profile": "adhd", "language": "pl", "demo": True})
        art = BytesIO()
        Image.new("RGB", (200, 300), "#128553").save(art, "PNG")
        source = self.studio.set_image(source["id"], art.getvalue(), source="ai")
        reused = self.studio.create_empik(source["id"], {"reuse_cover": True})
        separate = self.studio.create_empik(source["id"], {"reuse_cover": False})
        name = source["cover"]["image"]
        copied = self.studio.projects.assets(reused["id"]) / name
        self.assertEqual(copied.read_bytes(), art.getvalue())
        self.assertTrue(reused["empik"]["ai_cover"])
        self.assertEqual(separate["cover"]["image"], "")
        self.assertFalse(separate["empik"]["ai_cover"])
        self.assertFalse((self.studio.projects.assets(separate["id"]) / name).exists())
        self.assertTrue((self.studio.projects.assets(source["id"]) / name).exists())

    def test_trash_and_restore_preserve_book_and_linked_edition(self):
        source, edition = self.create("coding")
        self.studio.trash_project(source["id"])
        self.assertEqual([book["id"] for book in self.studio.projects.list()], [edition["id"]])
        self.assertEqual([book["id"] for book in self.studio.projects.list(deleted=True)], [source["id"]])
        self.assertFalse(self.studio.public(self.studio.projects.get(edition["id"]))["source_available"])
        with self.assertRaises(LookupError):
            self.studio.projects.get(source["id"])
        restored = self.studio.projects.set_deleted(source["id"], False)
        self.assertEqual(restored, source)
        self.assertTrue(self.studio.public(self.studio.projects.get(edition["id"]))["source_available"])


if __name__ == "__main__":
    unittest.main()
