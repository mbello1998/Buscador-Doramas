# Buscador Unificado de Doramas Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a local Python web app in `C:\Users\Mbello\Desktop\buscador-doramas` that searches `dramadunyam.com/pt` and `dramatab.com/pt` in parallel, prioritizes dubbed PT versions, filters by direct search, genre, and type, and provides Google `site:narto-drama.com` keyword search for `narto-drama.com`.

**Architecture:** Stdlib Python `ThreadingHTTPServer` (`server.py`) orchestrates parallel HTTP SSR scrapers (`scrapers.py`) with a 10-minute TTL cache and unified ranking/filtering (`search_service.py`), serving a responsive dark-cinema web UI (`static/index.html`, `static/styles.css`, `static/app.js`).

**Tech Stack:** Python 3.x (stdlib `http.server`, `urllib.request`, `concurrent.futures`, `unittest`), HTML5, CSS3, Vanilla JS.

**Spec:** `docs/superpowers/specs/2026-12-12-buscador-doramas-design.md`

## Global Constraints
- Zero external Python dependencies (runs with `py server.py` out of the box).
- Never bypass anti-bot/Cloudflare checks on `narto-drama.com`; use Google `site:narto-drama.com` + direct browser link.
- Project lives in `C:\Users\Mbello\Desktop\buscador-doramas`.
- Update `README.md`, `CLAUDE.md`, and `AGENTS.md` with current state.

## Review Focus
- Empty query with only Genre or Type selected returns relevant catalog items instead of empty results.
- Dubbed versions (`Dublado`, `Dobrado`, `(Dublada)`) always rank above non-dubbed items even when a non-dubbed title has an earlier alphabetical/source match.
- One source timing out or returning HTTP 403/5xx does not fail the whole search; the other source's results still render with a per-source status badge.
- Special characters / accents in Portuguese queries (`coração`, `bilionário`, `ação`) are properly URL-encoded and normalized when matching locally.
- `narto-drama.com` Google search URL includes `site:narto-drama.com`, query terms, selected genre/type, and `dublado` when prioritized.

---

### Task 1: Normalization, Ranking, and Google URL Builder (`search_service.py`)

**Files:**
- Create: `C:\Users\Mbello\Desktop\buscador-doramas\search_service.py`
- Test: `C:\Users\Mbello\Desktop\buscador-doramas\tests\test_search_service.py`

**Interfaces:**
- Produces:
  - `DramaResult` dataclass / dict: `title`, `url`, `image`, `source`, `is_dubbed`, `episodes`, `genres`, `media_type`
  - `is_dubbed_text(text: str, url: str = "") -> bool`
  - `normalize_text(text: str) -> str`
  - `rank_and_filter(items: list[dict], query: str = "", genre: str = "", media_type: str = "", dub_only: bool = False) -> list[dict]`
  - `build_narto_links(query: str = "", genre: str = "", media_type: str = "", prioritize_dub: bool = True) -> dict`

- [ ] **Step 1: Write failing tests** in `tests/test_search_service.py` covering accent normalization, dubbed detection (`dublado`, `dobrado`, `(Dublada)`), dubbed-first sorting, `dub_only` filtering, genre/type filtering, deduplication by URL, and `build_narto_links`.
- [ ] **Step 2: Run `py -m unittest tests/test_search_service.py -v`** -> Expected: FAIL (`ModuleNotFoundError: No module named 'search_service'`).
- [ ] **Step 3: Implement `search_service.py`** with `GENRE_OPTIONS`, `TYPE_OPTIONS`, `normalize_text`, `is_dubbed_text`, `rank_and_filter`, and `build_narto_links`.
- [ ] **Step 4: Run `py -m unittest tests/test_search_service.py -v`** -> Expected: PASS.

### Task 2: SSR Scrapers & Parallel Aggregator (`scrapers.py`)

**Files:**
- Create: `C:\Users\Mbello\Desktop\buscador-doramas\scrapers.py`
- Test: `C:\Users\Mbello\Desktop\buscador-doramas\tests\test_scrapers.py`

**Interfaces:**
- Consumes: `search_service.is_dubbed_text`, `search_service.normalize_text`
- Produces:
  - `parse_dramadunyam_html(html: str, default_genre: str = "", default_type: str = "dorama-curto") -> list[dict]`
  - `parse_dramatab_html(html: str, default_genre: str = "", default_type: str = "serie") -> list[dict]`
  - `search_all_sources(query: str = "", genre: str = "", media_type: str = "", dub_only: bool = False) -> dict`

- [ ] **Step 1: Write failing tests** in `tests/test_scrapers.py` with realistic HTML fixtures from `dramadunyam.com/pt` (`<li><a href="/pt/serie/...">...</a> <small>(Dublada)</small>...`) and `dramatab.com/pt` (`<a href="/pt/series/..."><img src="...">...</a>`), verifying extraction of title, URL, image, episodes, and `is_dubbed`, plus parallel error isolation when one source raises an exception.
- [ ] **Step 2: Run `py -m unittest tests/test_scrapers.py -v`** -> Expected: FAIL (`ModuleNotFoundError: No module named 'scrapers'`).
- [ ] **Step 3: Implement `scrapers.py`** with `parse_dramadunyam_html`, `parse_dramatab_html`, TTL cache (600s), and `ThreadPoolExecutor` parallel fetchers.
- [ ] **Step 4: Run `py -m unittest tests/test_scrapers.py -v`** -> Expected: PASS.

### Task 3: Local HTTP Server (`server.py`) & Launcher (`iniciar.bat`)

**Files:**
- Create: `C:\Users\Mbello\Desktop\buscador-doramas\server.py`
- Create: `C:\Users\Mbello\Desktop\buscador-doramas\iniciar.bat`
- Test: `C:\Users\Mbello\Desktop\buscador-doramas\tests\test_server.py`

**Interfaces:**
- Consumes: `scrapers.search_all_sources`, `search_service.GENRE_OPTIONS`, `search_service.TYPE_OPTIONS`
- Produces: HTTP server on `127.0.0.1:8765` (configurable via `PORT` env) with `/api/meta`, `/api/search`, and static file serving from `static/`.

- [ ] **Step 1: Write failing tests** in `tests/test_server.py` spinning up the server on an ephemeral port (`0`), mocking `search_all_sources`, and verifying `GET /api/meta` and `GET /api/search?q=amor&genre=romance&dub_only=1` return valid JSON `200 OK`.
- [ ] **Step 2: Run `py -m unittest tests/test_server.py -v`** -> Expected: FAIL.
- [ ] **Step 3: Implement `server.py` and `iniciar.bat`**.
- [ ] **Step 4: Run `py -m unittest discover -s tests -v`** -> Expected: ALL PASS.

### Task 4: Web Interface (`static/index.html`, `static/styles.css`, `static/app.js`) + Visual Audit

**Files:**
- Create: `C:\Users\Mbello\Desktop\buscador-doramas\static\index.html`
- Create: `C:\Users\Mbello\Desktop\buscador-doramas\static\styles.css`
- Create: `C:\Users\Mbello\Desktop\buscador-doramas\static\app.js`

- [ ] **Step 1: Implement semantic HTML, dark-cinema CSS, and interactive JS** with direct search input, Genre pills/select, Type selector, "Priorizar Dublados" / "Só Dublados" controls, Narto-Drama Google Search bar (`site:narto-drama.com`), per-source status chips, and result cards.
- [ ] **Step 2: Run live server & verify in browser** (and apply `banca-selo-design` audit/polish if needed to ensure 8+ scores across all UI criteria).

### Task 5: Project Documentation (`README.md`, `CLAUDE.md`, `AGENTS.md`)

**Files:**
- Create: `C:\Users\Mbello\Desktop\buscador-doramas\README.md`
- Create: `C:\Users\Mbello\Desktop\buscador-doramas\CLAUDE.md`
- Create: `C:\Users\Mbello\Desktop\buscador-doramas\AGENTS.md`

- [ ] **Step 1: Write complete project documentation** detailing architecture, endpoints, how to run (`iniciar.bat` / `py server.py`), and test commands.
- [ ] **Step 2: Run full test suite (`py -m unittest discover -s tests -v`) and live smoke check**.
