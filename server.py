"""HTTP server for Buscador Unificado de Doramas."""

from __future__ import annotations

import errno
import gzip
import hashlib
import json
import logging
import mimetypes
import os
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from scrapers import DRAMADUNYAM_COVER_PATH, SOURCE_LABELS, fetch_dramadunyam_cover, search_all_sources
from search_service import GENRE_BY_ID, GENRE_OPTIONS, QUICK_GENRES, TYPE_BY_ID, TYPE_OPTIONS, build_narto_links

STATIC_DIR = Path(__file__).resolve().parent / "static"
APP_VERSION = "2026.12.14.1"
LOGGER = logging.getLogger(__name__)


class DoramaHandler(BaseHTTPRequestHandler):
    """Serve static frontend assets and JSON search/metadata APIs."""

    def handle(self) -> None:
        try:
            super().handle()
        except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
            # A browser can cancel a request while the server is sending the response.
            return

    def log_message(self, format: str, *args: Any) -> None:
        return

    def _send_json(self, payload: Any, status: int = 200) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Vary", "Accept-Encoding")
        self._send_body(raw, compressible=True)

    def _serve_static(self, rel_path: str) -> None:
        clean = rel_path.lstrip("/") or "index.html"
        target = (STATIC_DIR / clean).resolve()
        if not target.is_relative_to(STATIC_DIR.resolve()) or not target.is_file():
            self.send_error(404, "Not Found")
            return
        mime, _ = mimetypes.guess_type(str(target))
        mime = mime or "application/octet-stream"
        compressible = mime.startswith("text/") or mime in ("application/javascript", "image/svg+xml")
        content = target.read_bytes()
        etag = f'W/"{hashlib.blake2s(content).hexdigest()}"'
        validators = self.headers.get("If-None-Match", "").split(",")
        cached = any(value.strip().removeprefix("W/") in ("*", etag[2:]) for value in validators)
        self.send_response(304 if cached else 200)
        self.send_header("ETag", etag)
        self.send_header("Cache-Control", "public, max-age=60")
        if compressible:
            self.send_header("Vary", "Accept-Encoding")
        if cached:
            self.end_headers()
            return
        content_type = f"{mime}; charset=utf-8" if compressible else mime
        self.send_header("Content-Type", content_type)
        self._send_body(content, compressible)

    def _send_body(self, content: bytes, compressible: bool) -> None:
        if compressible and self._accepts_gzip():
            content = gzip.compress(content, compresslevel=5, mtime=0)
            self.send_header("Content-Encoding", "gzip")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def _accepts_gzip(self) -> bool:
        """Check for explicit gzip support with a nonzero quality value."""
        for value in self.headers.get("Accept-Encoding", "").split(","):
            coding, _, parameter = value.partition(";")
            if coding.strip().lower() != "gzip":
                continue
            if not parameter:
                return True
            name, _, quality = parameter.strip().partition("=")
            try:
                return name.strip().lower() == "q" and 0 < float(quality) <= 1
            except ValueError:
                return False
        return False

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path.startswith(DRAMADUNYAM_COVER_PATH):
            slug = urllib.parse.unquote(parsed.path.removeprefix(DRAMADUNYAM_COVER_PATH))
            cover = fetch_dramadunyam_cover(slug)
            if cover:
                self.send_response(302)
                location = urllib.parse.quote(cover, safe=":/?#[]@!$&'()*+,;=%")
                self.send_header("Location", location)
                self.send_header("Cache-Control", "private, max-age=600")
                self.send_header("Content-Length", "0")
                self.end_headers()
            else:
                self.send_error(404, "Cover not found")
            return

        if parsed.path == "/api/meta":
            self._send_json(
                {
                    "version": APP_VERSION,
                    "port": self.server.server_address[1],
                    "genres": [{"id": g["id"], "label": g["label"], "group": g.get("group", "")} for g in GENRE_OPTIONS],
                    "quick_genres": QUICK_GENRES,
                    "types": [{"id": t["id"], "label": t["label"]} for t in TYPE_OPTIONS],
                }
            )
            return

        if parsed.path in ("/api/search", "/narto/search"):
            qs = urllib.parse.parse_qs(parsed.query)
            query = (qs.get("q", [""])[0] or "").strip()
            genre = (qs.get("genre", [""])[0] or "").strip()
            media_type = (qs.get("type", [""])[0] or "").strip()
            dub_only = (qs.get("dub_only", ["0"])[0] or "").lower() in ("1", "true", "sim")

            if parsed.path == "/narto/search":
                links = build_narto_links(query, genre, media_type, prioritize_dub=dub_only)
                link = "google_url" if qs.get("via") == ["google"] else "search_url"
                self.send_response(302)
                self.send_header("Location", links[link])
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return

            source = qs.get("source", [""])[0].strip()
            if source and source not in SOURCE_LABELS:
                self._send_json({"error": "Site desconhecido."}, status=400)
                return
            if genre not in GENRE_BY_ID or media_type not in TYPE_BY_ID:
                self._send_json({"error": "Gênero ou tipo desconhecido."}, status=400)
                return

            try:
                data = search_all_sources(
                    query=query,
                    genre=genre,
                    media_type=media_type,
                    dub_only=dub_only,
                    source=source,
                )
            except Exception as exc:
                LOGGER.warning("Falha na busca local (%s).", type(exc).__name__)
                self._send_json({"error": "Não foi possível concluir a busca."}, status=500)
            else:
                self._send_json(data)
            return

        self._serve_static(parsed.path)


def create_server(host: str = "127.0.0.1", port: int = 8765) -> ThreadingHTTPServer:
    """Create the multi-threaded HTTP server instance."""
    return ThreadingHTTPServer((host, port), DoramaHandler)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "8765"))
    try:
        httpd = create_server(host=host, port=port)
    except OSError as exc:
        if exc.errno == errno.EADDRINUSE or getattr(exc, "winerror", None) == 10048:
            LOGGER.error("A porta %s já está em uso. Feche a instância anterior antes de iniciar novamente.", port)
            raise SystemExit(1) from None
        raise
    url = f"http://127.0.0.1:{httpd.server_address[1]}/"
    LOGGER.info("Doramas PT %s ouvindo em %s:%s", APP_VERSION, *httpd.server_address[:2])
    if host == "127.0.0.1" and os.environ.get("NO_OPEN") != "1":
        webbrowser.open(url)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        LOGGER.info("Encerrando o servidor.")
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
