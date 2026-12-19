"""Write the XML sitemap, CSV/JSON exports and portable interactive dashboard."""

from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from datetime import datetime
from importlib.metadata import distribution
from pathlib import Path
from urllib.parse import urlsplit
from xml.sax.saxutils import escape

from jinja2 import Environment, FileSystemLoader, select_autoescape

from crawler import Crawl

TEMPLATES = Environment(
    loader=FileSystemLoader(Path(__file__).parent / "report"),
    autoescape=select_autoescape(["html"]),
)
DASHBOARD = "site_link_graph_dashboard.html"
THRESHOLDS = {"global": 100, "semiglobal": 60}
VIEWS = {
    "site_link_graph_clusters.html": "sections",
    "site_link_graph_template_global.html": "global",
    "site_link_graph_template_semiglobal.html": "semi",
    "site_link_graph_all_top400.html": "all",
    "site_link_graph_context_top400.html": "context",
    "broken_links_report.html": "broken",
    "sitemap_comparison.html": "comparison",
}


def output_folder(url, output=None):
    if output and (not output.exists() or not any(output.iterdir())):
        return output
    # Never mix results from different runs or overwrite an earlier sitemap.
    host = urlsplit(url).hostname
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    return (output or Path("reports")) / f"{host[:100]}-{stamp}"


def write_xml(urls, path):
    if not urls:
        return
    entries = []
    for url in sorted(urls):
        loc = escape(url, {"'": "&apos;", '"': "&quot;"})
        entries.append(f"  <url><loc>{loc}</loc></url>\n")
    doc = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "".join(entries)
        + "</urlset>\n"
    ).encode()
    if len(entries) > 50000 or len(doc) > 52428800:
        raise ValueError("Sitemap too large for one XML file. Reduce the page limit.")
    path.write_bytes(doc)


def report_data(result: Crawl, folder: Path):
    refs = defaultdict(set)
    outgoing = Counter()
    for src, dst in result.edges:
        refs[dst].add(src)
        outgoing[src] += 1
    n = max(len(result.visited), 1)
    urls = sorted(result.visited | result.found | result.listed | result.status.keys())
    ids = {url: i for i, url in enumerate(urls)}
    exports = []

    def table(filename, description, header, rows):
        with (folder / filename).open("w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(header)
            writer.writerows(rows)
        exports.append([filename, description])

    def dump(filename, description, data):
        (folder / filename).write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")
        exports.append([filename, description])

    def status(url):
        if url in result.status:
            return result.status[url] or "Request failed"
        return result.skipped.get(url, "Unchecked")

    if result.eligible:
        write_xml(result.eligible, folder / "sitemap.xml")
        exports.append(["sitemap.xml", "Generated XML sitemap"])
    elif result.sitemap_state != "Not recorded":
        result.warnings.add("No eligible pages were verified for XML export.")
    broken = sorted(result.broken, key=lambda u: (-len(refs[u]), u))
    table(
        "broken_links.csv",
        "Failed URLs and all referring pages",
        ["url", "status", "final_url", "referrer"],
        (
            (u, status(u), result.final.get(u, u), ref)
            for u in broken
            for ref in sorted(refs[u]) or [""]
        ),
    )
    comparison = []
    if result.sources:
        found = result.found
        for u in sorted(found | result.listed):
            group = (
                "both"
                if u in found and u in result.listed
                else "links"
                if u in found
                else "sitemap"
            )
            comparison.append((ids[u], group))
    table(
        "sitemap_comparison.csv",
        "Published sitemap and discovered URLs",
        ["url", "discovery", "status", "final_url", "referrers", "in_generated_xml"],
        (
            (
                urls[i],
                group,
                status(urls[i]),
                result.final.get(urls[i], urls[i]),
                len(refs[urls[i]]),
                result.final.get(urls[i], urls[i]) in result.eligible,
            )
            for i, group in comparison
        ),
    )
    nodes = [{"id": u, "in": len(refs[u]), "out": outgoing[u]} for u in sorted(result.visited)]
    edges = sorted(result.edges)
    table(
        "nodes.csv",
        "Pages and link counts",
        ["url", "in_degree", "out_degree"],
        ((node["id"], node["in"], node["out"]) for node in nodes),
    )
    table("edges.csv", "All internal links", ["source", "target"], edges)
    dump(
        "graph.json",
        "Full link graph",
        {"nodes": nodes, "edges": [{"source": s, "target": t} for s, t in edges]},
    )
    dump(
        "url_status.json",
        "HTTP status, redirects and skipped URLs",
        {"status": result.status, "final": result.final, "skipped": result.skipped},
    )
    repeated = {}
    for name, percent in THRESHOLDS.items():
        targets = sorted(
            (u for u in refs if len(refs[u]) >= 2 and 100 * len(refs[u]) >= percent * n),
            key=lambda u: (-len(refs[u]), u),
        )
        repeated[name] = [ids[u] for u in targets]
        table(
            f"template_{name}_targets.csv",
            f"Targets linked from at least {percent}% of pages",
            ["target", "linked_from_pages", "ratio"],
            ((u, len(refs[u]), len(refs[u]) / n) for u in targets),
        )
    # Keep the map clean even when a few pages omit the site's usual navigation.
    frequent_ids = set(repeated["semiglobal"])
    context = [(s, t) for s, t in edges if ids[t] not in frequent_ids or (s, t) in result.content]
    table("edges_context.csv", "Contextual links", ["source", "target"], context)

    return dict(
        start=result.start,
        domain=urlsplit(result.start).netloc,
        urls=urls,
        visited=[ids[u] for u in sorted(result.visited)],
        edges=[(ids[s], ids[t]) for s, t in edges],
        context=[(ids[s], ids[t]) for s, t in context],
        repeated=repeated,
        thresholds=THRESHOLDS,
        status=[status(u) for u in urls],
        final={ids[u]: v for u, v in result.final.items() if u != v},
        broken=[ids[u] for u in broken],
        comparison=comparison,
        state=result.sitemap_state,
        sources=sorted(result.sources),
        warnings=sorted(result.warnings),
        count=len(result.eligible),
        exports=exports,
    )


def write_reports(result: Crawl, folder: Path, *, web=False, demo=False):
    folder.mkdir(parents=True, exist_ok=True)
    data = report_data(result, folder)
    template = TEMPLATES.get_template("dashboard.html")
    # PyVis bundles vis-network. Inline it to keep the graph usable offline.
    vis = (
        distribution("pyvis")
        .locate_file("pyvis/templates/lib/vis-9.1.2/vis-network.min.js")
        .read_text(encoding="utf-8")
    )
    # The upstream header carries the vis-network copyright holders.
    permission = (Path(__file__).parent / "LICENSE").read_text(encoding="utf-8").split("\n\n", 2)[2]
    vis = f"/* vis-network · MIT License\n{permission}*/\n{vis}"
    html = template.render(
        data=data, vis=vis, web=web, demo=demo, date=datetime.now().strftime("%b %d, %Y")
    )
    (folder / DASHBOARD).write_text(html, encoding="utf-8")
    for name, view in VIEWS.items():
        href = f"{DASHBOARD}#{view}"
        (folder / name).write_text(
            f'<!doctype html><meta charset="utf-8"><title>CrawlNoder</title>'
            f'<meta http-equiv="refresh" content="0; url={href}">'
            f'<a href="{href}">Open report</a>',
            encoding="utf-8",
        )
    return folder / DASHBOARD
