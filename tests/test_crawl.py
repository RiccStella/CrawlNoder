"""Integration checks using a temporary website on the local loopback interface."""

import csv
import gzip
import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree

from crawler import Crawl, CrawlConfig, Crawler, clean_url, parse_sitemap_xml, start_url
from demo import DemoCrawler
from local_app import app, reports
from reports import DASHBOARD, report_data, write_reports


class Site(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        self.server.requests.append((self.command, self.path))
        base = f"http://127.0.0.1:{self.server.server_port}"
        paths = {
            "/robots.txt": f"User-agent: *\nDisallow: /private\nSitemap: {base}/index.xml",
            "/index.xml": f'<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><sitemap><loc>{base}/pages.xml</loc></sitemap></sitemapindex>',
            "/pages.xml": f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>{base}/</loc></url><url><loc>{base}/orphan</loc></url><url><loc>{base}/gone</loc></url></urlset>',
            "/": """<nav><a href="/about#top">About</a></nav>
                <a href="/gone">Broken</a><a href="/about">Duplicate</a>
                <a href="/old">Old</a><a href="/private">Private</a>
                <a href="/hidden">Hidden</a><a href="/header">Header</a>
                <a href="/copy">Copy</a><a href="/external">External redirect</a>
                <a href="/item?a=1&amp;b=2">Query</a>
                <a href="https://unrelated.example/">Offsite</a>""",
            "/about": '<a href="/gone">Broken</a><a href="/deeper">Next</a>',
            "/deeper": "Leaf",
            "/item?a=1&b=2": "Item",
            "/item": "Item",
            "/new/": '<a href="child">Relative</a>',
            "/new/child": "Child",
            "/hidden": '<meta name="robots" content="follow,NOINDEX">',
            "/copy": '<link rel="canonical" href="/about">',
            "/header": "Noindex",
            "/orphan": "Only in sitemap",
            "/no-map": '<a href="/about">Follow</a>',
        }
        code = 200 if self.path in paths else 404
        if self.path in ("/old", "/external"):
            code = 301
        if self.path == "/gone" and self.command == "HEAD":
            code = 405
        self.send_response(code)
        if code == 301:
            self.send_header(
                "Location", "/new/" if self.path == "/old" else "https://outside.example/"
            )
        if self.path == "/header":
            self.send_header("X-Robots-Tag", "noindex")
        self.send_header(
            "Content-Type", "application/xml" if self.path.endswith("xml") else "text/html"
        )
        self.end_headers()
        if self.command == "GET":
            self.wfile.write(paths.get(self.path, "").encode())


class CrawlTests(unittest.TestCase):
    def setUp(self):
        self.site = ThreadingHTTPServer(("127.0.0.1", 0), Site)
        self.site.requests = []
        self.base = f"http://127.0.0.1:{self.site.server_port}"
        threading.Thread(
            target=self.site.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True
        ).start()
        self.addCleanup(self.site.server_close)
        self.addCleanup(self.site.shutdown)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)

    def run_site(self, **options):
        crawler = Crawler(CrawlConfig(self.base, delay=0, **options))
        list(crawler.run())
        return crawler.result

    def test_sitemap_and_broken_links(self):
        result = self.run_site(keep_query=True)
        self.assertEqual(result.listed - result.found, {self.base + "/orphan"})
        self.assertIn(self.base + "/about", result.found - result.listed)
        self.assertEqual(result.broken, {self.base + "/gone"})
        self.assertIn(self.base + "/external", result.skipped)
        self.assertNotIn(("GET", "/private"), self.site.requests)
        self.assertIn((self.base + "/old", self.base + "/new/child"), result.edges)
        path = write_reports(result, self.folder)
        self.assertIn("vis-network", path.read_text())
        self.assertNotIn("<script src=", path.read_text())
        xml = self.folder / "sitemap.xml"
        expected = {
            self.base + s
            for s in ["/", "/about", "/new/", "/new/child", "/item?a=1&b=2", "/orphan", "/deeper"]
        }
        self.assertEqual(
            {
                e.text
                for e in ElementTree.parse(xml).findall(
                    ".//{http://www.sitemaps.org/schemas/sitemap/0.9}loc"
                )
            },
            expected,
        )
        self.assertIn("&amp;", xml.read_text())
        with (self.folder / "broken_links.csv").open() as f:
            rows = list(csv.DictReader(f))
        self.assertEqual({row["referrer"] for row in rows}, {self.base + "/", self.base + "/about"})
        self.assertTrue(all(row["status"] == "404" for row in rows))
        with (self.folder / "sitemap_comparison.csv").open() as f:
            groups = {row["url"]: row["discovery"] for row in csv.DictReader(f)}
        self.assertEqual(groups[self.base + "/gone"], "both")
        self.assertEqual(groups[self.base + "/orphan"], "sitemap")
        self.assertEqual(groups[self.base + "/deeper"], "links")

    def test_links_only_and_limits(self):
        r = self.run_site(use_sitemaps=False, max_depth=0)
        self.assertEqual(r.visited, {self.base + "/"})
        self.assertEqual(r.eligible, {self.base + "/"})
        self.assertEqual(r.sitemap_state, "Disabled")
        self.assertFalse(any(url.endswith(".xml") for _, url in self.site.requests))
        self.assertIn(("HEAD", "/gone"), self.site.requests)
        self.assertIn(("GET", "/gone"), self.site.requests)
        self.assertIn(self.base + "/gone", r.broken)
        self.assertTrue(r.warnings)

    def test_page_order(self):
        r = self.run_site(max_pages=2)
        self.assertEqual(r.visited, {self.base + "/", self.base + "/about"})
        self.assertNotIn(self.base + "/orphan", r.eligible)

    def test_browser(self):
        client = app.test_client()
        base = "http://127.0.0.1:8234"
        self.assertEqual(client.get("/", base_url="http://external.example").status_code, 400)
        self.assertEqual(client.post("/crawl", base_url=base, json={}).status_code, 403)
        with (
            patch("local_app.output_folder", return_value=self.folder),
            patch("crawler.time.sleep"),
        ):
            response = client.post(
                "/crawl", base_url=base, json={"site": self.base}, headers={"Origin": base}
            )
            last = json.loads(response.data.splitlines()[-1])
        path = last["path"]
        self.assertTrue(path.endswith(DASHBOARD))
        for name in (DASHBOARD, "sitemap.xml"):
            with client.get(path.replace(DASHBOARD, name), base_url=base) as download:
                self.assertEqual(download.status_code, 200)
        self.assertEqual(
            client.get(path.replace(DASHBOARD, "LICENSE"), base_url=base).status_code, 404
        )
        reports.pop(self.folder.name)


class OfflineTests(unittest.TestCase):
    def test_repeated_links_and_context(self):
        pages = [f"https://example.org/{i}" for i in range(10)]
        result = Crawl(pages[0], visited=set(pages), eligible=set(pages))
        # Destinations linked from 100%, 90%, exactly 60% and 50% of the site.
        for target, count in zip(pages[:4], (10, 9, 6, 5), strict=True):
            result.edges.update((src, target) for src in pages[:count])
        result.content = {(pages[1], pages[0]), (pages[2], pages[2])}
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            data = report_data(result, folder)
            self.assertEqual(data["repeated"]["global"], [0])
            self.assertEqual(data["repeated"]["semiglobal"], [0, 1, 2])
            self.assertEqual(set(data["context"]), {(1, 0), (2, 2)} | {(i, 3) for i in range(5)})
            self.assertEqual(data["count"], 10)
            for name, expected in (("global", [10]), ("semiglobal", [10, 9, 6])):
                with (folder / f"template_{name}_targets.csv").open() as f:
                    self.assertEqual(
                        [int(row["linked_from_pages"]) for row in csv.DictReader(f)], expected
                    )

    def test_domains(self):
        self.assertEqual(start_url("Example.org"), "https://example.org/")
        self.assertEqual(
            start_url("https://shop.example.co.uk:443/a/#note"), "https://shop.example.co.uk/a/"
        )
        self.assertEqual(
            clean_url("../more", "https://example.org/docs/"), "https://example.org/more"
        )
        for invalid in ("", "file:///tmp", "bad url", "https://user:pass@example.org"):
            with self.assertRaises(ValueError):
                start_url(invalid)
        c = Crawler(CrawlConfig("www.example.co.uk", include_subdomains=True))
        self.assertFalse(c.in_scope("https://other.co.uk/"))
        self.assertTrue(c.in_scope("https://blog.example.co.uk/"))
        self.assertEqual(
            c.page_url("https://blog.example.co.uk/b", ""), "https://blog.example.co.uk/b"
        )
        c.session.close()

    def test_no_sitemap(self):
        crawler = DemoCrawler()
        get = crawler.request

        def missing(url, *args, **kwargs):
            if url.endswith(".xml"):
                return 404, url, {}, b""
            return get(url, *args, **kwargs)

        with patch.object(crawler, "request", missing):
            list(crawler.run())
        self.assertEqual(crawler.result.sitemap_state, "Not found")
        self.assertGreater(len(crawler.result.eligible), 1)
        self.assertFalse(crawler.result.sources)

    def test_all_referrers_and_no_empty_sitemap(self):
        root = "https://example.org/"
        result = Crawl(root)
        result.visited = {root + str(i) for i in range(15)}
        result.edges = {(src, root + "missing") for src in result.visited}
        result.status[root + "missing"] = 404
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            report = write_reports(result, folder)
            with (folder / "broken_links.csv").open() as f:
                rows = list(csv.DictReader(f))
            self.assertEqual({row["referrer"] for row in rows}, result.visited)
            self.assertFalse((folder / "sitemap.xml").exists())
            self.assertNotIn('href="sitemap.xml"', report.read_text())

    def test_unreadable_sitemap(self):
        crawler = DemoCrawler()
        get = crawler.request

        def malformed(url, *args, **kwargs):
            if url.endswith("sitemap.xml"):
                return 200, url, {}, b"<not-valid"
            return get(url, *args, **kwargs)

        with patch.object(crawler, "request", malformed):
            list(crawler.run())
        self.assertEqual(crawler.result.sitemap_state, "Unavailable")
        self.assertFalse(crawler.result.sources)
        self.assertTrue(crawler.result.eligible)

    def test_gzip_and_empty_xml(self):
        raw = b"<urlset><url><loc>https://example.org/</loc></url></urlset>"
        self.assertEqual(
            parse_sitemap_xml(gzip.compress(raw)), ("urlset", ["https://example.org/"])
        )
        with self.assertRaises(ValueError):
            parse_sitemap_xml(b"<html></html>")
