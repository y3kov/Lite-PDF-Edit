"""All fixtures are generated in memory. Run on Windows with Python 3.12."""
import sys
import unittest
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import Lite_PDF_edit as app

pdf = app.pdf
STYLE = ("Arial", False, False, 12, 0, True)


class EditorTests(unittest.TestCase):
    def setUp(self):
        with pdf.open() as doc:
            p = doc.new_page(width=360, height=180)
            for y, text in [(32, "Старая строка"), (49, "Вторая строка")]:
                p.insert_text((20, y), text, fontfile=app.fontfile("Arial", False, False),
                              fontname="Original", fontsize=12)
            field = pdf.Widget()
            field.field_name = "example"
            field.field_type = pdf.PDF_WIDGET_TYPE_TEXT
            field.field_value = "01.02.2025"
            field.rect = pdf.Rect(20, 90, 180, 110)
            field.text_fontsize = 11
            p.add_widget(field)
            doc.new_page().insert_text((20, 30), "Page two")
            self.data = doc.tobytes()

    def item(self, kind, paragraph=False):
        with pdf.open(stream=self.data, filetype="pdf") as doc:
            return next(i for i in app.regions(doc[0], paragraph) if i["kind"] == kind)

    def test_text(self):
        out = app.change(self.data, 0, self.item("text"), "Новая", STYLE)
        with pdf.open(stream=out, filetype="pdf") as doc:
            text = doc[0].get_text()
            self.assertNotIn("Старая", text)
            self.assertIn("Новая", text)
            self.assertIn("Вторая", text)
            self.assertIn("Page two", doc[1].get_text())

    def test_field_replacement(self):
        for new in ("02.03.2026", "Пример"):
            out = app.change(self.data, 0, self.item("field"), new, STYLE)
            with pdf.open(stream=out, filetype="pdf") as doc:
                self.assertEqual([w.field_value for w in doc[0].widgets()], [new])
                self.assertEqual(doc[0].get_text().count(new), 1)
                self.assertNotIn("01.02.2025", doc[0].get_text())

    def test_paragraph(self):
        item = self.item("text", True)
        self.assertTrue(item["multi"])
        out = app.change(self.data, 0, item, "Один абзац", STYLE)
        with pdf.open(stream=out, filetype="pdf") as doc:
            self.assertNotIn("Вторая", doc[0].get_text())

    def test_export(self):
        with pdf.open(stream=self.data, filetype="pdf") as doc:
            for fmt in ("PNG", "JPEG"):
                with app.Image.open(BytesIO(app.raster(doc[0], 144, fmt))) as img:
                    self.assertEqual(img.size, (720, 360))
                    self.assertEqual(img.format, fmt)

    def test_save_copy(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "example.pdf"
            app.atomic(path, self.data)
            self.assertEqual(path.read_bytes(), self.data)
            self.assertEqual(list(path.parent.iterdir()), [path])


if __name__ == "__main__":
    unittest.main()
