"""Parallel collectors for public drama and video catalogs."""

from __future__ import annotations

import html as html_lib
import json
import logging
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import date
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

from search_service import (
    CURATED_TYPES,
    GENRE_BY_ID,
    NARTO_ORIGIN,
    build_narto_links,
    is_dubbed_text,
    normalize_text,
    rank_and_filter,
)

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)

SOURCE_LABELS = {
    "dramadunyam": "DramaDunyam PT",
    "dramatab": "DramaTab PT",
    "narto": "Narto-Drama",
    "dailymotion": "Dailymotion",
}
SOURCE_TYPES = {
    "dramadunyam": {"dorama-curto", *CURATED_TYPES},
    "dramatab": {"serie"},
    "narto": set(),
    "dailymotion": set(),
}
LOGGER = logging.getLogger(__name__)

_CACHE_TTL_SECONDS = 600
_MAX_HTML_BYTES = 16 * 1024 * 1024
_CACHE_LOCK = threading.Lock()
_HTML_CACHE: dict[str, tuple[float, str]] = {}
_FETCHES_IN_PROGRESS: dict[str, Future[str]] = {}

_TAG_RE = re.compile(r"<[^>]+>")
_JSON_LD_RE = re.compile(
    r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
    re.IGNORECASE | re.DOTALL,
)
_DD_LI_RE = re.compile(
    r"<li\b[^>]*>(?P<body>.*?<a\b[^>]*href=[\"'](?P<href>/pt/serie/[^\"']+)[\"'][^>]*>(?P<title>.*?)</a>.*?)</li>",
    re.IGNORECASE | re.DOTALL,
)
_DD_EP_RE = re.compile(r"(\d+)\s*epis[oó]dios?", re.IGNORECASE)
_DT_ANCHOR_RE = re.compile(
    r"<a\b[^>]*href=[\"'](?P<href>/pt/series/[^/\"']+)[\"'][^>]*>(?P<body>.*?)</a>",
    re.IGNORECASE | re.DOTALL,
)
_PAGE_CHALLENGE_RE = re.compile(
    r"<title[^>]*>\s*(?:Just a moment(?:[. ]*)|Attention Required!?|Loading)\s*</title>"
    r"|Checking your browser\.\.\.Please enable JavaScript",
    re.IGNORECASE,
)
_SCRIPT_RE = re.compile(r"<(script|style)\b[^>]*>.*?</\1>", re.IGNORECASE | re.DOTALL)
_EMPTY_CATALOG_RE = re.compile(
    r">\s*(?:Nenhum resultado encontrado|Nenhum t[ií]tulo encontrado|Nenhuma s[eé]rie encontrada|No results found)\b",
    re.IGNORECASE,
)
_DT_RATING_RE = re.compile(
    r"<(?P<element>span|div)\b[^>]*>\s*(?:<svg\b[^>]*>.*?</svg>\s*)?"
    r"(?:[0-9][.,][0-9]|10[.,]0)\s*</(?P=element)>",
    re.IGNORECASE | re.DOTALL,
)
_DT_TITLE_RE = re.compile(r"<h([23])\b[^>]*>(.*?)</h\1>", re.IGNORECASE | re.DOTALL)
_DRAMADUNYAM_ORIGIN = "https://dramadunyam.com"
_DRAMADUNYAM_SERIES_PATH = "/pt/serie/"
DRAMADUNYAM_SNAPSHOT = Path(__file__).resolve().parent / "data" / "dramadunyam.json"
DRAMADUNYAM_COVER_PATH = "/api/cover/dramadunyam/"
_SERIES_SLUG_RE = re.compile(r"[\w-]{1,240}")


class CatalogVerificationRequired(ValueError):
    """The source returned a verification page instead of public catalog data."""


class CatalogResults(list[dict[str, Any]]):
    """Keep list behavior for collector callers while carrying page failure counts."""

    def __init__(self) -> None:
        super().__init__()
        self.failed_pages = 0


def _catalog_title_url(value: str, origin: str, prefix: str) -> str:
    try:
        url = urllib.parse.urljoin(origin, value.strip())
        parsed = urllib.parse.urlsplit(url)
    except ValueError:
        return ""
    if f"{parsed.scheme}://{parsed.netloc}" != origin or not parsed.path.startswith(prefix):
        return ""
    return url


def _artwork_url(value: str, base_url: str) -> str:
    value = value.strip()
    if not value or any(ord(char) < 32 for char in value):
        return ""
    try:
        url = urllib.parse.urljoin(base_url, value)
        parsed = urllib.parse.urlsplit(url)
    except ValueError:
        return ""
    if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username is not None:
        return ""
    if parsed.path.startswith("/flags/") or re.search(
        r"(?:^|/)(?:logo|placeholder|no-image|no-cover|default-cover)(?:[._/-]|$)", parsed.path, re.IGNORECASE
    ):
        return ""
    return url


class _ArtworkParser(HTMLParser):
    def __init__(self, base_url: str, *, read_metadata: bool = False) -> None:
        super().__init__()
        self.base_url = base_url
        self.read_metadata = read_metadata
        self.images: dict[str, str] = {}

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        if self.read_metadata and tag == "meta":
            key = (attributes.get("property") or attributes.get("name") or "").lower()
            if key in ("og:image", "og:image:secure_url", "twitter:image"):
                self._add(key, attributes.get("content"))
        elif not self.read_metadata and tag == "img":
            width, height = attributes.get("width"), attributes.get("height")
            if width == "1" or height == "1":
                return
            self._add("img", attributes.get("data-src"))
            self._add("img", attributes.get("src"))

    def _add(self, key: str, value: str | None) -> None:
        if value and key not in self.images:
            url = _artwork_url(value, self.base_url)
            if url:
                self.images[key] = url


def read_dramadunyam_cover(slug: str) -> str:
    """Read the title's own artwork from its public detail page."""
    if not _SERIES_SLUG_RE.fullmatch(slug):
        return ""
    url = _DRAMADUNYAM_ORIGIN + _DRAMADUNYAM_SERIES_PATH + urllib.parse.quote(slug)
    parser = _ArtworkParser(url, read_metadata=True)
    parser.feed(fetch_html(url, timeout=4))
    for key in ("og:image:secure_url", "og:image", "twitter:image"):
        if key in parser.images:
            return parser.images[key]
    return ""


def fetch_dramadunyam_cover(slug: str) -> str:
    try:
        return read_dramadunyam_cover(slug)
    except (OSError, ValueError) as error:
        LOGGER.debug("Capa do DramaDunyam indisponível (%s).", type(error).__name__)
        return ""


def dramadunyam_snapshot_cover(value: object) -> str:
    """Accept an original image published in the source's public covers directory."""
    if not isinstance(value, str):
        return ""
    url = _artwork_url(value, _DRAMADUNYAM_ORIGIN)
    pattern = r"https://dramadunyam\.com/covers/(?:[\w-]+/)*[\w-]+\.(?:webp|jpe?g|png)"
    return url if re.fullmatch(pattern, url, re.I) else ""


def _strip_tags(raw: str) -> str:
    text = _TAG_RE.sub(" ", raw)
    return re.sub(r"\s+", " ", html_lib.unescape(text)).strip()


def _fetch_text(url: str, timeout: int, accept: str) -> str:
    """Fetch a public catalog response, sharing downloads across searches."""
    with _CACHE_LOCK:
        cached = _HTML_CACHE.get(url)
        if cached and time.monotonic() - cached[0] < _CACHE_TTL_SECONDS:
            return cached[1]
        pending = _FETCHES_IN_PROGRESS.get(url)
        if pending is None:
            pending = Future()
            _FETCHES_IN_PROGRESS[url] = pending
            fetch_owner = True
        else:
            fetch_owner = False

    if not fetch_owner:
        return pending.result(timeout=timeout)

    try:
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": USER_AGENT,
                "Accept": accept,
                "Accept-Language": "pt-BR,pt-PT;q=0.9,pt;q=0.8",
            },
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read(_MAX_HTML_BYTES + 1)
        if len(raw) > _MAX_HTML_BYTES:
            raise ValueError("A página do catálogo excedeu o limite de leitura.")
        body = raw.decode("utf-8", "ignore")
        if accept.startswith("text/html") and _PAGE_CHALLENGE_RE.search(body[:24_000]):
            raise CatalogVerificationRequired("A fonte exibiu uma página de verificação.")

        stored_at = time.monotonic()
        with _CACHE_LOCK:
            expired = [
                key for key, (timestamp, _) in _HTML_CACHE.items()
                if stored_at - timestamp >= _CACHE_TTL_SECONDS
            ]
            for key in expired:
                _HTML_CACHE.pop(key, None)
            if len(_HTML_CACHE) >= 256 and url not in _HTML_CACHE:
                oldest = min(_HTML_CACHE, key=lambda key: _HTML_CACHE[key][0])
                _HTML_CACHE.pop(oldest, None)
            _HTML_CACHE[url] = (stored_at, body)

        pending.set_result(body)
        return body
    except BaseException as error:
        pending.set_exception(error)
        raise
    finally:
        with _CACHE_LOCK:
            _FETCHES_IN_PROGRESS.pop(url, None)


def fetch_html(url: str, timeout: int = 12) -> str:
    return _fetch_text(url, timeout, "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8")


def parse_dramadunyam_html(
    html: str,
    default_genre: str = "",
    default_type: str = "dorama-curto",
) -> list[dict[str, Any]]:
    """Parse DramaDunyam PT SSR list items into normalized result dicts."""
    items: list[dict[str, Any]] = []
    seen: set[str] = set()
    genres = [default_genre] if default_genre else []

    for match in _DD_LI_RE.finditer(html):
        href = match.group("href").strip()
        full_url = _catalog_title_url(href, _DRAMADUNYAM_ORIGIN, _DRAMADUNYAM_SERIES_PATH)
        if not full_url or full_url in seen:
            continue
        seen.add(full_url)

        title = _strip_tags(match.group("title"))
        body_text = _strip_tags(match.group("body"))
        ep_match = _DD_EP_RE.search(body_text)
        episodes = ep_match.group(1) if ep_match else ""
        dubbed = is_dubbed_text(body_text, full_url)

        items.append(
            {
                "title": title,
                "url": full_url,
                "image": "",
                "source": "dramadunyam",
                "is_dubbed": dubbed,
                "episodes": episodes,
                "genres": list(genres),
                "media_type": default_type,
            }
        )

    if items:
        return items

    # Fallback to JSON-LD ItemList if <li> pattern wasn't present
    for ld_match in _JSON_LD_RE.finditer(html):
        try:
            data = json.loads(ld_match.group(1))
        except json.JSONDecodeError:
            continue
        collection = data.get("mainEntity") if isinstance(data, dict) else None
        elements = collection.get("itemListElement") if isinstance(collection, dict) else None
        if not isinstance(elements, list):
            continue
        for el in elements:
            if not isinstance(el, dict):
                continue
            href = el.get("url")
            title = el.get("name")
            if not isinstance(href, str) or not isinstance(title, str):
                continue
            url = _catalog_title_url(href, _DRAMADUNYAM_ORIGIN, _DRAMADUNYAM_SERIES_PATH)
            name = title.strip()
            if not url or not name or url in seen:
                continue
            seen.add(url)
            items.append(
                {
                    "title": name,
                    "url": url,
                    "image": "",
                    "source": "dramadunyam",
                    "is_dubbed": is_dubbed_text(name, url),
                    "episodes": "",
                    "genres": list(genres),
                    "media_type": default_type,
                }
            )
    return items


def parse_dramatab_html(
    html: str,
    default_genre: str = "",
    default_type: str = "serie",
) -> list[dict[str, Any]]:
    """Parse DramaTab PT SSR anchor cards into normalized result dicts."""
    items: list[dict[str, Any]] = []
    seen: set[str] = set()
    genres = [default_genre] if default_genre else []

    for match in _DT_ANCHOR_RE.finditer(html):
        href = match.group("href").split("\\")[0].strip()
        full_url = f"https://dramatab.com{href}"
        if full_url in seen:
            continue

        body = match.group("body")
        text = _strip_tags(_DT_RATING_RE.sub("", body))
        if not text:
            continue
        seen.add(full_url)

        artwork = _ArtworkParser(full_url)
        artwork.feed(body)
        image = artwork.images.get("img", "")
        ep_match = re.search(r"\b(?:EP\.?\s*(\d+)|(\d+)\s*(?:eps?|epis[oó]dios?))\b", text, re.IGNORECASE)
        episodes = (ep_match.group(1) or ep_match.group(2)) if ep_match else ""
        clean_title = re.sub(
            r"^(?:Portugu[eê]s|Dublado|Legendado)\s*", "", text, flags=re.IGNORECASE
        )
        clean_title = re.sub(
            r"\b(?:EP\.?\s*\d+|\d+\s*(?:eps?|epis[oó]dios?))\b", "", clean_title, flags=re.IGNORECASE
        ).strip(" ·-|")
        heading = _DT_TITLE_RE.search(body)
        if heading:
            clean_title = _strip_tags(heading.group(2)) or clean_title
        dubbed = is_dubbed_text(text, full_url)

        items.append(
            {
                "title": clean_title or text,
                "url": full_url,
                "image": image,
                "source": "dramatab",
                "is_dubbed": dubbed,
                "episodes": episodes,
                "genres": list(genres),
                "media_type": default_type,
            }
        )
    return items


def parse_narto_html(html: str) -> list[dict[str, Any]]:
    """Read title metadata published in the public catalog's JSON-LD."""
    for match in _JSON_LD_RE.finditer(html):
        try:
            page = json.loads(match.group(1))
        except json.JSONDecodeError:
            continue
        if not isinstance(page, dict) or page.get("@type") != "CollectionPage":
            continue
        collection = page.get("mainEntity")
        if not isinstance(collection, dict) or collection.get("@type") != "ItemList":
            continue
        entries = collection.get("itemListElement")
        if not isinstance(entries, list):
            continue

        results = []
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            title = entry.get("name")
            href = entry.get("url")
            if not isinstance(title, str) or not title.strip() or not isinstance(href, str):
                continue
            url = _catalog_title_url(href, NARTO_ORIGIN, "/detail/watch/")
            if not url:
                continue
            language = entry.get("inLanguage")
            if isinstance(language, str) and language:
                language_code = re.split("[-_]", language.lower(), maxsplit=1)[0]
                if language_code != "pt":
                    continue
            image = entry.get("image")
            results.append(
                {
                    "title": title.strip(),
                    "url": url,
                    "image": _artwork_url(image, NARTO_ORIGIN) if isinstance(image, str) else "",
                    "source": "narto",
                    "is_dubbed": is_dubbed_text(title, url),
                }
            )
        return results

    raise ValueError("O Narto-Drama não retornou uma lista legível de títulos.")


def _fetch_narto_listing(url: str, genre: str = "", paginate: bool = False) -> CatalogResults:
    html = fetch_html(url, timeout=7)
    results = CatalogResults()
    results.extend(parse_narto_html(html))
    if paginate and re.search(r'<link\b[^>]*\brel=["\']next["\']', html, re.IGNORECASE):
        try:
            next_url = _append_query_param(url, "page", 2)
            results.extend(parse_narto_html(fetch_html(next_url, timeout=4)))
        except (OSError, ValueError):
            results.failed_pages += 1
    if genre:
        for result in results:
            result["genres"] = [genre]
    return results


def fetch_narto(query: str = "", genre: str = "") -> list[dict[str, Any]]:
    """Use the public theme tag alongside the title search when both are set."""
    search_url = build_narto_links(query)["search_url"]
    slug = GENRE_BY_ID.get(genre, {}).get("narto")
    if not slug:
        return _fetch_narto_listing(search_url, paginate=bool(query))
    tag_url = f"{NARTO_ORIGIN}/tag/{slug}?lang=pt-PT"
    if not query:
        return _fetch_narto_listing(tag_url, genre, paginate=True)

    results = CatalogResults()
    failed = []
    with ThreadPoolExecutor(max_workers=2) as pool:
        searches = [
            pool.submit(_fetch_narto_listing, tag_url, genre, True),
            pool.submit(_fetch_narto_listing, search_url, "", True),
        ]
        for search in searches:
            try:
                listing = search.result()
                results.extend(listing)
                results.failed_pages += listing.failed_pages
            except (OSError, ValueError) as error:
                failed.append(error)
    if len(failed) == len(searches):
        raise failed[0]
    results.failed_pages += len(failed)
    return results


def _fetch_dailymotion_videos(
    query: str, timeout: int, page: int = 1, *, include_category: bool = False,
) -> tuple[list[dict[str, Any]], bool]:
    fields = "id,title,language,vertical_thumbnail_360_url,thumbnail_360_url"
    if include_category:
        fields += ",channel,tags"
    params = urllib.parse.urlencode({
        "search": query,
        "limit": 50,
        "fields": fields,
    })
    if page > 1:
        params += f"&page={page}"
    endpoint = f"https://api.dailymotion.com/videos?{params}"
    payload = json.loads(_fetch_text(endpoint, timeout, "application/json"))
    videos = payload.get("list") if isinstance(payload, dict) else None
    if not isinstance(videos, list):
        raise ValueError("Resposta inválida do Dailymotion.")

    results = []
    for video in videos:
        if not isinstance(video, dict):
            continue
        video_id, title = video.get("id"), video.get("title")
        if not isinstance(video_id, str) or not re.fullmatch(r"[A-Za-z0-9]+", video_id):
            continue
        if not isinstance(title, str) or not title.strip():
            continue
        language = (video.get("language") or "").lower().split("-", 1)[0]
        if language not in ("", "und", "pt"):
            continue
        origin = "https://www.dailymotion.com"
        image = _artwork_url(video.get("vertical_thumbnail_360_url") or "", origin)
        if not image:
            image = _artwork_url(video.get("thumbnail_360_url") or "", origin)
        item = {
            "title": title.strip(),
            "url": f"{origin}/video/{video_id}",
            "source": "dailymotion",
            "image": image,
            "is_dubbed": is_dubbed_text(title),
        }
        if include_category:
            tags = video.get("tags")
            item["tags"] = [tag for tag in tags if isinstance(tag, str)] if isinstance(tags, list) else []
            item["channel"] = video.get("channel")
        results.append(item)
    return results, payload.get("has_more") is True


def fetch_dailymotion(query: str) -> list[dict[str, Any]]:
    """Supplement short searches with relevant dubbed videos from Dailymotion."""
    first_page, has_more = _fetch_dailymotion_videos(query, timeout=8)
    results = CatalogResults()
    results.extend(first_page)
    short_query = 1 <= len(normalize_text(query).split()) <= 2 and not is_dubbed_text(query)
    if short_query and not rank_and_filter(results, query=query, dub_only=True):
        try:
            contextual, _ = _fetch_dailymotion_videos(f"{query} dublado", timeout=4)
            results.extend(rank_and_filter(contextual, query=query, dub_only=True))
        except (OSError, ValueError) as error:
            LOGGER.debug("Busca complementar do Dailymotion indisponível (%s).", type(error).__name__)
    elif has_more and len(rank_and_filter(results, query=query)) < 8:
        try:
            next_page, _ = _fetch_dailymotion_videos(query, timeout=4, page=2)
            results.extend(next_page)
        except (OSError, ValueError):
            results.failed_pages += 1
    return results


_EPISODE_QUERY = re.compile(r"^(.+?)\s+(?:ep\.?|epis[oó]dio|cap[ií]tulo)\s*(\d{1,3})$", re.IGNORECASE)
_VIDEO_EPISODES = re.compile(
    r"\b(?:episodes?|epis[oó]dios?|cap[ií]tulos?|eps?)[\s.:-]+(\d{1,3})\b"
    r"(?:\s*(?:[-–—]|\ba\b|\bao\b|\bat[eé]\b)\s*(\d{1,3})\b)?",
    re.IGNORECASE,
)
_DRAMA_VIDEO = re.compile(r"\b(?:dorama[s]?|drama[s]?|shortdrama|[ckj]drama|minisserie[s]?|serie curta|filme completo|full movie)\b")
_NON_EPISODE_VIDEO = re.compile(r"\b(?:trailer|teaser|documentario|entrevista)\b")


def fetch_dailymotion_theme(genre: str) -> list[dict[str, Any]]:
    theme = GENRE_BY_ID[genre]
    term = theme.get("video_term", theme["keywords"][0])
    videos, _ = _fetch_dailymotion_videos(f"{term} dublado", timeout=8, include_category=True)
    matches = []
    for video in videos:
        title = normalize_text(video["title"])
        if _NON_EPISODE_VIDEO.search(title):
            continue
        has_episode = _VIDEO_EPISODES.search(video["title"])
        drama_metadata = video["channel"] in ("shortfilms", "tv") or any(
            _DRAMA_VIDEO.search(value) for value in [title, *map(normalize_text, video["tags"])]
        )
        if has_episode or (video["is_dubbed"] and drama_metadata):
            matches.append(video)
    return matches


_EPISODE_PATHS = {
    "dramadunyam": (_DRAMADUNYAM_ORIGIN, _DRAMADUNYAM_SERIES_PATH, r"/episodio-(\d{1,3})"),
    "dramatab": ("https://dramatab.com", "/pt/series/", r"/episode-(\d{1,3})"),
    "narto": (NARTO_ORIGIN, "/detail/watch/", r"/(\d{1,3})"),
}


class _EpisodeLinks(HTMLParser):
    def __init__(self, series_url: str, origin: str, suffix: str) -> None:
        super().__init__()
        self.origin = origin
        series_path = urllib.parse.urlsplit(series_url).path.rstrip("/")
        self.episode_path = re.compile(re.escape(series_path) + suffix + r"/?")
        self.links: dict[int, str] = {}

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag != "a":
            return
        href = dict(attrs).get("href") or ""
        url = _catalog_title_url(href, self.origin, "/")
        if not url:
            return
        match = self.episode_path.fullmatch(urllib.parse.urlsplit(url).path)
        if match and int(match[1]) > 0:
            self.links.setdefault(int(match[1]), url)


def _series_episodes(item: dict[str, Any], requested: int | None) -> list[dict[str, Any]]:
    origin, prefix, suffix = _EPISODE_PATHS[item["source"]]
    series_url = _catalog_title_url(item["url"], origin, prefix)
    if not series_url:
        return []
    parser = _EpisodeLinks(series_url, origin, suffix)
    try:
        parser.feed(fetch_html(series_url, timeout=4))
    except (OSError, ValueError) as error:
        LOGGER.debug("Episódios de %s indisponíveis (%s).", item["source"], type(error).__name__)
        return []
    numbers = sorted(parser.links, key=lambda number: (abs(number - (requested or 1)), number))
    return [
        {"title": item["title"], "source": item["source"], "url": parser.links[number],
         "start": number, "end": number}
        for number in numbers[:2]
    ]


def _suggest_episodes(ranked: list[dict[str, Any]], requested: int | None) -> list[dict[str, Any]]:
    series = {}
    videos = []
    for item in ranked:
        source = item["source"]
        if source in _EPISODE_PATHS:
            series.setdefault(source, item)
        elif source == "dailymotion" and (match := _VIDEO_EPISODES.search(item["title"])):
            start, end = int(match[1]), int(match[2] or match[1])
            if 0 < start <= end:
                videos.append({"title": item["title"], "source": source, "url": item["url"],
                               "start": start, "end": end})

    with ThreadPoolExecutor(max_workers=max(1, len(series))) as pool:
        suggestions = list(pool.map(lambda item: _series_episodes(item, requested), series.values()))
    target = requested or 1

    def video_distance(item: dict[str, Any]) -> int:
        return max(item["start"] - target, target - item["end"], 0)

    videos.sort(key=video_distance)
    suggestions.append(videos[:2])
    combined = [group[index] for index in range(2) for group in suggestions if len(group) > index]
    if requested:
        combined.sort(key=video_distance)
    return combined[:6]


def _append_query_param(url: str, key: str, value: int) -> str:
    sep = "&" if "?" in url else "?"
    return f"{url}{sep}{key}={value}"


def _published_page_limit(html: str, listing: str, parameter: str, maximum: int) -> int:
    listing_path = urllib.parse.urlsplit(listing).path
    page_path = parameter == "page" and (
        listing_path == "/pt/series" or listing_path.startswith("/pt/category/")
    )
    pagination = (
        r'<a\b(?=[^>]*\baria-label=["\'](?:Last|Última(?: página)?)["\'])[^>]*\bhref=["\']([^"\']+)'
        if parameter == "page"
        else r'\bhref=["\']([^"\']*\bsayfa=\d+[^"\']*)'
    )
    numbers = []
    for href in re.findall(pagination, html, re.IGNORECASE):
        url = urllib.parse.urlsplit(html_lib.unescape(href))
        if page_path and url.path.startswith(f"{listing_path}/page/"):
            page = url.path.removeprefix(f"{listing_path}/page/")
        elif url.path == listing_path:
            page = urllib.parse.parse_qs(url.query).get(parameter, [""])[0]
        else:
            continue
        if page.isascii() and page.isdigit() and 1 <= len(page) <= 6:
            numbers.append(int(page))
    return max(1, min(maximum, max(numbers, default=maximum)))


def _fetch_catalog_pages(
    source: str,
    urls: list[tuple[str, str, str]],
    parse_page: Callable[[str, str, str], list[dict[str, Any]]],
    first_pages: dict[str, str] | None = None,
) -> CatalogResults:
    results = CatalogResults()
    first_error = None

    def fetch_page(url: str) -> str:
        if first_pages and url in first_pages:
            return first_pages[url]
        return fetch_html(url)

    with ThreadPoolExecutor(max_workers=min(8, len(urls))) as pool:
        pending = [(pool.submit(fetch_page, url), genre, media_type) for url, genre, media_type in urls]
        for future, genre, media_type in pending:
            try:
                html = future.result()
                page = parse_page(html, genre, media_type)
                if not page and not _EMPTY_CATALOG_RE.search(_SCRIPT_RE.sub("", html)):
                    raise ValueError("A fonte retornou uma página sem catálogo reconhecível.")
                results.extend(page)
            except Exception as error:
                results.failed_pages += 1
                if first_error is None:
                    first_error = error

    if results.failed_pages == len(urls):
        raise RuntimeError(f"Nenhuma página de {SOURCE_LABELS[source]} pôde ser consultada.") from first_error
    if first_error is not None:
        LOGGER.warning(
            "%s: %d de %d páginas indisponíveis (%s).",
            SOURCE_LABELS[source], results.failed_pages, len(urls), type(first_error).__name__,
        )
    return results


def _collect_paginated_listings(
    source: str,
    listings: list[tuple[str, str, str]],
    parameter: str,
    pages: int,
    parse_page: Callable[[str, str, str], list[dict[str, Any]]],
    initial_urls: list[tuple[str, str, str]] | None = None,
) -> CatalogResults:
    def read_first(url: str) -> str | None:
        try:
            return fetch_html(url)
        except (OSError, ValueError):
            return None

    def page_url(listing: str, page: int) -> str:
        if source == "dramatab" and (
            listing.endswith("/pt/series") or listing.startswith("https://dramatab.com/pt/category/")
        ):
            return listing if page == 1 else f"{listing}/page/{page}"
        return _append_query_param(listing, parameter, page)

    first_urls = [page_url(listing, 1) for listing, _, _ in listings]
    first_pages = {}
    if pages > 1:
        with ThreadPoolExecutor(max_workers=len(first_urls)) as pool:
            first_pages = {
                url: html for url, html in zip(first_urls, pool.map(read_first, first_urls))
                if html is not None
            }

    urls = list(initial_urls or ())
    for listing, genre, media_type in listings:
        first_html = first_pages.get(page_url(listing, 1), "")
        limit = _published_page_limit(first_html, listing, parameter, pages)
        urls.extend((page_url(listing, page), genre, media_type) for page in range(1, limit + 1))
    return _fetch_catalog_pages(source, urls, parse_page, first_pages)


def fetch_dramadunyam(
    query: str = "",
    genre: str = "",
    media_type: str = "",
    max_pages: int = 5,
) -> list[dict[str, Any]]:
    """Fetch multiple pages (`?sayfa=1..N`) of DramaDunyam PT catalog pages in parallel."""
    pages = max(1, min(10, max_pages))
    initial_urls = []
    if media_type in CURATED_TYPES:
        base_urls = [(f"{_DRAMADUNYAM_ORIGIN}/pt/explorar/{media_type}", "")]
    else:
        base_urls = [("https://dramadunyam.com/pt/explorar/dobrado", "")]
        category = GENRE_BY_ID.get(genre, {}).get("dramadunyam")
        if category:
            base_urls.append((f"{_DRAMADUNYAM_ORIGIN}/pt/genero/{category}", genre))
        if query or not genre:
            base_urls.append((f"{_DRAMADUNYAM_ORIGIN}/pt/explorar/popular", ""))

        initial_urls = [("https://dramadunyam.com/pt/doramas-curtos-dublados", "", "dorama-curto")]

    listings = [(base, category_genre, "dorama-curto") for base, category_genre in base_urls]
    results = _collect_paginated_listings(
        "dramadunyam", listings, "sayfa", pages, parse_dramadunyam_html, initial_urls,
    )
    if media_type in CURATED_TYPES:
        for item in results:
            item["catalog_modes"] = [media_type]
    return results


def read_dramadunyam_snapshot(
    media_type: str, path: Path | None = None,
) -> tuple[str, list[dict[str, Any]]] | None:
    """Read the local copy for the selected list and accept only original series links."""
    mode = media_type if media_type in CURATED_TYPES else "general"
    prefix = _DRAMADUNYAM_ORIGIN + _DRAMADUNYAM_SERIES_PATH
    try:
        payload = json.loads((path or DRAMADUNYAM_SNAPSHOT).read_text(encoding="utf-8"))
        updated_at = date.fromisoformat(payload["updated_at"]).isoformat()
        entries = payload["catalogs"][mode]
        if not isinstance(entries, list) or not entries:
            raise ValueError("Lista salva vazia ou inválida.")
        items = []
        for entry in entries:
            title, url = entry["title"], entry["url"]
            if not isinstance(title, str) or not title.strip() or not isinstance(url, str):
                raise ValueError("Título ou endereço inválido na cópia.")
            if not url.startswith(prefix) or not _SERIES_SLUG_RE.fullmatch(urllib.parse.unquote(url[len(prefix):])):
                raise ValueError("O endereço salvo não é de uma série do DramaDunyam.")
            genres = entry.get("genres", [])
            if not isinstance(genres, list) or not all(isinstance(genre, str) for genre in genres):
                raise ValueError("Gêneros inválidos na cópia.")
            items.append({
                "title": title,
                "url": url,
                "image": dramadunyam_snapshot_cover(entry.get("image") or ""),
                "source": "dramadunyam",
                "is_dubbed": entry.get("is_dubbed") is True,
                "episodes": str(entry.get("episodes") or ""),
                "genres": genres,
                "media_type": "dorama-curto",
                "catalog_modes": [mode] if mode in CURATED_TYPES else [],
            })
        return updated_at, items
    except FileNotFoundError:
        return None
    except (OSError, ValueError, TypeError, KeyError) as exc:
        LOGGER.warning("Cópia do DramaDunyam indisponível (%s).", type(exc).__name__)
        return None


def fetch_dramatab(
    query: str = "",
    genre: str = "",
    media_type: str = "",
    max_pages: int = 5,
) -> list[dict[str, Any]]:
    """Fetch multiple pages (`?page=1..N`) of DramaTab PT search, category, and series pages in parallel."""
    pages = max(1, min(10, max_pages))
    base_urls: list[tuple[str, str, str]] = []
    if query.strip():
        q_enc = urllib.parse.quote_plus(query.strip())
        base_urls.append((f"https://dramatab.com/pt/search?q={q_enc}", "", "serie"))
        if not is_dubbed_text(query):
            base_urls.append((f"https://dramatab.com/pt/search?q={q_enc}+dublado", "", "serie"))
    if slug := GENRE_BY_ID.get(genre, {}).get("dramatab"):
        # DramaTab groups time travel and reincarnation in one category.
        catalog_genre = "" if slug == "zaman-yolculugu" else genre
        base_urls.append((f"https://dramatab.com/pt/category/{slug}", catalog_genre, "serie"))
    if not base_urls:
        base_urls.append(("https://dramatab.com/pt/search?q=dublado", "", "serie"))
        base_urls.append(("https://dramatab.com/pt/series", "", "serie"))

    return _collect_paginated_listings("dramatab", base_urls, "page", pages, parse_dramatab_html)


def search_all_sources(
    query: str = "",
    genre: str = "",
    media_type: str = "",
    dub_only: bool = False,
    max_pages: int = 5,
    source: str = "",
) -> dict[str, Any]:
    """Search the selected public catalog or combine results from all sources."""
    query = query.strip()
    requested_episode = None
    if episode_query := _EPISODE_QUERY.fullmatch(query):
        query = episode_query[1].rstrip(" :-–—")
        requested_episode = int(episode_query[2]) or None
    theme = GENRE_BY_ID.get(genre, {})
    collectors = {
        "dramadunyam": (fetch_dramadunyam, (query, genre, media_type, max_pages)),
        "dramatab": (fetch_dramatab, (query, genre, media_type, max_pages)),
        "narto": (fetch_narto, (query, genre) if theme.get("narto") else (query,)),
        "dailymotion": (fetch_dailymotion_theme, (genre,)) if genre and not query and theme else (fetch_dailymotion, (query,)),
    }
    selected = (source,) if source else tuple(collectors)
    sources_status = {
        key: {"label": SOURCE_LABELS[key], "status": "ok", "count": 0, "error": ""}
        for key in selected
    }
    collected: list[dict[str, Any]] = []
    using_dramadunyam_copy = False
    active = []
    for key in selected:
        if media_type and media_type not in SOURCE_TYPES[key]:
            sources_status[key]["status"] = "unsupported"
        elif key == "dailymotion" and not (query or genre):
            sources_status[key]["status"] = "query_required"
        elif key == "dramadunyam" and os.environ.get("DRAMADUNYAM_SNAPSHOT_ONLY") == "1":
            sources_status[key].update(
                status="error", error="O catálogo ao vivo está indisponível neste servidor.",
            )
        else:
            active.append(key)

    with ThreadPoolExecutor(max_workers=max(1, len(active))) as pool:
        futures = {}
        for key in active:
            fetch, args = collectors[key]
            futures[key] = pool.submit(fetch, *args)

        for key, fut in futures.items():
            try:
                items = fut.result()
                sources_status[key]["count"] = len(items)
                failed_pages = getattr(items, "failed_pages", 0)
                if failed_pages:
                    sources_status[key]["status"] = "partial"
                    sources_status[key]["failed_pages"] = failed_pages
                collected.extend(items)
            except Exception as exc:
                cause = exc.__cause__ or exc
                source_status = sources_status[key]
                code = "request_failed"
                if isinstance(cause, urllib.error.HTTPError):
                    source_status["upstream_status"] = cause.code
                    code = "upstream_http_error"
                    if cause.headers and cause.headers.get("cf-mitigated") == "challenge":
                        code = "verification_required"
                elif isinstance(cause, CatalogVerificationRequired):
                    code = "verification_required"
                elif isinstance(getattr(cause, "reason", cause), TimeoutError):
                    code = "timeout"
                LOGGER.warning(
                    "%s: consulta indisponível (%s, status HTTP: %s).",
                    SOURCE_LABELS[key], code, source_status.get("upstream_status", "—"),
                )
                source_status.update(
                    status="error", error="A fonte está indisponível para esta busca.", error_code=code,
                )

    dunyam_status = sources_status.get("dramadunyam")
    if dunyam_status and dunyam_status["status"] == "error":
        snapshot = read_dramadunyam_snapshot(media_type)
        if snapshot is not None:
            snapshot_date, items = snapshot
            collected.extend(items)
            dunyam_status.update(status="partial", count=len(items), snapshot_date=snapshot_date)
            using_dramadunyam_copy = True

    ranked = rank_and_filter(
        collected,
        query=query,
        genre=genre,
        media_type=media_type,
        dub_only=dub_only,
    )
    for item in ranked:
        if item["source"] == "dramadunyam" and not item["image"] and not using_dramadunyam_copy:
            prefix = _DRAMADUNYAM_ORIGIN + _DRAMADUNYAM_SERIES_PATH
            slug = urllib.parse.unquote(item["url"].removeprefix(prefix))
            if _SERIES_SLUG_RE.fullmatch(slug):
                item["image"] = DRAMADUNYAM_COVER_PATH + urllib.parse.quote(slug)

    episode_items = (
        [item for item in ranked if item["source"] != "dramadunyam"] if using_dramadunyam_copy else ranked
    )
    return {
        "results": ranked,
        "suggested_episodes": _suggest_episodes(episode_items, requested_episode) if query else [],
        "total": len(ranked),
        "dubbed_count": sum(1 for r in ranked if r["is_dubbed"]),
        "sources": sources_status,
        "narto": build_narto_links(
            query=query,
            genre=genre,
            media_type=media_type,
            prioritize_dub=True,
        ),
    }
