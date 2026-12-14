import gzip
import http.client
import json
import sys
import threading
import unittest
import urllib.request
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from server import create_server


class TestServer(unittest.TestCase):
    def setUp(self):
        self.httpd = create_server(host="127.0.0.1", port=0)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()

    def test_api_meta_returns_genres_and_types(self):
        request = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/api/meta", headers={"Accept-Encoding": "gzip"}
        )
        with urllib.request.urlopen(request, timeout=5) as resp:
            self.assertEqual(resp.status, 200)
            self.assertEqual(resp.getheader("Content-Encoding"), "gzip")
            self.assertEqual(resp.getheader("Cache-Control"), "no-store")
            self.assertEqual(resp.getheader("Vary"), "Accept-Encoding")
            data = json.loads(gzip.decompress(resp.read()))
            self.assertTrue(len(data["genres"]) > 3)
            self.assertEqual(data["quick_genres"][:3], ["renascimento", "segunda-chance", "ceo"])
            self.assertTrue(next(item for item in data["genres"] if item["id"] == "renascimento")["group"])
            self.assertTrue(len(data["types"]) > 2)
            self.assertEqual(data["port"], self.port)
            self.assertTrue(data["version"])

    @patch("server.search_all_sources")
    def test_unsupported_filter_values_get_json_client_error(self, search):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        self.addCleanup(connection.close)
        connection.request("GET", "/api/search?type=outro")
        with connection.getresponse() as response:
            self.assertEqual(response.status, 400)
            self.assertIn("desconhecido", json.loads(response.read())["error"])
        search.assert_not_called()

    def test_static_assets_support_gzip_and_cache_validation(self):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        self.addCleanup(connection.close)

        connection.request("GET", "/styles.css", headers={"Accept-Encoding": "gzip"})
        with connection.getresponse() as response:
            self.assertEqual(response.status, 200)
            self.assertEqual(response.getheader("Content-Encoding"), "gzip")
            self.assertEqual(response.getheader("Vary"), "Accept-Encoding")
            self.assertIn("max-age", response.getheader("Cache-Control"))
            etag = response.getheader("ETag")
            stylesheet = gzip.decompress(response.read())
            self.assertIn(b".results-grid", stylesheet)

        connection.request("GET", "/styles.css", headers={"Accept-Encoding": "gzip;q=0.0"})
        with connection.getresponse() as response:
            self.assertIsNone(response.getheader("Content-Encoding"))
            self.assertEqual(response.read(), stylesheet)

        connection.request("GET", "/styles.css", headers={"If-None-Match": etag})
        with connection.getresponse() as response:
            self.assertEqual(response.status, 304)
            self.assertEqual(response.read(), b"")

    @patch("server.search_all_sources")
    def test_narto_redirect_uses_direct_search_or_google_without_fetching_catalogs(self, search):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        self.addCleanup(connection.close)
        destinations = {
            "/narto/search": "https://edge.narto-drama.com/?lang=pt-PT",
            "/narto/search?q=Amor+rebelde&dub_only=1":
                "https://edge.narto-drama.com/search?lang=pt-PT&q=Amor+rebelde",
            "/narto/search?via=google&q=Amor+rebelde&dub_only=0":
                "https://www.google.com/search?q=site%3Anarto-drama.com+Amor+rebelde",
        }
        for path, location in destinations.items():
            with self.subTest(path=path):
                connection.request("GET", path)
                with connection.getresponse() as response:
                    self.assertEqual(response.status, 302)
                    self.assertEqual(response.getheader("Location"), location)
                    self.assertEqual(response.getheader("Cache-Control"), "no-store")
                    self.assertEqual(response.read(), b"")
        search.assert_not_called()

    @patch("server.fetch_dramadunyam_cover")
    def test_cover_endpoint_redirects_or_returns_not_found(self, mock_cover):
        mock_cover.side_effect = ["https://dramadunyam.com/covers/capa.webp", ""]
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        self.addCleanup(connection.close)

        connection.request("GET", "/api/cover/dramadunyam/com-capa")
        with connection.getresponse() as response:
            self.assertEqual(response.status, 302)
            self.assertEqual(response.getheader("Location"), "https://dramadunyam.com/covers/capa.webp")
            response.read()

        connection.request("GET", "/api/cover/dramadunyam/sem-capa")
        with connection.getresponse() as response:
            self.assertEqual(response.status, 404)

    @patch("server.search_all_sources", return_value={"results": []})
    def test_aborted_search_response_is_not_retried_as_server_error(self, _mock_search):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        self.addCleanup(connection.close)

        with (
            patch("server.DoramaHandler._send_body", side_effect=ConnectionAbortedError(10053, "Client disconnected")) as send_body,
            patch.object(self.httpd, "handle_error") as handle_error,
        ):
            connection.request("GET", "/api/search?q=amor")
            with self.assertRaises(http.client.RemoteDisconnected):
                connection.getresponse()
            send_body.assert_called_once()
            handle_error.assert_not_called()

        connection.request("GET", "/api/search?q=amor")
        with connection.getresponse() as response:
            self.assertEqual(response.status, 200)
            self.assertEqual(json.loads(response.read()), {"results": []})

    @patch("server.search_all_sources", side_effect=RuntimeError("Falha real de busca"))
    def test_search_failure_returns_json_error(self, _mock_search):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        self.addCleanup(connection.close)
        connection.request("GET", "/api/search?q=amor")
        with connection.getresponse() as response:
            self.assertEqual(response.status, 500)
            self.assertEqual(json.loads(response.read()), {"error": "Não foi possível concluir a busca."})

    @patch("server.search_all_sources")
    def test_api_search_forwards_params_and_returns_json(self, mock_search):
        mock_search.return_value = {
            "results": [{"title": "Amor Dublado", "url": "https://dramatab.com/pt/series/a", "is_dubbed": True}],
            "total": 1,
            "dubbed_count": 1,
            "sources": {},
            "narto": {"google_query": "site:narto-drama.com amor dublado", "google_url": "https://www.google.com/search?q=x", "direct_url": "https://narto-drama.com/"},
        }
        url = f"http://127.0.0.1:{self.port}/api/search?q=amor&genre=romance&type=serie&dub_only=1&source=narto"
        with urllib.request.urlopen(url, timeout=5) as resp:
            self.assertEqual(resp.status, 200)
            data = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(data["total"], 1)
            mock_search.assert_called_once_with(
                query="amor",
                genre="romance",
                media_type="serie",
                dub_only=True,
                source="narto",
            )


if __name__ == "__main__":
    unittest.main()
