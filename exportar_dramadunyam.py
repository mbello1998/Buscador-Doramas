"""Update the approved copy of DramaDunyam metadata from its public catalog."""

from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

from scrapers import DRAMADUNYAM_SNAPSHOT, fetch_dramadunyam, read_dramadunyam_snapshot
from search_service import GENRE_BY_ID, rank_and_filter


def collect_catalog(pages: int, *, genre: str = "", media_type: str = "") -> list[dict[str, Any]]:
    entries = fetch_dramadunyam(genre=genre, media_type=media_type, max_pages=pages)
    if getattr(entries, "failed_pages", 0):
        raise RuntimeError(f"A leitura de {genre or media_type or 'catálogo geral'} ficou incompleta.")
    return entries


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
    payload = {
        "updated_at": date.today().isoformat(),
        "catalogs": {
            mode: [{field: entry[field] for field in fields} for entry in entries]
            for mode, entries in catalogs.items()
        },
    }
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
    return {mode: len(entries) for mode, entries in catalogs.items()}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pages", type=int, choices=range(1, 11), default=3, help="Páginas por lista")
    args = parser.parse_args()
    try:
        counts = export_snapshot(DRAMADUNYAM_SNAPSHOT, args.pages)
    except (OSError, ValueError, RuntimeError) as exc:
        parser.exit(1, f"Atualização interrompida ({type(exc).__name__}). A cópia anterior foi preservada.\n")
    print("Cópia atualizada em", DRAMADUNYAM_SNAPSHOT)
    print("Títulos por lista:", counts)


if __name__ == "__main__":
    main()
