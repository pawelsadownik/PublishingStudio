from io import BytesIO
from pathlib import Path
from shutil import copyfile
from unittest import TestCase
from uuid import uuid4

from PIL import Image
from pypdf import PdfReader

from kdp_studio import editorial, layout


TEST_TMP = Path(__file__).resolve().parents[1] / "tmp"


class PublishingLayoutTests(TestCase):
    def project(self, profile, language):
        project = editorial.new_project(profile, language)
        project["items"] = editorial.seed_demo(project)
        project["template"] = layout.default_template(profile)
        project["author"] = "Zażółć gęślą jaźń"
        project["cover"] = {"back": editorial.PROFILES[profile]["description"][language]}
        return project

    def test_six_demo_books_and_separate_exports(self):
        geometries = {
            "mystery": (144, 6, 9, 12.574, 9.25),
            "coding": (96, 8.5, 11, 17.466, 11.25),
            "adhd": (120, 8, 10, 16.52, 10.25),
        }
        directory = TEST_TMP
        for profile, (pages, width, height, cover_width, cover_height) in geometries.items():
            for language in ("en", "pl"):
                with self.subTest(profile=profile, language=language):
                    project = self.project(profile, language)
                    data, report = layout.interior(project, Path(directory))
                    reader = PdfReader(BytesIO(data), strict=True)
                    self.assertEqual(len(reader.pages), pages)
                    self.assertEqual((report["width"], report["height"]), (width, height))
                    self.assertEqual(report["issues"], [])
                    self.assertTrue(report["fonts_embedded"])
                    self.assertIn("Zażółć gęślą jaźń", reader.pages[0].extract_text())
                    self.assertEqual([entry["book_page"] for entry in report["sections"]], list(range(1, pages + 1)))
                    self.assertEqual(report["sections"][0]["section"], "front")
                    self.assertEqual(report["sections"][-1]["section"], "answer")

                    data, report = layout.cover(project, Path(directory))
                    reader = PdfReader(BytesIO(data), strict=True)
                    self.assertEqual(len(reader.pages), 1)
                    self.assertEqual((report["width"], report["height"]), (cover_width, cover_height))
                    self.assertTrue(report["fonts_embedded"])
                    self.assertEqual(report["issues"], [])
                    self.assertFalse(report["guides"])
                    self.assertNotIn("Overall Dimensions", reader.pages[0].extract_text())
                    self.assertIn("Zażółć gęślą jaźń", reader.pages[0].extract_text())
                    left, top, right, bottom = report["barcode"]
                    self.assertAlmostEqual(right - left, 2 * 72, delta=.01)
                    self.assertAlmostEqual(bottom - top, 1.2 * 72, delta=.01)

    def test_edit_bleed_and_independent_key_view(self):
        project = self.project("coding", "pl")
        project["settings"]["bleed"] = True
        project["items"][0]["blocks"][0]["text"] = "Ręczna poprawka pokazuje gęślą jaźń."
        directory = TEST_TMP
        proof, reader = layout.interior(project, Path(directory), "reader")
        _, answer = layout.interior(project, Path(directory), "answer")
        self.assertEqual((reader["width"], reader["height"]), (8.625, 11.25))
        self.assertEqual(reader["pages"] + answer["pages"], 96)
        self.assertEqual(answer["sections"][0]["section"], "answer")
        self.assertEqual(answer["sections"][0]["page"], 1)
        self.assertNotEqual(answer["sections"][0]["book_page"], 1)
        self.assertIn("Ręczna poprawka", PdfReader(BytesIO(proof)).pages[3].extract_text())
        with Image.open(BytesIO(layout.render_page(proof, 3, 560))) as png:
            self.assertEqual((png.format, png.width), ("PNG", 560))

    def test_mystery_layout_reorders_real_print_text_and_omits_legacy_worksheet(self):
        project = self.project("mystery", "pl")
        blocks = project["items"][0]["blocks"]
        blocks[-1]["text"] += " Uzasadnij wybór dwoma dowodami."
        blocks.append({"type": "writing", "lines": 8})
        anchor = f"chapter:{project['plan'][0]['id']}"
        project["text_blocks"] = [{"id": "test-block", "target": anchor, "style": "heading",
                                   "position": "before", "text": "Moje wyzwania"}]
        project["page_layouts"] = {anchor: {"order": ["body:1", "custom:test-block"],
                                            "align": {"custom:test-block": "right"}}}
        data, report = layout.interior(project, TEST_TMP)
        pages = PdfReader(BytesIO(data)).pages
        self.assertEqual(len(pages), 144)
        title = pages[0].extract_text()
        self.assertIn("AUTOR", title)
        self.assertNotIn("01", title)
        chapter = next(page for page in report["sections"] if page["anchor"] == anchor)
        elements = chapter["elements"]
        self.assertEqual(elements[1], {"id": "custom:test-block", "text": "Moje wyzwania", "align": "right"})
        printed = pages[chapter["page"] - 1].extract_text()
        self.assertLess(printed.index(elements[0]["text"]), printed.index("Moje wyzwania"))
        text = "".join(page.extract_text() for page in pages)
        for removed in ("Uzasadnij", "Notatki o dowodach", "Inne możliwe wyjaśnienia", "Wniosek i uzasadnienie"):
            self.assertNotIn(removed, text)

    def test_template_import_guides_and_changed_print_settings(self):
        project = self.project("adhd", "en")
        assets = TEST_TMP / f"layout-{uuid4().hex}"
        assets.mkdir(parents=True)
        self.addCleanup(assets.rmdir)
        self.addCleanup((assets / "new-template.pdf").unlink, missing_ok=True)
        copyfile(layout.template_path(project["template"], assets), assets / "new-template.pdf")
        project["template"] = layout.inspect_template(assets / "new-template.pdf")
        data, cover = layout.cover(project, assets, "reference")
        text = PdfReader(BytesIO(data)).pages[0].extract_text()
        self.assertTrue(cover["template_match"])
        self.assertTrue(cover["guides"])
        self.assertIn("Overall Dimensions", text)

        project["settings"]["pages"] += 2
        project["settings"]["paper"] = "cream"
        _, cover = layout.cover(project, assets)
        self.assertFalse(cover["template_match"])
        self.assertIn("liczba stron", cover["mismatches"])
        self.assertIn("papier", cover["mismatches"])
        self.assertTrue(any(finding["severity"] == "error" for finding in cover["issues"]))
