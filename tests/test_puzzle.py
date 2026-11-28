"""Тесты конструктора Hyrdon Puzzle (генератор и проекты)."""

import base64
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "puzzle"))

import generator as gen  # noqa: E402


class TypesTest(unittest.TestCase):
    def test_every_type_has_description(self):
        for key, spec in gen.TYPES.items():
            with self.subTest(type=key):
                for field in ("group", "name", "what", "how", "example"):
                    self.assertTrue(str(spec[field]).strip(), "{0}: пустое поле {1}".format(key, field))
                self.assertGreaterEqual(len(spec["what"]), 20, key + ": слишком короткое описание")
                self.assertGreaterEqual(len(spec["how"]), 30, key + ": нет объяснения настроек")

    def test_summary_and_html_for_default_pieces(self):
        for key in gen.TYPES:
            piece = gen.make_piece(key)
            self.assertTrue(gen.summary(piece))
            html = gen.TYPES[key]["html"](piece)
            self.assertIsInstance(html, str)
            self.assertTrue(html.startswith("<"), key)

    def test_describe_contains_settings(self):
        text = gen.describe("quiz")
        self.assertIn("Вопрос", text["title"])
        self.assertIn("верного", text["settings"])

    def test_button_fields_follow_action(self):
        alert = gen.make_piece("button", action="alert")
        link = gen.make_piece("button", action="link")
        self.assertIn("message", [f["key"] for f in gen.fields_for(alert)])
        self.assertNotIn("message", [f["key"] for f in gen.fields_for(link)])
        self.assertIn("href", [f["key"] for f in gen.fields_for(link)])


class ExportTest(unittest.TestCase):
    def setUp(self):
        self.project = gen.template_landing()

    def test_html_is_self_contained(self):
        html = gen.build_html(self.project)
        self.assertTrue(html.startswith("<!DOCTYPE html>"))
        self.assertIn("Соберите своё приложение", html)
        self.assertIn("appRuntime", html)
        self.assertNotIn("<iframe", html)
        self.assertNotIn("http://", html.split("<body>")[0].replace('xmlns="http://', ""))

    def test_html_escapes_text(self):
        project = gen.new_project()
        project["pieces"] = [gen.make_piece("text", content="<script>alert(1)</script>")]
        html = gen.build_html(project)
        self.assertNotIn("<script>alert(1)</script>", html)
        self.assertIn("&lt;script&gt;", html)

    def test_hyd_decodes_to_html(self):
        hyd = gen.build_hyd(self.project)
        line = next(row for row in hyd.splitlines() if row.startswith("const PAGE"))
        encoded = line.split('"')[1]
        decoded = base64.b64decode(encoded).decode("utf-8")
        self.assertEqual(decoded, gen.build_html(self.project))
        self.assertIn('write_file("app.html", PAGE)', hyd)

    def test_empty_project_message(self):
        project = gen.new_project()
        project["pieces"] = []
        self.assertIn("пока пустое", gen.build_html(project))


class ProjectTest(unittest.TestCase):
    def test_round_trip(self):
        project = gen.template_quiz()
        restored = gen.project_from_json(gen.project_to_json(project))
        self.assertEqual(restored["name"], project["name"])
        self.assertEqual(restored["theme"], project["theme"])
        self.assertEqual(len(restored["pieces"]), len(project["pieces"]))
        self.assertEqual(restored["pieces"][2]["question"], project["pieces"][2]["question"])

    def test_rejects_foreign_json(self):
        with self.assertRaises(ValueError):
            gen.project_from_json(json.dumps({"hello": 1}))

    def test_unknown_pieces_are_skipped(self):
        data = {"name": "X", "pieces": [{"type": "no-such-piece"}, {"type": "text"}]}
        project = gen.project_from_json(json.dumps(data))
        self.assertEqual(len(project["pieces"]), 1)
        self.assertEqual(project["pieces"][0]["type"], "text")

    def test_templates_build(self):
        for key, spec in gen.TEMPLATES.items():
            with self.subTest(template=key):
                project = spec["build"]()
                self.assertTrue(project["pieces"])
                self.assertIn(project["theme"], gen.THEMES)
                self.assertEqual(len(gen.build_html(project)) > 500, True)

    def test_slug(self):
        self.assertEqual(gen.slug("Моё приложение"), "moe-prilozhenie")
        self.assertEqual(gen.slug(""), "hyrdon-app")


PICTURE = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)


class _PictureHandler(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        self.send_response(200)
        self.send_header("Content-Type", "image/png")
        self.send_header("Content-Length", str(len(PICTURE)))
        self.end_headers()
        self.wfile.write(PICTURE)

    def log_message(self, *args):
        pass


class DownloadTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), _PictureHandler)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def test_fetch_bytes_needs_http(self):
        for bad in ("", "ftp://example.com/a.png", "C:\\pic.png"):
            with self.subTest(url=bad):
                with self.assertRaises(ValueError):
                    gen.fetch_bytes(bad)

    def test_download_writes_bytes(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "pic.png")
            size = gen.download("http://127.0.0.1:{0}/pic.png".format(self.port), path)
            self.assertEqual(size, len(PICTURE))
            with open(path, "rb") as handle:
                self.assertEqual(handle.read(), PICTURE)

    def test_data_uri_keeps_mime_type(self):
        uri = gen.data_uri("http://127.0.0.1:{0}/pic.png".format(self.port))
        self.assertTrue(uri.startswith("data:image/png;base64,"))
        self.assertEqual(base64.b64decode(uri.split(",", 1)[1]), PICTURE)

    def test_data_uri_accepts_custom_fetcher(self):
        uri = gen.data_uri("https://example.com/x.png",
                           fetcher=lambda url: (PICTURE, "image/png"))
        self.assertTrue(uri.startswith("data:image/png;base64,"))

    def test_build_embeds_pictures(self):
        project = gen.new_project("С картинкой")
        project["pieces"] = [gen.make_piece("image", src="https://example.com/a.png", alt="A")]
        plain = gen.build_html(project)
        self.assertIn("https://example.com/a.png", plain)
        embedded = gen.build_html(project, embed_images=True,
                                  fetcher=lambda url: (PICTURE, "image/png"))
        self.assertIn("data:image/png;base64,", embedded)
        self.assertNotIn('src="https://example.com/a.png"', embedded)

    def test_embedded_picture_summary(self):
        piece = gen.make_piece("image", src="data:image/png;base64," + base64.b64encode(PICTURE).decode())
        self.assertIn("встроена", gen.summary(piece))

    def test_large_download_refused(self):
        with self.assertRaises(ValueError):
            gen.fetch_bytes("http://127.0.0.1:{0}/pic.png".format(self.port), limit=4)


class CliTest(unittest.TestCase):
    def setUp(self):
        self.cli = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                "puzzle", "cli.py")
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)

    def _run(self, *args):
        env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
        return subprocess.run([sys.executable, self.cli] + list(args), cwd=self.folder.name,
                              capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=60, env=env)

    def test_new_validate_build_hyrdon(self):
        project = os.path.join(self.folder.name, "p.json")
        self.assertEqual(self._run("new", "notes", "-o", project).returncode, 0)
        self.assertTrue(os.path.exists(project))
        self.assertEqual(self._run("validate", project).returncode, 0)
        html = os.path.join(self.folder.name, "p.html")
        self.assertEqual(self._run("build", project, "-o", html).returncode, 0)
        self.assertGreater(os.path.getsize(html), 500)
        hyd = os.path.join(self.folder.name, "p.hyd")
        self.assertEqual(self._run("hyrdon", project, "-o", hyd).returncode, 0)
        self.assertTrue(os.path.exists(hyd))
        listing = self._run("list")
        self.assertEqual(listing.returncode, 0)
        self.assertIn("Заголовок", listing.stdout)

    def test_validate_reports_missing_file(self):
        result = self._run("validate", os.path.join(self.folder.name, "nope.json"))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("не найден", result.stdout + result.stderr)

    def test_fetch_command(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), _PictureHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        url = "http://127.0.0.1:{0}/pic.png".format(server.server_address[1])
        out = os.path.join(self.folder.name, "down.bin")
        result = self._run("fetch", url, "-o", out)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        with open(out, "rb") as handle:
            self.assertEqual(handle.read(), PICTURE)


class DownloadBlockTest(unittest.TestCase):
    def test_block_is_registered(self):
        self.assertIn("download", gen.TYPES)
        self.assertEqual(gen.purpose("download"), "скачать файл с сайта")
        self.assertIn("Скачать с сайта", gen.describe("download")["title"])

    def test_html_links_to_file(self):
        piece = gen.make_piece("download", src="https://example.com/report.pdf",
                               filename="report.pdf", label="Скачать отчёт",
                               note="PDF, 2 МБ")
        html = gen.TYPES["download"]["html"](piece)
        self.assertIn('href="https://example.com/report.pdf"', html)
        self.assertIn('download="report.pdf"', html)
        self.assertIn("Скачать отчёт", html)
        self.assertIn("PDF, 2 МБ", html)

    def test_html_without_link_is_disabled(self):
        html = gen.TYPES["download"]["html"](gen.make_piece("download"))
        self.assertIn("pz-btn disabled", html)
        self.assertIn("ссылку на файл", html)
        self.assertNotIn("<a ", html)

    def test_labels_are_escaped(self):
        piece = gen.make_piece("download", src="https://example.com/a.zip",
                               label="<b>Скачать</b>", filename='a"b.zip')
        html = gen.TYPES["download"]["html"](piece)
        self.assertIn("&lt;b&gt;Скачать&lt;/b&gt;", html)
        self.assertNotIn('download="a"b.zip"', html)

    def test_summary_uses_label(self):
        piece = gen.make_piece("download", src="https://example.com/a.zip", label="Архив")
        self.assertEqual(gen.summary(piece), "Архив")

    def test_marked_in_export(self):
        project = gen.new_project("Файлы")
        project["pieces"] = [gen.make_piece("download", src="https://example.com/a.zip")]
        html = gen.build_html(project)
        self.assertIn(".pz-download", html)
        self.assertIn('download=""', html)


if __name__ == "__main__":
    unittest.main()
