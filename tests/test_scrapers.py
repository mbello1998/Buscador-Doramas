import json
import os
import unittest
import sys
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scrapers import (
    _FETCHES_IN_PROGRESS,
    fetch_dailymotion,
    fetch_html,
    fetch_dramadunyam,
    fetch_dramadunyam_cover,
    fetch_dramatab,
    fetch_narto,
    parse_dramadunyam_html,
    parse_dramatab_html,
    parse_narto_html,
    search_all_sources,
)
from exportar_dramadunyam import export_snapshot, refresh_covers


DRAMADUNYAM_FIXTURE = """
<ul>
  <li><a href="/pt/serie/dublado-trigemeos-fazendo-a-mamae-se-casar">Trigêmeos: Fazendo a Mamãe se Casar</a> <small>(Dublada)</small> <small>· 75 episódios</small></li>
  <li><a href="/pt/serie/amor-oculto">Amor Oculto</a> <small>· 42 episódios</small></li>
</ul>
"""

DRAMATAB_FIXTURE = """
<ul>
  <li>
    <a class="flex items-center gap-3 group" href="/pt/series/amor-a-sombradublado-fpcbjv">
      <span><img src="https://static.example.com/amor-sombra.webp" alt=""></span>
      <div><span>Amor à Sombra (Dublado)</span><span>60 eps</span></div>
    </a>
  </li>
  <li>
    <a class="flex items-center gap-3 group" href="/pt/series/amor-alem-das-regras-efdkyg">
      <span><img src="https://static.example.com/amor-regras.webp" alt=""></span>
      <div><span>Amor Além das Regras</span></div>
    </a>
  </li>
</ul>
"""


NARTO_FIXTURE = """
<script type="application/ld+json">
{
  "@type": "CollectionPage",
  "mainEntity": {
    "@type": "ItemList",
    "itemListElement": [
      {
        "name": "Amor rebelde",
        "url": "/detail/watch/amor-rebelde?lang=pt-PT",
        "image": "https://img.nartodrama-api.online/poster/180478.jpg"
      },
      {
        "name": "(Dobrado)Amor rebelde",
        "url": "/detail/watch/dobrado-amor-rebelde?lang=pt-PT",
        "image": "/assets/poster/111918.jpg"
      },
      { "name": "Outra página", "url": "https://example.org/detail/watch/outro" }
    ]
  }
}
</script>
"""


class TestScrapers(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.snapshot_path = Path(directory) / "dramadunyam.json"
        self.enterContext(patch("scrapers.DRAMADUNYAM_SNAPSHOT", self.snapshot_path))
        self.enterContext(patch.dict(os.environ, {"DRAMADUNYAM_SNAPSHOT_ONLY": "0"}))

    def test_dramadunyam_uses_saved_catalog_without_loading_live_details(self):
        url = "https://dramadunyam.com/pt/serie/amor-rebelde"
        cover = "https://dramadunyam.com/covers/native-amor-rebelde.webp"
        item = {"title": "Amor Rebelde", "url": url, "image": cover, "is_dubbed": True, "genres": ["romance"]}
        self.snapshot_path.write_text(json.dumps({
            "updated_at": "2026-12-14", "catalogs": {"popular": [item]},
        }), encoding="utf-8")
        with (
            patch("scrapers.fetch_dramadunyam", side_effect=TimeoutError),
            patch("scrapers.fetch_html") as fetch_html,
            self.assertLogs("scrapers", level="WARNING"),
        ):
            response = search_all_sources(
                query="amor rebelde", genre="romance", media_type="popular",
                source="dramadunyam", dub_only=True,
            )
        self.assertEqual(response["sources"]["dramadunyam"]["snapshot_date"], "2026-12-14")
        self.assertEqual(response["sources"]["dramadunyam"]["status"], "partial")
        self.assertEqual([(r["url"], r["image"]) for r in response["results"]], [(url, cover)])
        self.assertEqual(response["suggested_episodes"], [])
        fetch_html.assert_not_called()

    def test_snapshot_only_uses_the_file_and_rejects_external_links(self):
        item = {"title": "Amor Rebelde", "url": "https://other.test/pt/serie/amor-rebelde"}
        self.snapshot_path.write_text(json.dumps({
            "updated_at": "2026-12-14", "catalogs": {"general": [item]},
        }), encoding="utf-8")
        with (
            patch.dict(os.environ, {"DRAMADUNYAM_SNAPSHOT_ONLY": "1"}),
            patch("scrapers.fetch_dramadunyam") as fetch,
            self.assertLogs("scrapers", level="WARNING"),
        ):
            invalid = search_all_sources(source="dramadunyam")
            self.assertEqual(invalid["sources"]["dramadunyam"]["status"], "error")
            self.assertEqual(invalid["results"], [])
            item["url"] = "https://dramadunyam.com/pt/serie/amor-rebelde"
            item["image"] = "https://other.test/covers/poster.webp"
            self.snapshot_path.write_text(json.dumps({
                "updated_at": "2026-12-14", "catalogs": {"general": [item]},
            }), encoding="utf-8")
            valid = search_all_sources(source="dramadunyam")
            self.assertEqual(valid["total"], 1)
            self.assertEqual(valid["sources"]["dramadunyam"]["snapshot_date"], "2026-12-14")
            self.assertEqual(valid["results"][0]["image"], "")
        fetch.assert_not_called()

    @patch("exportar_dramadunyam.read_dramadunyam_cover")
    def test_snapshot_cover_refresh_reads_each_title_once_and_keeps_catalog_date(self, read_cover):
        item = {"title": "Amor Rebelde", "url": "https://dramadunyam.com/pt/serie/amor-rebelde"}
        cover = "https://dramadunyam.com/covers/k/amor-rebelde-480.webp"
        read_cover.return_value = cover
        modes = ("general", "popular", "novo")
        self.snapshot_path.write_text(json.dumps({
            "updated_at": "2026-12-14", "catalogs": {mode: [item] for mode in modes},
        }), encoding="utf-8")

        self.assertEqual(refresh_covers(self.snapshot_path), (1, 1))
        self.assertEqual(refresh_covers(self.snapshot_path), (1, 1))
        data = json.loads(self.snapshot_path.read_text(encoding="utf-8"))
        self.assertEqual(data["updated_at"], "2026-12-14")
        self.assertEqual([data["catalogs"][mode][0]["image"] for mode in modes], [cover] * 3)
        read_cover.assert_called_once_with("amor-rebelde")

    @patch("exportar_dramadunyam.read_dramadunyam_cover")
    def test_snapshot_cover_refresh_stops_on_rate_limit_and_preserves_validated_covers(self, read_cover):
        entries = [
            {"title": slug, "url": f"https://dramadunyam.com/pt/serie/{slug}"}
            for slug in ("amor", "rebelde", "alianca")
        ]
        cover = "https://dramadunyam.com/covers/k/amor-480.webp"
        read_cover.side_effect = [cover, HTTPError(entries[1]["url"], 429, "Limite", {}, None)]
        self.snapshot_path.write_text(json.dumps({
            "updated_at": "2026-12-14", "catalogs": {mode: entries for mode in ("general", "popular", "novo")},
        }), encoding="utf-8")
        with self.assertRaises(HTTPError):
            refresh_covers(self.snapshot_path)
        self.assertEqual(read_cover.call_count, 2)
        data = json.loads(self.snapshot_path.read_text(encoding="utf-8"))
        self.assertEqual([entry.get("image") for entry in data["catalogs"]["general"]], [cover, None, None])

    @patch("exportar_dramadunyam.fetch_dramadunyam", side_effect=TimeoutError)
    def test_snapshot_export_preserves_previous_copy_if_source_fails(self, _fetch):
        self.snapshot_path.write_text("cópia anterior", encoding="utf-8")
        with self.assertRaises(TimeoutError):
            export_snapshot(self.snapshot_path, 1)
        self.assertEqual(self.snapshot_path.read_text(encoding="utf-8"), "cópia anterior")

    def test_parse_dramadunyam_html_extracts_dubbed_and_episodes(self):
        items = parse_dramadunyam_html(DRAMADUNYAM_FIXTURE, default_genre="romance", default_type="dorama-curto")
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0]["title"], "Trigêmeos: Fazendo a Mamãe se Casar")
        self.assertEqual(items[0]["url"], "https://dramadunyam.com/pt/serie/dublado-trigemeos-fazendo-a-mamae-se-casar")
        self.assertTrue(items[0]["is_dubbed"])
        self.assertEqual(items[0]["episodes"], "75")
        self.assertEqual(items[0]["source"], "dramadunyam")
        self.assertFalse(items[1]["is_dubbed"])
        self.assertEqual(items[1]["episodes"], "42")

    def test_parse_dramatab_html_extracts_title_image_and_dub_flag(self):
        items = parse_dramatab_html(DRAMATAB_FIXTURE, default_genre="romance", default_type="serie")
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0]["url"], "https://dramatab.com/pt/series/amor-a-sombradublado-fpcbjv")
        self.assertEqual(items[0]["image"], "https://static.example.com/amor-sombra.webp")
        self.assertTrue(items[0]["is_dubbed"])
        self.assertEqual(items[0]["source"], "dramatab")
        self.assertFalse(items[1]["is_dubbed"])

    def test_dramatab_does_not_treat_pagination_as_a_title(self):
        page = DRAMATAB_FIXTURE + '<a href="/pt/series/page/2">2</a>'
        self.assertEqual(len(parse_dramatab_html(page)), 2)

    def test_drama_tab_uses_lazy_cover_instead_of_flag_or_placeholder(self):
        items = parse_dramatab_html(
            '<a href="/pt/series/amor"><img src="/flags/pt.svg">'
            '<img src="/placeholder.png" data-src="/covers/amor.webp?x=1&amp;y=2">'
            'Amor</a>'
        )
        self.assertEqual(items[0]["image"], "https://dramatab.com/covers/amor.webp?x=1&y=2")

    @patch("scrapers.fetch_html")
    def test_title_cover_comes_from_metadata_and_rejects_invalid_slug(self, mock_fetch):
        mock_fetch.return_value = (
            '<meta property="og:image" content="/logo-128.png">'
            '<meta content="/covers/amor.webp" name="twitter:image">'
        )
        self.assertEqual(fetch_dramadunyam_cover("amor"), "https://dramadunyam.com/covers/amor.webp")
        self.assertEqual(fetch_dramadunyam_cover("../outra-pagina"), "")
        mock_fetch.assert_called_once_with("https://dramadunyam.com/pt/serie/amor", timeout=4)

    @patch("scrapers.fetch_dailymotion", return_value=[])
    @patch("scrapers.fetch_narto", return_value=[])
    @patch("scrapers.fetch_dramatab", return_value=[])
    @patch("scrapers.fetch_dramadunyam")
    def test_ranked_drama_dunyam_results_have_lazy_cover_links(self, mock_dunyam, _mock_tab, _mock_narto, _mock_dm):
        mock_dunyam.return_value = parse_dramadunyam_html(DRAMADUNYAM_FIXTURE)
        response = search_all_sources(query="amor oculto")
        self.assertEqual(response["total"], 1)
        self.assertEqual(response["results"][0]["image"], "/api/cover/dramadunyam/amor-oculto")

    @patch("scrapers.fetch_dailymotion", side_effect=TimeoutError)
    @patch("scrapers.fetch_narto", side_effect=TimeoutError("Narto indisponível"))
    @patch("scrapers.fetch_dramatab")
    @patch("scrapers.fetch_dramadunyam")
    def test_search_all_sources_isolates_source_errors_and_prioritizes_dubbed(self, mock_dd, mock_dt, _mock_narto, _mock_dm):
        mock_dd.side_effect = RuntimeError("timeout")
        mock_dt.return_value = [
            {
                "title": "Amor Além das Regras",
                "url": "https://dramatab.com/pt/series/amor-alem-das-regras-efdkyg",
                "image": "",
                "source": "dramatab",
                "is_dubbed": False,
                "episodes": "",
                "genres": ["romance"],
                "media_type": "serie",
            },
            {
                "title": "Amor à Sombra (Dublado)",
                "url": "https://dramatab.com/pt/series/amor-a-sombradublado-fpcbjv",
                "image": "https://static.example.com/amor-sombra.webp",
                "source": "dramatab",
                "is_dubbed": True,
                "episodes": "",
                "genres": ["romance"],
                "media_type": "serie",
            },
        ]
        res = search_all_sources(query="amor", genre="romance", media_type="", dub_only=False, max_pages=3)
        self.assertEqual(len(res["results"]), 2)
        self.assertTrue(res["results"][0]["is_dubbed"])
        self.assertEqual(res["sources"]["dramadunyam"]["status"], "error")
        self.assertEqual(res["sources"]["dramatab"]["status"], "ok")
        self.assertEqual(res["sources"]["narto"]["status"], "error")
        self.assertEqual(res["sources"]["dailymotion"]["status"], "error")
        self.assertIn("site%3Anarto-drama.com", res["narto"]["google_url"])

    def test_parse_narto_uses_title_cover_and_dubbing_metadata(self):
        first, dubbed = parse_narto_html(NARTO_FIXTURE)
        self.assertEqual(first["title"], "Amor rebelde")
        self.assertEqual(first["source"], "narto")
        self.assertEqual(first["image"], "https://img.nartodrama-api.online/poster/180478.jpg")
        self.assertFalse(first["is_dubbed"])
        self.assertTrue(dubbed["is_dubbed"])
        self.assertEqual(dubbed["image"], "https://edge.narto-drama.com/assets/poster/111918.jpg")

    @patch("scrapers.fetch_html")
    def test_narto_empty_results_are_distinct_from_unreadable_pages(self, mock_fetch):
        mock_fetch.side_effect = [
            '<script type="application/ld+json">{"@type":"CollectionPage",'
            '"mainEntity":{"@type":"ItemList","itemListElement":[]}}</script>',
            "<html><title>Loading</title></html>",
        ]
        self.assertEqual(fetch_narto("Coração & Fé"), [])
        mock_fetch.assert_called_once_with(
            "https://edge.narto-drama.com/search?lang=pt-PT&q=Cora%C3%A7%C3%A3o+%26+F%C3%A9",
            timeout=7,
        )
        with self.assertRaisesRegex(ValueError, "Narto-Drama"):
            fetch_narto("Amor rebelde")

    @patch("scrapers.fetch_dailymotion", return_value=[])
    @patch("scrapers.fetch_dramadunyam", return_value=[])
    @patch("scrapers.fetch_dramatab")
    @patch("scrapers.fetch_narto")
    def test_unified_search_includes_narto_and_applies_the_dub_filter(self, mock_narto, mock_dt, _mock_dd, _mock_dm):
        mock_narto.return_value = parse_narto_html(NARTO_FIXTURE)
        mock_dt.return_value = parse_dramatab_html(
            '<a href="/pt/series/amor-rebelde">Amor rebelde</a>'
        )
        response = search_all_sources(query="Amor rebelde")
        mock_narto.assert_called_once_with("Amor rebelde")
        self.assertCountEqual([item["source"] for item in response["results"]], ["narto", "dramatab", "narto"])
        self.assertTrue(response["results"][0]["is_dubbed"])
        self.assertEqual(response["sources"]["narto"]["count"], 2)
        response = search_all_sources(query="Amor rebelde", dub_only=True)
        self.assertEqual([item["title"] for item in response["results"]], ["(Dobrado)Amor rebelde"])

    @patch("scrapers.fetch_dramadunyam", return_value=[])
    @patch("scrapers.fetch_dramatab", return_value=[])
    @patch("scrapers.fetch_narto")
    @patch("scrapers.fetch_html", return_value="")
    @patch("scrapers._fetch_text")
    def test_dailymotion_video_shares_search_results_and_respects_dubbing(self, fetch, _detail, narto, _tab, _dunyam):
        narto.return_value = [{"title": "Coração Rebelde", "url": "https://edge.narto-drama.com/detail/watch/rebelde", "source": "narto"}]
        fetch.return_value = json.dumps({"list": [
            {"id": "x123", "title": "Coração Rebelde (Dublado PTBR)", "language": "pt", "thumbnail_360_url": "https://s1.dmcdn.net/v/video/x360"},
            {"id": "x234", "title": "Coração Rebelde", "vertical_thumbnail_360_url": "https://s1.dmcdn.net/v/poster/x360"},
            {"id": "x345", "title": "Coração Rebelde", "language": "es"},
            {"id": "../outside", "title": "Coração Rebelde"},
            {"id": "x456", "title": "Antes de Coração Rebelde (Dublado)", "language": "pt"},
        ]})
        response = search_all_sources(query=" Coração Rebelde ")
        self.assertEqual(response["total"], 4)
        video = response["results"][0]
        self.assertEqual(video["url"], "https://www.dailymotion.com/video/x123")
        self.assertEqual(video["image"], "https://s1.dmcdn.net/v/video/x360")
        self.assertEqual(response["results"][-1]["url"], "https://www.dailymotion.com/video/x456")
        self.assertEqual(parse_qs(urlsplit(fetch.call_args.args[0]).query)["search"], ["Coração Rebelde"])
        filtered = search_all_sources(query="Coração Rebelde", source="dailymotion", dub_only=True)
        self.assertEqual(filtered["results"], [video, response["results"][-1]])

    @patch("scrapers.fetch_dailymotion")
    def test_dailymotion_requires_a_title_and_reports_unsupported_types(self, fetch):
        self.assertEqual(search_all_sources(source="dailymotion")["sources"]["dailymotion"]["status"], "query_required")
        result = search_all_sources(query="amor", source="dailymotion", media_type="popular")
        self.assertEqual(result["sources"]["dailymotion"]["status"], "unsupported")
        fetch.assert_not_called()

    @patch("scrapers._fetch_text")
    def test_dailymotion_can_browse_a_theme_without_a_title(self, fetch):
        fetch.return_value = json.dumps({"list": [
            {"id": "x1", "title": "A rainha da máfia (Dublado)", "channel": "shortfilms"},
            {"id": "x2", "title": "Notícias sobre a máfia (Dublado)", "channel": "news"},
            {"id": "x3", "title": "Máfia: trailer (Dublado)", "channel": "shortfilms"},
        ]})
        response = search_all_sources(genre="mafia", source="dailymotion")
        self.assertEqual(parse_qs(urlsplit(fetch.call_args.args[0]).query)["search"], ["mafia dublado"])
        self.assertEqual([item["url"] for item in response["results"]], ["https://www.dailymotion.com/video/x1"])

    @patch("scrapers._series_episodes", return_value=[])
    @patch("scrapers.fetch_html")
    def test_narto_recognizes_published_theme_even_when_it_is_absent_from_the_title(self, fetch, _episodes):
        fetch.return_value = NARTO_FIXTURE
        themed_titles = fetch_narto(genre="renascimento")
        self.assertTrue(themed_titles)
        self.assertEqual(themed_titles[0]["genres"], ["renascimento"])
        fetch.assert_called_once_with("https://edge.narto-drama.com/tag/renascimento?lang=pt-PT", timeout=7)
        response = search_all_sources(query="amor rebelde", genre="renascimento", source="narto")
        self.assertTrue(response["results"])
        self.assertTrue(all("renascimento" in item["genres"] for item in response["results"]))

    @patch("scrapers._fetch_text")
    def test_dailymotion_short_query_adds_matching_dubbed_dramas(self, fetch):
        generic = {"id": "x1", "title": "Sistema Previdenciário", "language": "pt"}
        drama = {"id": "x2", "title": "O Sistema do Amor Errado (Dublado PTBR)", "language": "pt"}
        fetch.side_effect = [
            json.dumps({"list": [generic]}),
            json.dumps({"list": [generic, drama, {"id": "x3", "title": "Amor Rebelde (Dublado)"}]}),
        ]
        response = search_all_sources(query="sistema", source="dailymotion")
        self.assertEqual([item["title"] for item in response["results"]], [drama["title"], generic["title"]])
        searches = [parse_qs(urlsplit(call.args[0]).query)["search"][0] for call in fetch.call_args_list]
        self.assertEqual(searches, ["sistema", "sistema dublado"])

    @patch("scrapers._fetch_text", side_effect=[
        '{"list": [{"id":"x1","title":"Sistema de Romance"}]}', TimeoutError,
    ])
    def test_dailymotion_keeps_initial_matches_when_supplement_fails(self, _fetch):
        result = search_all_sources(query="sistema", source="dailymotion")
        self.assertEqual(result["sources"]["dailymotion"]["status"], "ok")
        self.assertEqual([item["title"] for item in result["results"]], ["Sistema de Romance"])

    @patch("scrapers._fetch_text", side_effect=['{"list": []}', '{"list": []}', '{"error": {}}'])
    def test_dailymotion_empty_results_are_distinct_from_invalid_responses(self, _fetch):
        self.assertEqual(fetch_dailymotion("amor"), [])
        with self.assertRaisesRegex(ValueError, "Dailymotion"):
            fetch_dailymotion("amor")

    @patch("scrapers._fetch_text")
    def test_dailymotion_uses_second_page_for_sparse_search(self, fetch):
        fetch.side_effect = [
            '{"list": [], "has_more": true}',
            '{"list": [{"id": "x1", "title": "O sistema do amor errado"}]}',
        ]
        result = fetch_dailymotion("sistema do amor errado")
        self.assertEqual([item["title"] for item in result], ["O sistema do amor errado"])
        self.assertEqual(parse_qs(urlsplit(fetch.call_args.args[0]).query)["page"], ["2"])

    @patch("scrapers.fetch_html")
    def test_narto_reads_advertised_second_page_and_preserves_first_on_failure(self, fetch):
        page = NARTO_FIXTURE + '<link rel="next" href="/search?page=2">'
        fetch.side_effect = [page, TimeoutError]
        results = fetch_narto("amor")
        self.assertTrue(results)
        self.assertEqual(results.failed_pages, 1)
        self.assertEqual(parse_qs(urlsplit(fetch.call_args.args[0]).query)["page"], ["2"])

    @patch("scrapers.fetch_html")
    @patch("scrapers.fetch_dramatab")
    def test_episode_query_uses_the_title_and_verified_series_links(self, catalog, detail):
        series = "https://dramatab.com/pt/series/amor-rebelde"
        catalog.return_value = [{"title": "Amor Rebelde", "source": "dramatab", "url": series}]
        detail.return_value = (
            f'<a href="{series}/episode-1">Episódio 1</a>'
            f'<a href="{series}/episode-3">Episódio 3</a>'
            f'<a href="{series}/episode-3">Episódio 3</a>'
            '<a href="/pt/series/outra-serie/episode-3">Outra série</a>'
            '<a href="https://outro.test/pt/series/amor-rebelde/episode-3">Outro site</a>'
        )
        response = search_all_sources(query="Amor rebelde episódio 3", source="dramatab")
        self.assertEqual(catalog.call_args.args[0], "Amor rebelde")
        self.assertEqual([item["url"] for item in response["suggested_episodes"]],
                         [f"{series}/episode-3", f"{series}/episode-1"])
        self.assertEqual(search_all_sources(source="dramatab")["suggested_episodes"], [])
        detail.assert_called_once_with(series, timeout=4)

    @patch("scrapers.fetch_dailymotion")
    def test_dailymotion_suggests_episode_ranges_but_not_total_counts(self, fetch):
        fetch.return_value = [
            {"title": "Amor Rebelde episodes-001-034", "url": "https://www.dailymotion.com/video/x1",
             "source": "dailymotion"},
            {"title": "Amor Rebelde 60 episódios", "url": "https://www.dailymotion.com/video/x2",
             "source": "dailymotion"},
        ]
        result = search_all_sources(query="Amor rebelde ep 5", source="dailymotion")
        self.assertEqual([(item["start"], item["end"]) for item in result["suggested_episodes"]], [(1, 34)])

    @patch("scrapers.fetch_dramadunyam")
    @patch("scrapers.fetch_dramatab")
    @patch("scrapers.fetch_narto")
    def test_search_in_one_catalog_skips_the_others_and_drops_spanish_titles(self, narto, tab, dunyam):
        narto.return_value = parse_narto_html(NARTO_FIXTURE) + [
            {"title": title, "url": f"https://edge.narto-drama.com/detail/watch/title-{index}", "source": "narto"}
            for index, title in enumerate([
                "El rebelde y la modelo (Doblado)",
                "La flor rebelde del duque",
                "Tentación de mi hermanastro rebelde",
                "(Doblado) Amor entre destinos rebeldes",
            ])
        ]
        result = search_all_sources(query="rebelde", source="narto")
        self.assertEqual(list(result["sources"]), ["narto"])
        self.assertCountEqual(
            [item["title"] for item in result["results"]],
            ["Amor rebelde", "(Dobrado)Amor rebelde", "(Doblado) Amor entre destinos rebeldes"],
        )
        narto.assert_called_once_with("rebelde")
        tab.assert_not_called()
        dunyam.assert_not_called()

    def test_dramadunyam_json_ld_ignores_unrelated_destinations(self):
        html = """
        <script type="application/ld+json">
        {"mainEntity":{"itemListElement":[
          {"name":"Amor Oculto","url":"/pt/serie/amor-oculto"},
          {"name":"Fora do catálogo","url":"https://example.org/pt/serie/outro"},
          {"name":"Caminho fora do catálogo","url":"https://dramadunyam.com/pt/explorar/popular"}
        ]}}
        </script>
        """
        items = parse_dramadunyam_html(html)
        self.assertEqual([x["url"] for x in items], ["https://dramadunyam.com/pt/serie/amor-oculto"])

    def test_drama_tab_rating_badge_is_not_part_of_the_title(self):
        for title in ("<h2>Amor Oculto</h2>", "<span>Amor Oculto</span>"):
            with self.subTest(title=title):
                html = (
                    '<a href="/pt/series/amor">' + title
                    + '<span class="score"><svg><path /></svg>9.0</span></a>'
                )
                self.assertEqual(parse_dramatab_html(html)[0]["title"], "Amor Oculto")

    @patch("scrapers.fetch_html", side_effect=ValueError("A fonte exibiu uma página de verificação."))
    def test_cover_verification_page_uses_the_cover_fallback(self, _fetch):
        self.assertEqual(fetch_dramadunyam_cover("amor"), "")

    @patch("scrapers.fetch_html")
    def test_page_without_catalog_is_an_error_unless_empty_state_is_explicit(self, fetch):
        fetch.return_value = '<script>const empty = "Nenhum resultado encontrado";</script><p>Carregando</p>'
        with self.assertLogs("scrapers", level="WARNING"):
            unreadable = search_all_sources(query="amor", source="dramatab", max_pages=1)
        self.assertEqual(unreadable["sources"]["dramatab"]["status"], "error")
        fetch.return_value = "<p>Nenhum resultado encontrado para este título.</p>"
        empty = search_all_sources(query="amor", source="dramatab", max_pages=1)
        self.assertEqual(empty["sources"]["dramatab"]["status"], "ok")
        self.assertEqual(empty["results"], [])

    @patch("scrapers.fetch_html", side_effect=TimeoutError("tempo limite"))
    def test_page_failures_mark_dramadunyam_and_dramatab_as_errors(self, _fetch):
        with self.assertLogs("scrapers", level="WARNING"):
            response = search_all_sources(max_pages=1)
        self.assertEqual(response["total"], 0)
        self.assertEqual({key: state["status"] for key, state in response["sources"].items()}, {
            "dramadunyam": "error", "dramatab": "error", "narto": "error", "dailymotion": "query_required",
        })
        self.assertEqual(response["sources"]["dramadunyam"]["error_code"], "timeout")

    @patch("scrapers.urllib.request.urlopen")
    def test_catalog_reports_upstream_challenge_without_exposing_response_text(self, urlopen):
        urlopen.side_effect = HTTPError(
            "https://dramadunyam.com/pt/explorar/popular", 403, "Private upstream message",
            {"cf-mitigated": "challenge"}, None,
        )
        with self.assertLogs("scrapers", level="WARNING") as logs:
            response = search_all_sources(source="dramadunyam", media_type="popular", max_pages=1)
        status = response["sources"]["dramadunyam"]
        self.assertEqual(status["status"], "error")
        self.assertEqual(status["error_code"], "verification_required")
        self.assertEqual(status["upstream_status"], 403)
        self.assertNotIn("Private upstream message", json.dumps(response) + "\n".join(logs.output))

    @patch("scrapers.fetch_html")
    def test_successful_pages_survive_partial_catalog_failure(self, fetch):
        def respond(url):
            if "sayfa=2" in url:
                raise TimeoutError("tempo limite")
            return DRAMADUNYAM_FIXTURE

        fetch.side_effect = respond
        with self.assertLogs("scrapers", level="WARNING"):
            response = search_all_sources(source="dramadunyam", max_pages=2)
        self.assertEqual(response["sources"]["dramadunyam"]["status"], "partial")
        self.assertEqual(response["sources"]["dramadunyam"]["failed_pages"], 2)
        self.assertEqual(response["total"], 2)

    @patch("scrapers.fetch_narto")
    def test_unavailable_type_is_reported_without_querying_narto(self, fetch):
        response = search_all_sources(source="narto", media_type="serie")
        self.assertEqual(response["sources"]["narto"]["status"], "unsupported")
        self.assertEqual(response["results"], [])
        fetch.assert_not_called()

    @patch("scrapers.fetch_html")
    def test_curated_dramadunyam_uses_only_the_selected_listing_and_advertised_pages(self, fetch):
        fetch.return_value = DRAMADUNYAM_FIXTURE + '<a href="/pt/explorar/popular?sayfa=2">2</a>'
        result = search_all_sources(media_type="popular", source="dramadunyam", max_pages=5)
        self.assertEqual(result["total"], 2)
        self.assertEqual({call.args[0] for call in fetch.call_args_list}, {
            "https://dramadunyam.com/pt/explorar/popular?sayfa=1",
            "https://dramadunyam.com/pt/explorar/popular?sayfa=2",
        })

    @patch("scrapers.fetch_html", return_value=DRAMATAB_FIXTURE)
    def test_drama_tab_browses_series_using_published_page_paths(self, fetch):
        fetch_dramatab(max_pages=2)
        urls = {call.args[0] for call in fetch.call_args_list}
        self.assertIn("https://dramatab.com/pt/series", urls)
        self.assertIn("https://dramatab.com/pt/series/page/2", urls)
        self.assertNotIn("https://dramatab.com/pt/series?page=2", urls)

    @patch.dict("scrapers._HTML_CACHE", clear=True)
    @patch("scrapers.urllib.request.urlopen")
    def test_overlapping_reads_share_one_download(self, open_page):
        url = "https://fixtures.example/concurrent-catalog"
        started, joined, release = Event(), Event(), Event()

        def read(_limit):
            started.set()
            if not release.wait(5):
                raise TimeoutError("o teste não liberou a resposta")
            return b"<html>catalog</html>"

        open_page.return_value.__enter__.return_value.read.side_effect = read
        with ThreadPoolExecutor(max_workers=2) as pool:
            owner = pool.submit(fetch_html, url)
            try:
                self.assertTrue(started.wait(5))
                pending = _FETCHES_IN_PROGRESS[url]
                wait_for_result = pending.result

                def wait_shared(*, timeout):
                    joined.set()
                    return wait_for_result(timeout=timeout)

                with patch.object(pending, "result", side_effect=wait_shared):
                    waiter = pool.submit(fetch_html, url)
                    self.assertTrue(joined.wait(5))
                    release.set()
                    self.assertEqual(waiter.result(5), owner.result(5))
            finally:
                release.set()
        open_page.assert_called_once()

    @patch("scrapers.fetch_html")
    def test_fetch_dramadunyam_requests_multiple_sayfa_pages(self, mock_fetch):
        mock_fetch.return_value = DRAMADUNYAM_FIXTURE
        fetch_dramadunyam(query="amor", genre="romance", media_type="", max_pages=3)
        called_urls = [c.args[0] for c in mock_fetch.call_args_list]
        self.assertTrue(any("sayfa=1" in u for u in called_urls))
        self.assertTrue(any("sayfa=2" in u for u in called_urls))
        self.assertTrue(any("sayfa=3" in u for u in called_urls))

    @patch("scrapers.fetch_html")
    def test_fetch_dramatab_requests_multiple_page_params(self, mock_fetch):
        mock_fetch.return_value = DRAMATAB_FIXTURE
        fetch_dramatab(query="amor", genre="", media_type="", max_pages=3)
        called_urls = [c.args[0] for c in mock_fetch.call_args_list]
        self.assertTrue(any("page=1" in u for u in called_urls))
        self.assertTrue(any("page=2" in u for u in called_urls))
        self.assertTrue(any("page=3" in u for u in called_urls))

    @patch("scrapers.fetch_html")
    def test_dramatab_theme_uses_public_path_pagination_and_respects_the_last_page(self, fetch):
        base = "https://dramatab.com/pt/category/second-chance"
        fetch.return_value = DRAMATAB_FIXTURE + '<a aria-label="Last" href="/pt/category/second-chance/page/2">2</a>'
        items = fetch_dramatab(genre="segunda-chance", max_pages=4)
        self.assertTrue(items)
        self.assertEqual(items[0]["genres"], ["segunda-chance"])
        self.assertCountEqual([call.args[0] for call in fetch.call_args_list], [base, f"{base}/page/2"])

    @patch("scrapers.fetch_html", return_value=DRAMATAB_FIXTURE)
    def test_dramatab_general_listing_does_not_assign_an_unknown_native_theme(self, _fetch):
        items = fetch_dramatab(genre="lobisomem", max_pages=1)
        self.assertTrue(items)
        self.assertTrue(all(not item["genres"] for item in items))


if __name__ == "__main__":
    unittest.main()
