"""Normalization, filtering, dubbed-first ranking, and Narto-Drama Google link builder."""

from __future__ import annotations

import re
import unicodedata
import urllib.parse
from typing import Any


GENRE_OPTIONS: list[dict[str, Any]] = [
    {"id": "", "label": "Todos os temas", "keywords": []},
    {"id": "renascimento", "label": "Renascimento", "group": "Recomeços e reviravoltas", "dramadunyam": "renascimento", "dramatab": "zaman-yolculugu", "narto": "renascimento", "keywords": ["renascimento", "renasc", "reencarn", "nova vida", "voltei a vida"]},
    {"id": "segunda-chance", "label": "Segunda chance", "group": "Recomeços e reviravoltas", "dramadunyam": "segunda-chance", "dramatab": "second-chance", "narto": "segunda-chance", "keywords": ["segunda chance", "segunda oportunidade", "segunda vez", "recomec"]},
    {"id": "vinganca", "label": "Vingança", "group": "Recomeços e reviravoltas", "dramadunyam": "vinganca", "dramatab": "revenge", "narto": "vinganca", "keywords": ["vinganca", "vingar", "contra-ataque", "revide", "troco"]},
    {"id": "ascensao-retorno", "label": "Ascensão e retorno", "group": "Recomeços e reviravoltas", "dramadunyam": "ascensao", "dramatab": "yukselis-geri-donus", "keywords": ["ascensao", "retorno do", "retorno da", "de volta ao poder", "do lixo ao luxo"], "video_term": "ascensão"},
    {"id": "identidade-secreta", "label": "Identidade secreta", "group": "Recomeços e reviravoltas", "dramadunyam": "identidade-secreta", "dramatab": "gizli-kimlik", "narto": "identidade-secreta", "keywords": ["identidade secreta", "identidade oculta", "identidade escondida", "disfarc"]},
    {"id": "mulheres-fortes", "label": "Mulheres fortes", "group": "Recomeços e reviravoltas", "dramadunyam": "heroina-forte", "dramatab": "guclu-kadin", "narto": "lideranca-feminina-forte", "keywords": ["mulher forte", "mulher poderosa", "heroina", "protagonista feminina", "empoderada"], "video_term": "heroína forte"},
    {"id": "ceo", "label": "CEO & Bilionário", "group": "Romance e família", "dramadunyam": "ceo", "dramatab": "rich-ceo", "narto": "ceo", "keywords": ["ceo", "bilion", "milion", "magnata", "presidente executivo"]},
    {"id": "romance", "label": "Romance", "group": "Romance e família", "dramadunyam": "romance", "dramatab": "romantik", "narto": "romance", "keywords": ["romance", "amor", "apaixon", "romant"]},
    {"id": "casamento", "label": "Casamento & Contrato", "group": "Romance e família", "dramadunyam": "casamento", "dramatab": "modern-ask-evlilik", "keywords": ["casamento", "esposa", "marido", "noiva", "contrato"]},
    {"id": "inimigos-amantes", "label": "De inimigos a amantes", "group": "Romance e família", "dramatab": "dusmandan-aska", "keywords": ["inimigos a amantes", "inimigos para amantes", "do odio ao amor", "inimigo virou", "rival virou"], "video_term": "do ódio ao amor"},
    {"id": "triangulo-amoroso", "label": "Triângulo amoroso", "group": "Romance e família", "dramadunyam": "triangulo-amoroso", "dramatab": "ask-ucgeni", "keywords": ["triangulo amoroso", "entre dois amores", "dividida entre"]},
    {"id": "reencontros", "label": "Reencontros", "group": "Romance e família", "dramadunyam": "reconciliacao", "dramatab": "yeniden-bulusma", "keywords": ["reencontr", "reconcili", "encontrei voce de novo"]},
    {"id": "familia", "label": "Família", "group": "Romance e família", "dramadunyam": "familia", "dramatab": "aile-dramasi", "narto": "familia", "keywords": ["familia", "mae", "filho", "filha", "trigemeos", "irmao", "irma"]},
    {"id": "gravidez-bebes", "label": "Gravidez e bebês", "group": "Romance e família", "dramadunyam": "bebe-secreto", "dramatab": "hamilelik-bebek", "keywords": ["gravidez", "gravida", "gravid", "bebe", "bebes", "gemeos", "trigemeos"]},
    {"id": "bl", "label": "BL / LGBTQ+", "group": "Romance e família", "dramatab": "bl-lgbtq", "keywords": ["bl", "lgbt", "lgbtq", "lgbtqia", "boys love"], "video_term": "boys love"},
    {"id": "mafia", "label": "Máfia", "group": "Ação, fantasia e suspense", "dramadunyam": "mafia", "dramatab": "mafya", "narto": "mafia", "keywords": ["mafia", "mafioso", "mafiosa", "chefe do crime", "don da mafia"]},
    {"id": "acao", "label": "Ação e poder", "group": "Ação, fantasia e suspense", "dramadunyam": "acao", "dramatab": "power-comeback", "keywords": ["acao", "poder", "luta", "guerra", "artes marciais"]},
    {"id": "fantasia", "label": "Fantasia e sobrenatural", "group": "Ação, fantasia e suspense", "dramadunyam": "fantasia", "dramatab": "fantasy", "narto": "fantasia", "keywords": ["fantasia", "sobrenatural", "lobisomem", "magia", "imortal", "dragao"]},
    {"id": "viagem-no-tempo", "label": "Viagem no tempo", "group": "Ação, fantasia e suspense", "dramadunyam": "viagem-no-tempo", "dramatab": "zaman-yolculugu", "narto": "viagem-no-tempo", "keywords": ["viagem no tempo", "voltei no tempo", "volta ao passado", "de volta ao passado", "voltei para o passado"]},
    {"id": "sistema", "label": "Sistema", "group": "Ação, fantasia e suspense", "dramadunyam": "sistema", "dramatab": "sistem", "narto": "sistema", "keywords": ["sistema", "sistemas"]},
    {"id": "misterio-suspense", "label": "Mistério e suspense", "group": "Ação, fantasia e suspense", "dramadunyam": "suspense", "dramatab": "gizem-gerilim", "keywords": ["suspense", "misterio", "assassinato", "investigacao"], "video_term": "suspense"},
    {"id": "historico", "label": "Histórico e de época", "group": "Ação, fantasia e suspense", "dramadunyam": "corte-real", "dramatab": "tarihi-antik", "keywords": ["historico", "de epoca", "dinastia", "imperador", "imperatriz", "corte real"], "video_term": "dorama de época"},
    {"id": "lobisomem", "label": "Lobisomem", "group": "Ação, fantasia e suspense", "dramadunyam": "lobisomem", "narto": "lobisomem", "keywords": ["lobisomem", "lobisomens", "matilha", "lycan", "lycans", "rei lobo"]},
]

QUICK_GENRES = ("renascimento", "segunda-chance", "ceo", "romance", "vinganca", "mafia", "sistema")
TYPE_OPTIONS: list[dict[str, str]] = [
    {"id": "", "label": "Todos os tipos", "google_hint": ""},
    {"id": "dorama-curto", "label": "Doramas Curtos", "google_hint": "dorama curto"},
    {"id": "serie", "label": "Séries / Episódios", "google_hint": "serie"},
    {"id": "popular", "label": "Populares / Em Alta", "google_hint": ""},
    {"id": "novo", "label": "Lançamentos / Novos", "google_hint": "novo"},
]

GENRE_BY_ID: dict[str, dict[str, Any]] = {g["id"]: g for g in GENRE_OPTIONS}
TYPE_BY_ID: dict[str, dict[str, str]] = {t["id"]: t for t in TYPE_OPTIONS}

CURATED_TYPES = frozenset(("popular", "novo"))
_GENRE_STEMS = frozenset((
    "apaixon", "romant", "bilion", "milion", "renasc", "reencarn", "recomec", "disfarc", "reencontr", "reconcili",
))
_DUB_WORDS = re.compile(r"\b(?:dublad[oa]s?|dobrad[oa]s?)\b")
_NO_DUB = re.compile(
    r"\b(?:nao|sem)\s+(?:(?:e|esta|tem|versao|audio|em)\s+)?"
    r"(?:dublad[oa]s?|dobrad[oa]s?|dublagem)\b"
)
_FOREIGN_DUB = re.compile(
    r"\b(?:dublad[oa]s?|dobrad[oa]s?|dublagem|audio)\s+(?:em\s+)?"
    r"(?:espanhol|castelhano|ingles|russo|turco|frances|italiano|chines)\b"
)
_PT_AUDIO = re.compile(r"\b(?:pt\s*br|audio\s+pt)\b")
_SUBTITLED = re.compile(r"\b(?:legendad[oa]s?|legendas?)\b")
_DUB_LABEL = rf"(?:{_DUB_WORDS.pattern}(?:\s+pt(?:\s*br)?)?|{_PT_AUDIO.pattern})"
_EDGE_DUB_LABEL = re.compile(rf"^{_DUB_LABEL}\s+|\s+{_DUB_LABEL}$")


def normalize_text(text: str) -> str:
    """Lowercase text, strip diacritics, and collapse non-alphanumeric separators."""
    if not text:
        return ""
    nfkd = unicodedata.normalize("NFKD", text)
    ascii_only = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    cleaned = re.sub(r"[^a-zA-Z0-9\s]+", " ", ascii_only.lower())
    return re.sub(r"\s+", " ", cleaned).strip()


def _title_slug(url: str) -> str:
    try:
        path = urllib.parse.urlsplit(url).path
    except ValueError:
        return ""
    return urllib.parse.unquote(path.rstrip("/").rsplit("/", 1)[-1])


def is_dubbed_text(text: str, url: str = "") -> bool:
    """Recognize Portuguese dubbing labels and reject explicit counterexamples."""
    labels = (normalize_text(text), normalize_text(_title_slug(url)))
    if any(_NO_DUB.search(label) or _FOREIGN_DUB.search(label) for label in labels):
        return False
    if any(_DUB_WORDS.search(label) for label in labels):
        return True
    return any(_PT_AUDIO.search(label) for label in labels) and not any(
        _SUBTITLED.search(label) for label in labels
    )


def _edit_distance_at_most_one(left: str, right: str) -> bool:
    """Return whether two tokens differ by at most one insertion/deletion/substitution."""
    if left == right:
        return True
    if min(len(left), len(right)) < 4:
        return False
    if len(left) == len(right):
        mismatches = [i for i, (a, b) in enumerate(zip(left, right)) if a != b]
        if len(mismatches) == 2:
            first, second = mismatches
            if second == first + 1 and left[first] == right[second] and left[second] == right[first]:
                return True  # one adjacent transposition (e.g. "amro" -> "amor")
    if abs(len(left) - len(right)) > 1:
        return False
    i = j = differences = 0
    while i < len(left) and j < len(right):
        if left[i] == right[j]:
            i += 1
            j += 1
            continue
        differences += 1
        if differences > 1:
            return False
        if len(left) > len(right):
            i += 1
        elif len(right) > len(left):
            j += 1
        else:
            i += 1
            j += 1
    if i < len(left) or j < len(right):
        differences += 1
    return differences <= 1


_SEARCH_CONNECTORS = frozenset("a ao as com da das de do dos e em na nas no nos o os para por um uma".split())


def _query_match_score(item: dict[str, Any], norm_query: str) -> tuple[int, int]:
    """Score title matches strongly, support alternate titles and tolerate small typos."""
    if not norm_query:
        return 0, 1

    title = normalize_text(item.get("title", ""))
    aliases = [normalize_text(value) for value in item.get("alternative_titles", []) if value]
    url_text = normalize_text(_title_slug(item.get("url", "")))
    title_candidates = [(title, 100), *((alias, 92) for alias in aliases)]
    candidates = [*title_candidates, (url_text, 45)]
    words = norm_query.split()
    tokens = list(dict.fromkeys(word for word in words if word not in _SEARCH_CONNECTORS)) or words
    best = 0
    exact_title = 0

    for index, (candidate, weight) in enumerate(candidates):
        if not candidate:
            continue
        if index < len(title_candidates):
            edition_title = _EDGE_DUB_LABEL.sub("", candidate) if item["is_dubbed"] else candidate
            if norm_query in (candidate, edition_title):
                exact_title = 1
                best = max(best, weight + 30)
                continue
        if candidate == norm_query:
            best = max(best, weight + 30)
            continue
        if f" {norm_query} " in f" {candidate} ":
            best = max(best, weight + 15)
            continue

        candidate_tokens = candidate.split()
        matching_positions = []
        for token in tokens:
            positions = [index for index, word in enumerate(candidate_tokens) if token == word]
            if not positions:
                positions = [index for index, word in enumerate(candidate_tokens)
                             if _edit_distance_at_most_one(token, word)]
            if positions:
                matching_positions.append(positions)
        hits = len(matching_positions)
        if len(tokens) == hits == 2:
            first, second = matching_positions
            if not any(0 < abs(left - right) <= 4 for left in first for right in second):
                continue
        if hits == len(tokens):
            best = max(best, weight + 5)
        elif hits and len(tokens) > 1:
            # Avoid returning unrelated titles just because one common query word matched.
            required_hits = (len(tokens) * 2 + 2) // 3
            if hits >= required_hits:
                best = max(best, weight - 25 + round(25 * hits / len(tokens)))

    return exact_title, best


def _matches_genre(item: dict[str, Any], genre: str) -> bool:
    if not genre:
        return True
    item_genres = [normalize_text(g) for g in item.get("genres", [])]
    if normalize_text(genre) in item_genres:
        return True
    meta = GENRE_BY_ID.get(genre)
    if not meta:
        return False
    phrases = [
        normalize_text(value)
        for value in [item.get("title", ""), _title_slug(item.get("url", "")), *item.get("alternative_titles", [])]
    ]
    for keyword in meta["keywords"]:
        hint = normalize_text(keyword)
        if keyword in _GENRE_STEMS:
            if any(word.startswith(hint) for phrase in phrases for word in phrase.split()):
                return True
        elif any(f" {hint} " in f" {phrase} " for phrase in phrases):
            return True
    return False


def _matches_type(item: dict[str, Any], media_type: str) -> bool:
    if not media_type:
        return True
    if media_type in CURATED_TYPES:
        return media_type in item["catalog_modes"]
    return item["media_type"] == media_type


_SPANISH_TITLE_WORDS = frozenset(
    "el la las los del un al en sin tras una unos unas mi mis mío mía con "
    "hijo hija hermano hermana hermanastro hermanastra prohibido prohibida tentación "
    "venganza volvió chica mujer hombre millonario multimillonario muñeca años quiero "
    "española primera primero amanecer viento incierto tardío aboga desprecios".split()
)
_PORTUGUESE_TITLE_WORDS = frozenset(
    "não eu meu minha meus minhas seu sua seus suas uma umas uns do da dos das "
    "com em e você mamãe mãe irmão irmã filho filha herdeiro herdeira proibido "
    "proibida vingança volta rainha casamento milionário bilionário".split()
)


def _is_spanish_title(title: str) -> bool:
    # Appendix markers such as "(Doblado)" appear on Portuguese titles too.
    words = set(re.findall(r"[^\W\d_]+", title.casefold()))
    spanish = len(words & _SPANISH_TITLE_WORDS)
    portuguese = len(words & _PORTUGUESE_TITLE_WORDS)
    if any(re.search(r"ñ|ci[oó]n(?:es)?$", word) for word in words):
        spanish += 2
    if any(re.search(r"[ãõç]", word) for word in words):
        portuguese += 2
    return spanish > portuguese


def rank_and_filter(
    items: list[dict[str, Any]],
    query: str = "",
    genre: str = "",
    media_type: str = "",
    dub_only: bool = False,
) -> list[dict[str, Any]]:
    """Deduplicate by URL, apply filters, and rank exact titles and dubbed editions first."""
    merged: dict[str, dict[str, Any]] = {}
    for raw in items:
        url = (raw.get("url") or "").strip()
        if not url:
            continue
        existing = merged.get(url)
        if existing is None:
            merged[url] = {
                "title": (raw.get("title") or "").strip(),
                "url": url,
                "image": raw.get("image") or "",
                "source": raw.get("source") or "",
                "is_dubbed": bool(raw.get("is_dubbed")),
                "episodes": raw.get("episodes") or "",
                "genres": list(dict.fromkeys(raw.get("genres") or [])),
                "media_type": raw.get("media_type") or "",
                "catalog_modes": list(raw.get("catalog_modes") or []),
                "alternative_titles": list(raw.get("alternative_titles") or []),
            }
        else:
            existing["is_dubbed"] = existing["is_dubbed"] or bool(raw.get("is_dubbed"))
            if not existing["image"] and raw.get("image"):
                existing["image"] = raw["image"]
            if not existing["episodes"] and raw.get("episodes"):
                existing["episodes"] = raw["episodes"]
            for g in raw.get("genres") or []:
                if g and g not in existing["genres"]:
                    existing["genres"].append(g)
            for mode in raw.get("catalog_modes") or []:
                if mode not in existing["catalog_modes"]:
                    existing["catalog_modes"].append(mode)
            for title in raw.get("alternative_titles") or []:
                if title and title not in existing["alternative_titles"]:
                    existing["alternative_titles"].append(title)

    norm_query = normalize_text(query)
    scored: list[tuple[tuple[int, int, int, int, str], dict[str, Any]]] = []
    for position, item in enumerate(merged.values()):
        if _is_spanish_title(item["title"]):
            continue
        if dub_only and not item["is_dubbed"]:
            continue
        if not _matches_genre(item, genre):
            continue
        if not _matches_type(item, media_type):
            continue
        exact_title, q_score = _query_match_score(item, norm_query)
        if not q_score:
            continue
        dub_priority = 1 if item["is_dubbed"] else 0
        has_image = 1 if item["image"] else 0
        order = position if media_type in CURATED_TYPES else -has_image
        sort_key = (-exact_title, -dub_priority, -q_score, order, normalize_text(item["title"]))
        scored.append((sort_key, item))

    scored.sort(key=lambda pair: pair[0])
    results = []
    seen_editions = set()
    for _, item in scored:
        edition = (
            item["source"], normalize_text(item["title"]), item["image"],
            item["is_dubbed"], item["episodes"],
        )
        if item["image"]:
            if edition in seen_editions:
                continue
            seen_editions.add(edition)
        results.append(item)
    return results


NARTO_ORIGIN = "https://edge.narto-drama.com"


def build_narto_links(
    query: str = "",
    genre: str = "",
    media_type: str = "",
    prioritize_dub: bool = True,
) -> dict[str, str]:
    """Build links for the public Narto-Drama search and the Google fallback."""
    query = query.strip()
    search_params = urllib.parse.urlencode({"lang": "pt-PT", "q": query})
    search_url = f"{NARTO_ORIGIN}/search?{search_params}" if query else f"{NARTO_ORIGIN}/?lang=pt-PT"

    parts = ["site:narto-drama.com"]
    if query:
        parts.append(query)
    if genre and genre in GENRE_BY_ID and GENRE_BY_ID[genre]["label"] != "Todos os gêneros":
        parts.append(GENRE_BY_ID[genre]["label"].split("&")[0].strip().lower())
    if media_type and media_type in TYPE_BY_ID and TYPE_BY_ID[media_type]["google_hint"]:
        parts.append(TYPE_BY_ID[media_type]["google_hint"])
    if prioritize_dub:
        parts.append("dublado")

    google_query = " ".join(parts)
    google_url = f"https://www.google.com/search?q={urllib.parse.quote_plus(google_query)}"
    return {
        "search_url": search_url,
        "google_query": google_query,
        "google_url": google_url,
        "direct_url": "https://narto-drama.com/",
    }
