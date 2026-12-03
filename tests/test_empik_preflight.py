from io import BytesIO
from pathlib import Path
import unittest

from PIL import Image
from reportlab.lib.colors import CMYKColor
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas

from kdp_studio.empik_layout import cover, dimensions, front_jpg
from kdp_studio.empik_preflight import COVER, FRONT, INTERIOR, PT_PER_MM, verify_empik
from kdp_studio.layout_common import SANS, load_fonts


ISBN = "9780306406157"


def sample_pdf(width, height, count, *, isbn=ISBN, painter=None):
    load_fonts()
    stream = BytesIO()
    w, h, bleed = width * PT_PER_MM, height * PT_PER_MM, 5 * PT_PER_MM
    c = Canvas(stream, pagesize=(w, h), initialFontName=SANS,
               trimBox=(bleed, bleed, w - bleed, h - bleed), bleedBox=(0, 0, w, h))
    for index in range(count):
        if index == min(1, count - 1):
            c.setFillColor(CMYKColor(0, 0, 0, 1))
            c.setFont(SANS, 10)
            c.drawString(35, h - 40, f"ISBN {isbn}")
        if index == 0 and painter:
            painter(c)
        c.showPage()
    c.save()
    return stream.getvalue()


class EmpikPreflightTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pages = 30
        cls.format = "A5"
        cls.project = {"title": "Treść testowa", "author": "Autor", "language": "pl", "profile": "adhd",
                       "settings": {"direction": "ltr"}, "empik": {"format": cls.format, "isbn": ISBN}, "cover": {}}
        cls.media = dimensions(cls.format, cls.pages)
        cls.size = (cls.media["trim_width_mm"], cls.media["trim_height_mm"])
        cls.cover_pdf, cls.report = cover(cls.project, Path("."), cls.pages)
        cls.jpg = front_jpg(cls.cover_pdf, cls.project, cls.pages)
        cls.interior_pdf = sample_pdf(cls.media["interior_width_mm"], cls.media["interior_height_mm"], cls.pages)

    def check_files(self, *, interior=None, cover_pdf=None, jpg=None, isbn=ISBN):
        return verify_empik(interior or self.interior_pdf, cover_pdf or self.cover_pdf, jpg or self.jpg,
                            trim_mm=self.size, spine_mm=self.media["spine_mm"], pages=self.pages, isbn=isbn,
                            barcode_mm=self.report["barcode_mm"], metadata=f"ISBN: {isbn}")

    def test_artifacts_match_geometry_and_ean(self):
        result = self.check_files()
        self.assertFalse([row for row in result if row["severity"] == "error"], result)
        passed = {(row["where"], row["code"]) for row in result if row["severity"] == "pass"}
        self.assertTrue({(COVER, "ean"), (COVER, "ink_limit"), (COVER, "dimensions"), (COVER, "color_space"),
                         (INTERIOR, "printed_isbn"), (FRONT, "jpg_crop")} <= passed)

    def test_invalid_isbn_and_wrong_pdf_dimensions(self):
        malformed = sample_pdf(156, 215, self.pages)
        results = self.check_files(interior=malformed, isbn="9780306406150")
        errors = {(row["where"], row["code"]) for row in results if row["severity"] == "error"}
        self.assertIn((INTERIOR, "dimensions"), errors)
        self.assertIn((INTERIOR, "printed_isbn"), errors)
        self.assertIn(("dane-publikacji.txt", "isbn_checksum"), errors)
        self.assertIn((COVER, "ean"), errors)

    def test_cmyk_metadata_does_not_override_real_rgb_or_raster_ink(self):
        def fake_cmyk(canvas):
            canvas.setSubject("CMYK, 300 ppi")
            canvas.setFillColorRGB(0.1, 0.3, 0.5)
            canvas.rect(80, 80, 40, 35, stroke=0, fill=1)
            image = Image.new("CMYK", (120, 120), (204, 204, 204, 204))
            canvas.drawImage(ImageReader(image), 180, 90, 24, 24)

        payload = sample_pdf(self.media["cover_width_mm"], self.media["cover_height_mm"], 1, painter=fake_cmyk)
        errors = {(row["where"], row["code"]) for row in self.check_files(cover_pdf=payload)
                  if row["severity"] == "error"}
        self.assertIn((COVER, "color_space"), errors)
        self.assertIn((COVER, "ink_limit"), errors)

    def test_interior_raster_effective_ppi_is_advisory_and_cmy_is_error(self):
        def low_ppi(canvas):
            image = Image.new("CMYK", (40, 40), (40, 0, 0, 90))
            canvas.drawImage(ImageReader(image), 55, 55, 24, 24)

        payload = sample_pdf(self.media["interior_width_mm"], self.media["interior_height_mm"],
                             self.pages, painter=low_ppi)
        findings = {(row["where"], row["code"], row["severity"]) for row in self.check_files(interior=payload)}
        self.assertIn((INTERIOR, "ppi", "warning"), findings)
        self.assertIn((INTERIOR, "color_space", "error"), findings)

    def test_used_base_font_and_nonopaque_graphics_are_rejected(self):
        def non_flattened(canvas):
            canvas.setFillColor(CMYKColor(0, 0, 0, 1))
            canvas.setFont("Helvetica", 12)
            canvas.setFillAlpha(0.5)
            canvas.drawString(40, 100, "Non-embedded font and translucent text")

        payload = sample_pdf(self.media["interior_width_mm"], self.media["interior_height_mm"],
                             self.pages, painter=non_flattened)
        errors = {(row["where"], row["code"]) for row in self.check_files(interior=payload)
                  if row["severity"] == "error"}
        self.assertIn((INTERIOR, "font"), errors)
        self.assertIn((INTERIOR, "transparency"), errors)

    def test_jpg_matching_ratio_but_entirely_different_content_is_rejected(self):
        buffer = BytesIO()
        Image.new("RGB", (1600, round(1600 * self.size[1] / self.size[0])), "#F03581").save(buffer, "JPEG")
        checks = {(row["where"], row["code"], row["severity"]) for row in self.check_files(jpg=buffer.getvalue())}
        self.assertIn((FRONT, "jpg_dimensions", "pass"), checks)
        self.assertIn((FRONT, "jpg_crop", "error"), checks)


if __name__ == "__main__":
    unittest.main()
