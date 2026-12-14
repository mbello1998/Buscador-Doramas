import unittest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from search_service import (
    normalize_text,
    is_dubbed_text,
    rank_and_filter,
    build_narto_links,
)


class TestSearchService(unittest.TestCase):
    def test_normalize_text_strips_accents_and_lowercases(self):
        self.assertEqual(normalize_text("Coração Bilionário: Ação!"), "coracao bilionario acao")

    def test_is_dubbed_text_detects_pt_dub_markers(self):
        self.assertTrue(is_dubbed_text("Amor Secreto (Dublada)", ""))
        self.assertTrue(is_dubbed_text("Rei do CEO", "https://dramadunyam.com/pt/serie/dublado-rei-do-ceo"))
        self.assertTrue(is_dubbed_text("Casamento Dobrado", ""))
        self.assertFalse(is_dubbed_text("Amor Além das Regras", "https://dramatab.com/pt/series/amor-alem-das-regras"))

    def test_dub_markers_exclude_negations_other_audio_and_subtitles(self):
        self.assertTrue(is_dubbed_text("Coração PT-BR"))
        self.assertFalse(is_dubbed_text("Não dublado", "https://dramatab.com/pt/series/dublado-coracao"))
        self.assertFalse(is_dubbed_text("Coração legendado PT-BR"))
        self.assertFalse(is_dubbed_text("Coração dublado em espanhol"))
        self.assertFalse(is_dubbed_text("Название (дубляж)"))

    def test_domains_and_dub_markers_do_not_match_genres_or_query(self):
        entries = [
            {"title": "A Coroa de Cristal (Dublado)", "url": "https://dramatab.com/pt/series/coroa-dublado"},
            {"title": "O Guardião do Tempo", "url": "https://edge.narto-drama.com/detail/watch/guardiao"},
        ]
        self.assertEqual(rank_and_filter(entries, query="drama"), [])
        self.assertEqual(rank_and_filter(entries, genre="familia"), [])
        self.assertEqual(rank_and_filter(entries, genre="bl"), [])

    def test_renascimento_and_second_chance_can_be_filtered_independently(self):
        titles = ["Renasci para mudar meu destino", "Amor em Segunda Chance", "A Vingança da Herdeira", "A Escolhida do CEO"]
        entries = [{"title": title, "url": f"https://a.test/{index}"} for index, title in enumerate(titles)]
        for genre, expected in zip(("renascimento", "segunda-chance", "vinganca", "ceo"), titles):
            with self.subTest(genre=genre):
                self.assertEqual([item["title"] for item in rank_and_filter(entries, genre=genre)], [expected])

    def test_types_require_metadata_and_curated_lists_keep_source_order(self):
        entries = [
            {"title": "Zeta", "url": "https://a.test/z", "media_type": "dorama-curto", "catalog_modes": ["novo"]},
            {"title": "Alfa", "url": "https://a.test/a", "media_type": "dorama-curto", "catalog_modes": ["novo"]},
            {"title": "Beta", "url": "https://a.test/b", "media_type": "serie", "catalog_modes": ["popular"]},
            {"title": "Sem tipo", "url": "https://a.test/c"},
        ]
        self.assertEqual([x["title"] for x in rank_and_filter(entries, media_type="serie")], ["Beta"])
        self.assertEqual([x["title"] for x in rank_and_filter(entries, media_type="novo")], ["Zeta", "Alfa"])
        self.assertEqual([x["title"] for x in rank_and_filter(entries, media_type="popular")], ["Beta"])

    def test_visually_identical_editions_collapse_only_in_the_same_source_and_audio(self):
        common = {"title": "Amor de Verão", "image": "https://cdn.test/cover.jpg", "episodes": "60"}
        entries = [
            {**common, "url": f"https://a.test/{index}", "source": source, "is_dubbed": dubbed}
            for index, (source, dubbed) in enumerate([
                ("dramatab", True), ("dramatab", True), ("dramatab", False), ("narto", True),
            ])
        ]
        found = rank_and_filter(entries, query="amor")
        self.assertEqual(len(found), 3)
        self.assertEqual(sum(x["is_dubbed"] for x in found), 2)

    def test_rank_and_filter_prioritizes_dubbed_over_non_dubbed(self):
        items = [
            {
                "title": "Amor Perfeito",
                "url": "https://dramatab.com/pt/series/amor-perfeito",
                "image": "",
                "source": "dramatab",
                "is_dubbed": False,
                "episodes": "",
                "genres": ["romance"],
                "media_type": "serie",
            },
            {
                "title": "Amor nas Sombras (Dublada)",
                "url": "https://dramadunyam.com/pt/serie/dublado-amor-nas-sombras",
                "image": "",
                "source": "dramadunyam",
                "is_dubbed": True,
                "episodes": "60",
                "genres": ["romance"],
                "media_type": "dorama-curto",
            },
        ]
        ranked = rank_and_filter(items, query="amor")
        self.assertEqual(len(ranked), 2)
        self.assertTrue(ranked[0]["is_dubbed"])
        self.assertEqual(ranked[0]["source"], "dramadunyam")

    def test_rank_and_filter_dub_only_and_genre_and_type(self):
        items = [
            {
                "title": "Amor Dublado",
                "url": "https://a.com/1",
                "image": "",
                "source": "dramadunyam",
                "is_dubbed": True,
                "episodes": "50",
                "genres": ["romance"],
                "media_type": "dorama-curto",
            },
            {
                "title": "Amor Legendado",
                "url": "https://a.com/2",
                "image": "",
                "source": "dramatab",
                "is_dubbed": False,
                "episodes": "",
                "genres": ["romance"],
                "media_type": "serie",
            },
            {
                "title": "Vingança Dublada",
                "url": "https://a.com/3",
                "image": "",
                "source": "dramadunyam",
                "is_dubbed": True,
                "episodes": "40",
                "genres": ["vinganca"],
                "media_type": "dorama-curto",
            },
        ]
        res = rank_and_filter(items, query="", genre="romance", media_type="dorama-curto", dub_only=True)
        self.assertEqual([r["url"] for r in res], ["https://a.com/1"])

    def test_title_search_ranks_exact_dubbed_editions_before_partial_matches(self):
        entries = [
            {"title": "O Retorno de Coração Rebelde (Dublado)", "is_dubbed": True},
            {"title": "Coração Rebelde"},
            {"title": "(Dobrado)Coração Rebelde", "is_dubbed": True},
            {"title": "Rebel Heart", "alternative_titles": ["Coração Rebelde PT-BR"], "is_dubbed": True},
            {"title": "Outra História (Dublado)", "is_dubbed": True},
        ]
        slugs = ["retorno", "original", "dublado", "alias", "coracao-rebelde"]
        for entry, slug in zip(entries, slugs):
            entry["url"] = f"https://a.test/{slug}"

        results = rank_and_filter(entries, query="coracao rebelde")
        self.assertEqual(
            [item["url"] for item in results[:3]],
            [f"https://a.test/{slug}" for slug in ("dublado", "alias", "original")],
        )

    def test_rank_and_filter_deduplicates_by_url_and_merges_dub_flag(self):
        items = [
            {
                "title": "CEO Secreto",
                "url": "https://dramadunyam.com/pt/serie/ceo-secreto",
                "image": "",
                "source": "dramadunyam",
                "is_dubbed": False,
                "episodes": "",
                "genres": ["ceo"],
                "media_type": "dorama-curto",
            },
            {
                "title": "CEO Secreto",
                "url": "https://dramadunyam.com/pt/serie/ceo-secreto",
                "image": "https://img.com/1.jpg",
                "source": "dramadunyam",
                "is_dubbed": True,
                "episodes": "72",
                "genres": ["romance"],
                "media_type": "dorama-curto",
            },
        ]
        res = rank_and_filter(items, query="ceo")
        self.assertEqual(len(res), 1)
        self.assertTrue(res[0]["is_dubbed"])
        self.assertEqual(res[0]["image"], "https://img.com/1.jpg")
        self.assertEqual(sorted(res[0]["genres"]), ["ceo", "romance"])

    def test_search_tolerates_single_typo_and_prioritizes_title_match(self):
        items = [
            {"title": "Amor Verdadeiro", "url": "https://a.test/amor-verdadeiro", "source": "a", "is_dubbed": False},
            {"title": "Aventura no Reino", "url": "https://a.test/amor-verdadeiro", "source": "b", "is_dubbed": False},
        ]
        results = rank_and_filter(items, query="amro verdadeirro")
        self.assertEqual([item["title"] for item in results], ["Amor Verdadeiro"])

    def test_search_matches_alternative_titles(self):
        items = [{
            "title": "A História de Nós Dois",
            "alternative_titles": ["The Story of Us"],
            "url": "https://a.test/story",
            "source": "a",
            "is_dubbed": False,
        }]
        self.assertEqual(len(rank_and_filter(items, query="the story of us")), 1)

    def test_search_does_not_match_unrelated_single_token(self):
        items = [{"title": "Aventura no Reino", "url": "https://a.test/aventura", "source": "a"}]
        self.assertEqual(rank_and_filter(items, query="romance"), [])

    def test_search_rejects_multiword_query_with_only_one_common_word(self):
        items = [{"title": "Amor Eterno", "url": "https://a.test/amor-eterno", "source": "a"}]
        self.assertEqual(rank_and_filter(items, query="amor vinganca"), [])

    def test_search_matches_whole_words_and_does_not_count_connectors_as_title_matches(self):
        entries = [
            {"title": "Vingança da Rainha", "url": "https://a.test/vinganca"},
            {"title": "Rainha da Máfia", "url": "https://a.test/rainha"},
            {"title": "Meu namorado", "url": "https://a.test/namorado"},
        ]
        self.assertEqual([item["title"] for item in rank_and_filter(entries, query="rainha da máfia")],
                         ["Rainha da Máfia"])
        self.assertEqual(rank_and_filter(entries, query="amor"), [])

    def test_two_word_query_rejects_unrelated_mentions_far_apart(self):
        titles = ["Amor entre destinos rebeldes", "Rebelde por Amor",
                  "Ator comenta novela Amor sem Igual e relembra a série Rebelde"]
        entries = [{"title": title, "url": f"https://a.test/{index}"}
                   for index, title in enumerate(titles)]
        self.assertCountEqual([item["title"] for item in rank_and_filter(entries, query="Amor rebelde")],
                              titles[:2])

    def test_search_excludes_spanish_titles_and_preserves_portuguese_matches(self):
        titles = [
            "Amor a primera vista",
            "Adicta a un amor tóxico",
            "Amor en despedida",
            "Amor tardío",
            "Riqueza infinita, amor incierto",
            "Amor à primeira vista",
            "Viciado em um amor tóxico",
            "Riqueza infinita, amor incerto",
        ]
        entries = [
            {"title": title, "url": f"https://edge.narto-drama.com/detail/watch/{i}", "source": "narto"}
            for i, title in enumerate(titles)
        ]
        found = rank_and_filter(entries, query="amor")
        self.assertCountEqual([item["title"] for item in found], titles[-3:])

    def test_build_narto_links_uses_public_search_with_the_exact_title(self):
        links = build_narto_links(
            query="  Coração & Amor + Fé  ", genre="romance", prioritize_dub=True
        )
        self.assertEqual(
            links["search_url"],
            "https://edge.narto-drama.com/search?lang=pt-PT&q=Cora%C3%A7%C3%A3o+%26+Amor+%2B+F%C3%A9",
        )
        self.assertEqual(build_narto_links()["search_url"], "https://edge.narto-drama.com/?lang=pt-PT")

    def test_build_narto_links_includes_site_keywords_and_dublado(self):
        links = build_narto_links(query="bilionário", genre="romance", media_type="dorama-curto", prioritize_dub=True)
        self.assertIn("site%3Anarto-drama.com", links["google_url"])
        self.assertIn("dublado", links["google_url"].lower())
        self.assertIn("romance", links["google_query"].lower())
        self.assertEqual(links["direct_url"], "https://narto-drama.com/")


if __name__ == "__main__":
    unittest.main()
