"""Update the approved copy of DramaDunyam metadata from its public catalog."""

from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any
from urllib.error import HTTPError
from urllib.parse import unquote

from scrapers import (
    DRAMADUNYAM_SNAPSHOT,
    dramadunyam_snapshot_cover,
    fetch_dramadunyam,
    read_dramadunyam_cover,
    read_dramadunyam_snapshot,
)
from search_service import GENRE_BY_ID, rank_and_filter


def collect_catalog(pages: int, *, genre: str = "", media_type: str = "") -> list[dict[str, Any]]:
    entries = fetch_dramadunyam(genre=genre, media_type=media_type, max_pages=pages)
    if getattr(entries, "failed_pages", 0):
        raise RuntimeError(f"A leitura de {genre or media_type or 'catálogo geral'} ficou incompleta.")
    return entries


def write_snapshot(destination: Path, payload: dict[str, Any]) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=destination.parent, delete=False) as handle:
            temporary = Path(handle.name)
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        if any(read_dramadunyam_snapshot(mode, temporary) is None for mode in ("", "popular", "novo")):
            raise ValueError("A cópia gerada não passou na validação.")
        temporary.replace(destination)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def export_snapshot(destination: Path, pages: int) -> dict[str, int]:
    general = list(collect_catalog(pages))
    curated = {mode: collect_catalog(pages, media_type=mode) for mode in ("popular", "novo")}
    for genre, config in GENRE_BY_ID.items():
        if config.get("dramadunyam"):
            general.extend(
                entry for entry in collect_catalog(1, genre=genre) if genre in entry["genres"]
            )

    general = rank_and_filter(general)
    genres_by_url = {entry["url"]: entry["genres"] for entry in general}
    catalogs = {"general": general}
    for mode, entries in curated.items():
        catalogs[mode] = [
            {**entry, "genres": genres_by_url.get(entry["url"], entry["genres"])}
            for entry in rank_and_filter(entries, media_type=mode)
        ]
    if not all(catalogs.values()):
        raise RuntimeError("Uma das listas do DramaDunyam está vazia.")

    fields = ("title", "url", "is_dubbed", "episodes", "genres")
    existing_covers = {}
    for mode in ("", "popular", "novo"):
        snapshot = read_dramadunyam_snapshot(mode, destination)
        if snapshot:
            existing_covers.update((entry["url"], entry["image"]) for entry in snapshot[1] if entry["image"])
    payload = {
        "updated_at": date.today().isoformat(),
        "catalogs": {
            mode: [{field: entry[field] for field in fields} for entry in entries]
            for mode, entries in catalogs.items()
        },
    }
    for entries in payload["catalogs"].values():
        for entry in entries:
            if entry["url"] in existing_covers:
                entry["image"] = existing_covers[entry["url"]]
    write_snapshot(destination, payload)
    return {mode: len(entries) for mode, entries in catalogs.items()}


def collect_cover(url: str) -> str:
    try:
        return dramadunyam_snapshot_cover(read_dramadunyam_cover(unquote(url.rsplit("/", 1)[-1])))
    except HTTPError as error:
        challenge = error.headers and error.headers.get("cf-mitigated") == "challenge"
        if not challenge and (error.code in (404, 410) or 500 <= error.code < 600):
            return ""
        raise
    except TimeoutError:
        return ""


def refresh_covers(destination: Path, limit: int | None = None) -> tuple[int, int]:
    payload = json.loads(destination.read_text(encoding="utf-8"))
    if any(read_dramadunyam_snapshot(mode, destination) is None for mode in ("", "popular", "novo")):
        raise ValueError("A cópia existente precisa ser válida antes de coletar capas.")
    entries = [
        entry for mode in ("general", "popular", "novo") for entry in payload["catalogs"][mode]
    ]
    grouped = {}
    for entry in entries:
        grouped.setdefault(entry["url"], []).append(entry)

    covers = {}
    for url, editions in grouped.items():
        covers[url] = next(
            (cover for entry in editions if (cover := dramadunyam_snapshot_cover(entry.get("image")))), "",
        )
    # Fill the first screens of each catalog before collecting the rest.
    priority_urls = (
        entry["url"] for mode in ("general", "popular", "novo") for entry in payload["catalogs"][mode][:30]
    )
    urls = dict.fromkeys([*priority_urls, *grouped])
    missing_urls = [url for url in urls if not covers[url]][:limit]

    def save_covers() -> None:
        for url, editions in grouped.items():
            if covers[url]:
                for entry in editions:
                    entry["image"] = covers[url]
        write_snapshot(destination, payload)

    try:
        for index, url in enumerate(missing_urls, 1):
            covers[url] = collect_cover(url)
            if index % 30 == 0:
                save_covers()
                print(f"Capas consultadas: {index}/{len(missing_urls)}", flush=True)
    finally:
        save_covers()
    return sum(bool(cover) for cover in covers.values()), len(grouped)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pages", type=int, choices=range(1, 11), default=3, help="Páginas por lista")
    parser.add_argument("--capas", action="store_true", help="Completa as URLs das capas na cópia existente")
    parser.add_argument("--limite-capas", type=int, help="Máximo de páginas a consultar nesta atualização de capas")
    args = parser.parse_args()
    if args.limite_capas is not None and (not args.capas or args.limite_capas < 1):
        parser.error("--limite-capas precisa ser positivo e acompanhado de --capas")
    try:
        if args.capas:
            with_cover, total = refresh_covers(DRAMADUNYAM_SNAPSHOT, args.limite_capas)
            print(f"Capas originais salvas: {with_cover}/{total}")
        else:
            counts = export_snapshot(DRAMADUNYAM_SNAPSHOT, args.pages)
            print("Títulos por lista:", counts)
    except (OSError, ValueError, RuntimeError, TypeError, KeyError) as exc:
        reason = f"HTTP {exc.code}" if isinstance(exc, HTTPError) else type(exc).__name__
        if isinstance(exc, HTTPError) and exc.code == 429 and exc.headers:
            retry_after = exc.headers.get("Retry-After", "")
            if retry_after.isascii() and retry_after.isdecimal():
                print(f"A fonte pediu uma pausa de {retry_after} segundos.", flush=True)
        parser.exit(1, f"Atualização interrompida ({reason}). A última cópia válida foi preservada.\n")
    print("Cópia atualizada em", DRAMADUNYAM_SNAPSHOT)


if __name__ == "__main__":
    main()
