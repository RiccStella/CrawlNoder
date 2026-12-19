"""An offline site for trying the real crawler without network access."""

from urllib.parse import urlsplit

from crawler import CrawlConfig, Crawler


class DemoCrawler(Crawler):
    def __init__(self):
        super().__init__(CrawlConfig("https://fieldguide.example/"))
        groups = {
            "trails": "ridge-loop harbor-walk pine-valley lakeside west-fork glade mist-falls lookout river-bend",
            "guides": "hiking camping first-aid navigation weather wildlife trail-running day-trips",
            "gear": "daypacks hiking-boots tents sleeping-bags stoves rainwear layering",
            "journal": "wildflowers dark-skies winter-hikes spring-thaw desert-notes shorebirds seasons",
            "places": "cascades olympic yosemite big-sur redwoods tahoe",
        }
        nav = ["/", *("/" + s for s in groups), "/about"]
        self.pages = {
            "/": nav[1:],
            "/about": ["/", "/contact"],
            "/contact": ["/about"],
            "/archive": [],
        }
        for section, items in groups.items():
            parent = "/" + section
            paths = [parent + "/" + s for s in items.split()]
            self.pages[parent] = paths
            for i, path in enumerate(paths):
                self.pages[path] = [parent, paths[(i + 1) % len(paths)]]
        self.pages["/guides/hiking"].extend(["/trails", "/gear/daypacks", "/trails/old-route"])
        self.pages["/trails/ridge-loop"].extend(["/guides/weather", "/trails/old-route"])
        self.pages["/journal"].extend(["/places", "/guides"])
        self.pages["/places"].append("/trails")
        self.pages["/gear"].append("/guides")
        self.pages["/gear/tents"].append("/gear/retired")
        self.nav = "".join(f'<a href="{s}">Link</a>' for s in nav)

    def request(self, url, method="GET", *, robots=False):
        path = urlsplit(url).path
        if path == "/robots.txt":
            return 200, url, {}, b"User-agent: *\nAllow: /"
        if path == "/sitemap.xml":
            locs = "".join(
                f"<url><loc>{urljoin_path}</loc></url>"
                for urljoin_path in (
                    self.result.start.rstrip("/") + s
                    for s in self.pages
                    if s not in ("/journal/seasons", "/trails/lookout", "/contact")
                )
            )
            return 200, url, {}, f"<urlset>{locs}</urlset>".encode()
        if path not in self.pages:
            return (410 if path == "/gear/retired" else 404), url, {}, b""
        links = "".join(f'<a href="{s}">Link</a>' for s in self.pages[path])
        return (
            200,
            url,
            {"Content-Type": "text/html"},
            f"<nav>{self.nav}</nav><main>{links}</main>".encode(),
        )
