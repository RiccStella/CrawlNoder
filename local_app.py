"""A loopback-only browser UI. No cloud account, deployment or hosted API."""

import json
import webbrowser
from threading import BoundedSemaphore

from flask import (
    Flask,
    Response,
    abort,
    render_template,
    request,
    send_from_directory,
)
from werkzeug.serving import make_server

from crawler import CrawlConfig, Crawler
from demo import DemoCrawler
from reports import output_folder, write_reports

app = Flask(__name__, template_folder="report", static_folder=None)
app.config.update(TRUSTED_HOSTS=["127.0.0.1"], MAX_CONTENT_LENGTH=8192)
active = BoundedSemaphore()
reports = {}


@app.after_request
def local_only(response):
    response.headers.update(
        {
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "DENY",
            "Referrer-Policy": "no-referrer",
        }
    )
    return response


@app.get("/")
def index():
    return render_template("start.html")


@app.get("/reports/<name>/<filename>")
def report(name, filename):
    if name not in reports or filename not in reports[name][1]:
        abort(404)
    return send_from_directory(
        reports[name][0], filename, as_attachment=not filename.endswith(".html")
    )


@app.post("/crawl")
def crawl():
    # No CORS, no cross-site forms, and no arbitrary output paths.
    if request.headers.get("Origin") != request.host_url.rstrip("/") or not request.is_json:
        abort(403)
    settings = request.get_json()
    if not isinstance(settings, dict):
        abort(400)
    try:
        count, depth = int(settings.get("pages", 2500)), int(settings.get("depth", 7))
        if not 1 <= count <= 50000 or not 0 <= depth <= 100:
            raise ValueError("Use 1–50000 pages and a depth between 0 and 100.")
        if settings.get("demo"):
            crawler = DemoCrawler()
        else:
            crawler = Crawler(
                CrawlConfig(
                    str(settings.get("site", "")),
                    max_pages=count,
                    max_depth=depth,
                    use_sitemaps=not settings.get("linksOnly"),
                    keep_query=bool(settings.get("query")),
                    include_subdomains=bool(settings.get("subdomains")),
                )
            )
    except (TypeError, ValueError, OverflowError) as exc:
        return {"error": str(exc)}, 400

    def stream():
        if not active.acquire(blocking=False):
            crawler.session.close()
            yield (
                json.dumps({"error": "A crawl is already running. Please wait for it to finish."})
                + "\n"
            )
            return
        try:
            for message in crawler.run():
                yield json.dumps({"message": message, "count": len(crawler.result.visited)}) + "\n"
            folder = output_folder(crawler.result.start).resolve()
            path = write_reports(crawler.result, folder, web=True, demo=bool(settings.get("demo")))
            reports[folder.name] = (folder, {p.name for p in folder.iterdir() if p.is_file()})
            yield json.dumps({"path": f"/reports/{folder.name}/{path.name}"}) + "\n"
        except (OSError, ValueError) as exc:
            yield json.dumps({"error": str(exc)}) + "\n"
        finally:
            active.release()

    return Response(stream(), mimetype="application/x-ndjson")


def serve():
    with make_server("127.0.0.1", 0, app, threaded=True) as server:
        address = f"http://127.0.0.1:{server.server_port}"
        print(f"Open {address} · Press Ctrl+C to stop.", flush=True)
        webbrowser.open(address)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
