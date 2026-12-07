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

    def test_missing_book(self):
        self.assertEqual(self.client.get("/b/does-not-exist").status_code, 404)

    def test_preview(self):
        response = self.client.post(
            f"/b/{self.slug}/content/preview",
            json={"text": "# Hello\n\nSome **bold** text."},
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"<strong>", response.data)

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
                "body_font": "Iowan Old Style",
                "heading_font": "Avenir Next",
                "mono_font": "SF Mono",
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
