"""Smoke tests for the web interface.

Run with:  .venv/bin/python -m unittest discover -s tests -v
The build test takes roughly 15–30 seconds because it renders real PDFs.
"""

from __future__ import annotations

import base64
import tempfile
import time
import unittest
from pathlib import Path

from bookbuild.fonts import font_choice_groups, font_css, size_css
from bookbuild.web import create_app


class WebTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.app = create_app(Path(cls.tmp.name), password="")
        cls.client = cls.app.test_client()
        response = cls.client.post(
            "/new",
            data={
                "title": "Web Test Book",
                "author": "Tester",
                "profile": "tech",
                "from_example": "1",
            },
            follow_redirects=True,
        )
        assert response.status_code == 200
        cls.slug = cls.app.config["LIBRARY"].list()[0].slug

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_dashboard_and_pages(self):
        for path in ["/", "/new", "/healthz", "/static/editor.js", f"/b/{self.slug}", f"/b/{self.slug}?tab=content",
                     f"/b/{self.slug}?tab=meta", f"/b/{self.slug}?tab=cover", f"/b/{self.slug}?tab=assets"]:
            response = self.client.get(path)
            self.assertEqual(response.status_code, 200, path)

    def test_editor_controls(self):
        page = self.client.get(f"/b/{self.slug}?tab=content")
        self.assertIn(b'id="format-bar"', page.data)
        self.assertIn(b'data-cmd="bold"', page.data)
        self.assertIn(b'data-cmd="align-center"', page.data)
        self.assertIn(b'id="theme-toggle"', page.data)
        self.assertIn(b'bookbuild-theme', page.data)

    def test_size_controls(self):
        content = self.client.get(f"/b/{self.slug}?tab=content")
        self.assertIn(b'id="size-tools"', content.data)
        self.assertIn(b'data-cmd="size-larger"', content.data)
        self.assertIn(b'id="size-select"', content.data)
        self.assertIn(b'data-sizes="80,90,100,110,120,140,160,200"', content.data)

        preview = self.client.post(
            f"/b/{self.slug}/content/preview",
            json={"text": "A [larger word]{.size-120} here."},
        )
        self.assertEqual(preview.status_code, 200)
        self.assertIn(b'class="size-120"', preview.data)
        self.assertIn(b".size-120", preview.data)

        css = size_css()
        self.assertIn(".size-120", css)
        self.assertIn("font-size: 120%", css)

    def test_font_controls(self):
        content = self.client.get(f"/b/{self.slug}?tab=content")
        self.assertIn(b'id="font-select"', content.data)
        self.assertIn(b'value="font-body"', content.data)

        settings = self.client.get(f"/b/{self.slug}?tab=meta")
        self.assertIn(b'<select id="body_font" name="body_font">', settings.data)
        self.assertIn(b'<select id="heading_font"', settings.data)
        self.assertIn(b'<select id="mono_font"', settings.data)
        self.assertIn(b'<select id="inline_fonts" name="inline_fonts" multiple', settings.data)

        preview = self.client.post(
            f"/b/{self.slug}/content/preview",
            json={"text": "A [fancy]{.font-georgia} word."},
        )
        self.assertEqual(preview.status_code, 200)
        self.assertIn(b'class="font-georgia"', preview.data)

        book = self.app.config["LIBRARY"].get_book(self.slug)
        css = font_css(book)
        self.assertIn(".font-georgia", css)  # safe font, no configuration
        self.assertIn('"Georgia"', css)

        groups = font_choice_groups(book)
        self.assertEqual(groups[0][0], "Safe fonts")
        self.assertTrue(any(c["key"] == "font-georgia" for c in groups[0][1]))
        self.assertTrue(any(c["key"] == "font-arial" for c in groups[0][1]))

        book.data["typography"]["inline_fonts"] = ["Georgia"]
        css = font_css(book)
        self.assertIn(".font-georgia", css)
        self.assertIn('"Georgia"', css)

    def test_missing_book(self):
        self.assertEqual(self.client.get("/b/does-not-exist").status_code, 404)

    def test_preview(self):
        response = self.client.post(
            f"/b/{self.slug}/content/preview",
            json={"text": "# Hello\n\nSome **bold** text."},
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"<strong>", response.data)

        aligned = self.client.post(
            f"/b/{self.slug}/content/preview",
            json={"text": "::: center\nMiddle\n:::\n"},
        )
        self.assertEqual(aligned.status_code, 200)
        self.assertIn(b'class="center"', aligned.data)

    def test_metadata_roundtrip(self):
        response = self.client.post(
            f"/b/{self.slug}/meta",
            data={
                "title": "Web Test Book",
                "author": "Tester",
                "trim": "7x10",
                "paper": "bw-white",
                "chapter_start": "right",
                "toc_depth": "2",
                "body_font": "Arial",
                "heading_font": "Arial",
                "mono_font": "Courier New",
                "inline_fonts": ["Georgia", "Palatino"],
                "body_size": "10.5",
                "line_height": "1.5",
                "align": "justify",
                "folio": "outer",
                "margin_top": "0.85",
                "margin_bottom": "0.85",
                "margin_outside": "0.7",
                "print_price": "29.99",
                "ebook_price": "9.99",
            },
            follow_redirects=True,
        )
        self.assertEqual(response.status_code, 200)
        book = self.app.config["LIBRARY"].get_book(self.slug)
        self.assertEqual(book.title, "Web Test Book")
        self.assertEqual(book.get("typography.inline_fonts"), ["Georgia", "Palatino"])

    def test_build_and_download(self):
        self.client.post(f"/b/{self.slug}/build")
        job = None
        for _ in range(120):
            job = self.client.get(f"/api/books/{self.slug}/job").get_json()
            if job.get("state") in ("success", "failed"):
                break
            time.sleep(1)
        self.assertIsNotNone(job)
        self.assertEqual(job["state"], "success", job.get("log", [])[-8:])
        self.assertEqual(job["result"]["blocking"], 0)

        for kind in ("interior", "cover", "epub", "all"):
            response = self.client.get(f"/b/{self.slug}/download/{kind}")
            self.assertEqual(response.status_code, 200, kind)
            self.assertGreater(len(response.data), 1000, kind)

        page = self.client.get(f"/b/{self.slug}")
        self.assertIn(b"Preflight", page.data)
        self.assertEqual(self.client.get(f"/b/{self.slug}/thumb.png").status_code, 200)

    def test_auth_required(self):
        app = create_app(Path(self.tmp.name), password="secret")
        client = app.test_client()
        self.assertEqual(client.get("/").status_code, 401)
        token = base64.b64encode(b"bookbuild:secret").decode()
        self.assertEqual(client.get("/", headers={"Authorization": f"Basic {token}"}).status_code, 200)
        bad = base64.b64encode(b"bookbuild:wrong").decode()
        self.assertEqual(client.get("/", headers={"Authorization": f"Basic {bad}"}).status_code, 401)


if __name__ == "__main__":
    unittest.main()
