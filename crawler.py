"""Crawl HTML links and compare them with a site's published XML sitemaps."""

from __future__ import annotations

import gzip
import re
import time
import zlib
from collections import deque
from dataclasses import dataclass, field
from io import BytesIO
from urllib.parse import urljoin, urlsplit, urlunsplit
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup
from lxml import etree

AGENT = "CrawlNoder/1.0"
MAX_BYTES = 8 * 1024 * 1024
SITEMAPS = ("/sitemap.xml", "/sitemap_index.xml", "/sitemap-index.xml", "/wp-sitemap.xml")
ASSETS = (
    ".jpg",
    ".jpeg",
    ".png",
    ".gif",
    ".webp",
    ".svg",
    ".ico",
    ".pdf",
    ".zip",
    ".mp4",
    ".mp3",
    ".css",
    ".js",
    ".woff",
    ".woff2",
)
TEMPLATE = re.compile(r"menu|nav|header|footer|sidebar|breadcrumb", re.I)


@dataclass
class CrawlConfig:
    start_url: str
    max_pages: int = 2500
    max_depth: int = 7
    delay: float = 0.15
    use_sitemaps: bool = True
    keep_query: bool = False
    include_subdomains: bool = False
    timeout: int = 15


@dataclass
class Crawl:
    start: str
    visited: set[str] = field(default_factory=set)
    edges: set[tuple[str, str]] = field(default_factory=set)
    content: set[tuple[str, str]] = field(default_factory=set)
    status: dict[str, int | None] = field(default_factory=dict)
    final: dict[str, str] = field(default_factory=dict)
    skipped: dict[str, str] = field(default_factory=dict)
    listed: set[str] = field(default_factory=set)
    sources: set[str] = field(default_factory=set)
    eligible: set[str] = field(default_factory=set)
    warnings: set[str] = field(default_factory=set)
    sitemap_state: str = "Not found"

    @property
    def found(self):
        # Sitemap seeds alone never count as a link.
        return {self.start} | {dst for _, dst in self.edges}

    @property
    def broken(self):
        return {u for u, code in self.status.items() if code is None or code >= 400}


def clean_url(value: str, base: str = "", keep_query: bool = True) -> str:
    """Return an absolute, encoded HTTP URL. Preserve meaningful trailing slashes."""
    try:
        value = value.strip()
        if not value or value.startswith("#") or "\\" in value:
            return ""
        parsed = urlsplit(urljoin(base, value))
        if (
            parsed.scheme not in ("http", "https")
            or not parsed.hostname
            or parsed.username is not None
        ):
            return ""
        host = parsed.hostname.rstrip(".").encode("idna").decode("ascii")
        if not re.fullmatch(r"[a-zA-Z0-9.-]+", host) or ".." in host:
            return ""
        if parsed.port is not None and parsed.port != (443 if parsed.scheme == "https" else 80):
            host += f":{parsed.port}"
        url = urlunsplit(
            (parsed.scheme, host, parsed.path or "/", parsed.query if keep_query else "", "")
        )
        return requests.Request("GET", url).prepare().url or ""
    except (ValueError, requests.RequestException, UnicodeError):
        return ""


def start_url(raw: str) -> str:
    raw = raw.strip()
    url = clean_url(raw if "://" in raw else "https://" + raw)
    if not url or any(ch.isspace() for ch in raw):
        raise ValueError("Enter a domain or an HTTP(S) URL without a username or password.")
    return url


def is_template_link(tag):
    for _ in range(6):
        if tag is None:
            break
        if tag.name in ("nav", "header", "footer", "aside"):
            return True
        if TEMPLATE.search(tag.get("id", "") + " " + " ".join(tag.get("class", []))):
            return True
        tag = tag.parent
    return False


def parse_sitemap_xml(data: bytes) -> tuple[str, list[str]]:
    if data.startswith(b"\x1f\x8b"):
        with gzip.GzipFile(fileobj=BytesIO(data)) as stream:
            data = stream.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("Sitemap exceeds the size limit")
    root = etree.fromstring(data, etree.XMLParser(resolve_entities=False, no_network=True))
    kind = etree.QName(root).localname
    if kind not in ("urlset", "sitemapindex"):
        raise ValueError("Not a sitemap")
    item = "url" if kind == "urlset" else "sitemap"
    locs = [
        node.text.strip()
        for node in root.findall(f"{{*}}{item}/{{*}}loc")
        if node.text and node.text.strip()
    ]
    if not locs:
        raise ValueError("Empty sitemap")
    return kind, locs


class Skipped(Exception):
    """A URL could not be inspected under the current crawl policy."""


class Crawler:
    def __init__(self, cfg: CrawlConfig):
        self.cfg = cfg
        self.result = Crawl(clean_url(start_url(cfg.start_url), keep_query=cfg.keep_query))
        self.session = requests.Session()
        self.session.trust_env = False  # Avoid sending local .netrc credentials.
        self.session.headers["User-Agent"] = AGENT
        self.robots = {}
        self.last_request = 0.0

    def in_scope(self, url):
        if not url:
            return False
        root, target = urlsplit(self.result.start), urlsplit(url)
        host, other = root.hostname, target.hostname
        if target.port != root.port:
            return False
        if other == host or other == "www." + host or host == "www." + other:
            return True
        return self.cfg.include_subdomains and other.endswith("." + host.removeprefix("www."))

    def page_url(self, raw, base):
        url = clean_url(raw, base, self.cfg.keep_query)
        if not self.in_scope(url) or urlsplit(url).path.lower().endswith(ASSETS):
            return ""
        return url

    def request(self, url, method="GET", *, robots=False):
        """Handle redirects ourselves so every hop stays in scope."""
        for _ in range(8):
            if not self.in_scope(url):
                raise Skipped("Redirect outside crawl scope")
            delay = self.cfg.delay
            if not robots:
                rules = self.rules(url)
                if not rules.can_fetch(AGENT, url):
                    raise Skipped("Blocked by robots.txt")
                delay = max(delay, rules.crawl_delay(AGENT) or 0)
            time.sleep(max(0, self.last_request + delay - time.monotonic()))
            self.last_request = time.monotonic()
            with self.session.request(
                method, url, stream=True, timeout=self.cfg.timeout, allow_redirects=False
            ) as response:
                if response.is_redirect:
                    url = clean_url(response.headers["Location"], url)
                    continue
                data = bytearray()
                if method == "GET" and response.status_code == 200:
                    for chunk in response.iter_content(65536):
                        data.extend(chunk)
                        if len(data) > MAX_BYTES:
                            raise Skipped("Response exceeds 8 MiB")
                return response.status_code, url, response.headers, bytes(data)
        raise requests.TooManyRedirects("Too many redirects")

    def rules(self, url):
        parsed = urlsplit(url)
        origin = f"{parsed.scheme}://{parsed.netloc}"
        if origin not in self.robots:
            rules = RobotFileParser()
            try:
                code, _, _, body = self.request(origin + "/robots.txt", robots=True)
                if code >= 500 or code == 429:
                    raise Skipped("robots.txt unavailable")
                rules.parse(body.decode("utf-8-sig", errors="replace").splitlines())
            except (requests.RequestException, Skipped) as exc:
                rules.disallow_all = True
                self.result.warnings.add(
                    f"Could not read robots.txt for {origin}. Crawling paused for this host."
                )
                self.robots[origin] = rules
                raise Skipped("Could not read robots.txt") from exc
            self.robots[origin] = rules
        return self.robots[origin]

    def discover_sitemaps(self):
        result = self.result
        if not self.cfg.use_sitemaps:
            result.sitemap_state = "Disabled"
            return
        declared = self.rules(result.start).site_maps() or []
        queue = deque((clean_url(u, result.start), True) for u in declared)
        queue.extend((urljoin(result.start, path), False) for path in SITEMAPS)
        seen = set()
        partial = False
        while queue and len(seen) < 100:
            url, expected = queue.popleft()
            if url in seen:
                continue
            seen.add(url)
            if not self.in_scope(url):
                partial |= expected
                continue
            yield f"Checking sitemap · {url}"
            try:
                code, final, _, data = self.request(url)
                if code != 200:
                    partial |= expected or code not in (404, 410)
                    continue
                kind, locs = parse_sitemap_xml(data)
            except (
                requests.RequestException,
                Skipped,
                ValueError,
                etree.XMLSyntaxError,
                OSError,
                EOFError,
                zlib.error,
            ):
                partial |= expected or url.endswith("/sitemap.xml")
                continue
            if kind == "sitemapindex":
                queue.extend((clean_url(loc, final), True) for loc in locs)
            else:
                result.sources.add(final)
                for loc in locs:
                    page = self.page_url(loc, final)
                    if page:
                        result.listed.add(page)
        if queue or partial:
            result.warnings.add(
                "Some sitemap files could not be read. The comparison may be incomplete."
            )
            result.sitemap_state = "Partial" if result.sources else "Unavailable"
        elif result.sources:
            result.sitemap_state = "Read"

    def inspect(self, url, *, check_only=False):
        result = self.result
        try:
            if check_only:
                try:
                    response = self.request(url, "HEAD")
                except requests.RequestException:
                    response = None
                if not response or response[0] in (405, 501):
                    response = self.request(url)
            else:
                response = self.request(url)
            code, final, headers, body = response
        except Skipped as exc:
            result.skipped[url] = str(exc)
            return None
        except requests.RequestException:
            result.status[url] = None
            result.final[url] = url
            return None
        result.status[url], result.final[url] = code, final
        if check_only or code != 200:
            return None
        if headers.get("Content-Type", "").split(";")[0].strip().lower() not in (
            "text/html",
            "application/xhtml+xml",
        ):
            return None
        return final, headers, BeautifulSoup(body, "lxml")

    def links(self, page):
        final, headers, soup = page
        base_tag = soup.find("base", href=True)
        base = (clean_url(base_tag["href"], final) if base_tag else "") or final
        directives = [headers.get("X-Robots-Tag", "")]
        directives.extend(
            tag.get("content", "")
            for tag in soup.find_all("meta")
            if tag.get("name", "").lower() in ("robots", "googlebot")
        )
        canonical = soup.find("link", rel=re.compile(r"^canonical$", re.I), href=True)
        preferred = clean_url(canonical["href"], base) if canonical else final
        if (
            urlsplit(final)[:2] == urlsplit(self.result.start)[:2]
            and preferred == final
            and len(final) < 2048
            and (self.cfg.keep_query or not urlsplit(final).query)
            and not re.search(r"\b(noindex|none)\b", ",".join(directives), re.I)
        ):
            self.result.eligible.add(final)
        for tag in soup.find_all("a", href=True):
            url = self.page_url(tag["href"], base)
            if url:
                yield url, is_template_link(tag)

    def run(self):
        """Yield progress while prioritizing links from the start page over XML seeds."""
        result = self.result
        try:
            yield f"Opening {result.start}"
            first = self.inspect(result.start)
            if not first:
                code = result.status.get(result.start)
                reason = (
                    result.skipped.get(result.start)
                    or ("response was not HTML" if code == 200 else code)
                    or "connection failed"
                )
                raise ValueError(
                    f"Could not load the starting HTML page ({reason}). Check the URL and try again."
                )
            result.start = first[0]
            result.status[result.start] = 200
            result.final[result.start] = result.start
            if self.cfg.use_sitemaps:
                yield "Reading published sitemaps"
            yield from self.discover_sitemaps()
            queue = deque([(result.start, 0)])
            queued = {result.start}
            for phase in ("links", "sitemap"):
                if phase == "sitemap":
                    queue.extend((u, 0) for u in sorted(result.listed - result.visited))
                    queued.update(result.listed)
                while queue and len(result.visited) < self.cfg.max_pages:
                    url, depth = queue.popleft()
                    result.visited.add(url)
                    yield f"Page {len(result.visited)} · {url}"
                    page = first if url == result.start else self.inspect(url)
                    if not page:
                        continue
                    for target, template in self.links(page):
                        result.edges.add((url, target))
                        if not template:
                            result.content.add((url, target))
                        if target not in queued and depth < self.cfg.max_depth:
                            queued.add(target)
                            queue.append((target, depth + 1))
            remaining = (result.found | result.listed) - result.visited
            if remaining:
                result.warnings.add(
                    f"Page or depth limit reached. {len(remaining):,} URLs were not crawled."
                )
            # Only status-check link targets outside the traversal budget.
            pending = sorted(result.found - result.visited)
            for url in pending[: self.cfg.max_pages]:
                yield f"Checking link · {url}"
                self.inspect(url, check_only=True)
            if len(pending) > self.cfg.max_pages:
                result.warnings.add("Some links were beyond the status check limit.")
            if result.skipped:
                result.warnings.add(
                    f"{len(result.skipped):,} URLs skipped. See url_status.json for reasons."
                )
            if result.broken:
                result.warnings.add(
                    "Failed pages may contain more links. Review the broken link report."
                )
        finally:
            self.session.close()
