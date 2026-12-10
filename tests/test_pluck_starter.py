import base64
import contextlib
import io
import json
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pluck_starter as ps


class UrlTests(unittest.TestCase):
    def test_build_url_encodes_values(self):
        url = ps.build_url(
            "https://plucklive.com",
            "/api/v1/score-hook",
            {"hook": "Stop scrolling if your matcha is bitter", "product": "Uji matcha"},
        )
        self.assertIn("hook=Stop+scrolling+if+your+matcha+is+bitter", url)
        self.assertIn("product=Uji+matcha", url)

    def test_build_url_skips_none(self):
        url = ps.build_url("https://plucklive.com", "/api/v1/domain-intel", {"domain": "x.com", "q": None})
        self.assertEqual(url, "https://plucklive.com/api/v1/domain-intel?domain=x.com")

    def test_base_url_strips_slash(self):
        self.assertEqual(ps.base_url("https://example.test/"), "https://example.test")


class McpTests(unittest.TestCase):
    def test_mcp_text_extracts_text_blocks(self):
        result = {
            "result": {
                "content": [
                    {"type": "text", "text": '{"score":1.68}'},
                    {"type": "image", "data": "ignored"},
                ]
            }
        }
        self.assertEqual(ps.mcp_text(result), ['{"score":1.68}'])


class X402Tests(unittest.TestCase):
    def test_decode_payment_required(self):
        challenge = {
            "x402Version": 2,
            "resource": {"url": "https://plucklive.com/api/x402/shopify-extract?url=x"},
            "accepts": [{"scheme": "exact", "network": "eip155:8453", "amount": "5000"}],
        }
        header = base64.urlsafe_b64encode(json.dumps(challenge).encode()).decode().rstrip("=")
        self.assertEqual(ps.decode_payment_required(header), challenge)


class WorkflowTests(unittest.TestCase):
    def test_short_product_name_strips_suffix(self):
        self.assertEqual(
            ps.short_product_name("Pluck for Skincare & Serums | Interactive AI Host"),
            "Pluck for Skincare & Serums",
        )

    def test_short_product_name_truncates(self):
        name = ps.short_product_name("A" * 100, limit=20)
        self.assertEqual(len(name), 20)
        self.assertTrue(name.endswith("…"))

    def test_rank_hooks_orders_by_score(self):
        ranked = ps.rank_hooks(
            [
                {"hook": "a", "score": 0.4},
                {"hook": "b", "score": 2.1},
                {"hook": "c", "score": 1.3},
            ]
        )
        self.assertEqual([item["hook"] for item in ranked], ["b", "c", "a"])

    def test_format_brief_contains_winner_and_product(self):
        product = {
            "title": "Uji Matcha Tin",
            "brand": "Plucklive",
            "priceUsd": 29,
            "currency": "USD",
            "variants": [{"label": "40g"}],
            "facts": ["Stone-milled in Uji."],
        }
        hooks = [
            {"hook": "weak", "score": 0.3, "verdict": "weak", "latencyMs": 200},
            {"hook": "strong", "score": 2.2, "verdict": "viral", "latencyMs": 180},
        ]
        brief = ps.format_brief(product, hooks, {"score": 76}, "2026-12-10 19:54 UTC")
        self.assertIn("# Merchant brief: Uji Matcha Tin", brief)
        self.assertIn("Best opening hook", brief)
        self.assertIn("strong", brief)
        self.assertIn("2026-12-10 19:54 UTC", brief)


class _MockPluck(BaseHTTPRequestHandler):
    calls = []

    def do_GET(self):
        parsed = urlparse(self.path)
        type(self).calls.append(parsed.path)
        if parsed.path == "/api/v1/shopify-extract":
            body = {
                "title": "Test Product | Demo Store",
                "brand": "Demo",
                "priceUsd": 19,
                "currency": "USD",
                "variants": [{"label": "Default"}],
                "facts": ["A fact extracted from the product page."],
            }
        elif parsed.path == "/api/v1/score-hook":
            hook = parse_qs(parsed.query).get("hook", [""])[0]
            body = {
                "score": 2.2 if "30 days" in hook else 1.1,
                "verdict": "strong",
                "engine": "test",
                "latencyMs": 1,
            }
        elif parsed.path == "/api/v1/seo-meta-audit":
            body = {"score": 76, "grade": "B"}
        else:
            self.send_response(404)
            self.end_headers()
            return
        data = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


class WorkflowIntegrationTests(unittest.TestCase):
    def test_workflow_makes_exactly_five_calls(self):
        server = HTTPServer(("127.0.0.1", 0), _MockPluck)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            _MockPluck.calls = []
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                code = ps.main(
                    [
                        "--base",
                        "http://127.0.0.1:%d" % server.server_port,
                        "workflow",
                        "https://shop.example/product",
                    ]
                )
            self.assertEqual(code, 0)
            self.assertEqual(len(_MockPluck.calls), 5)
            self.assertIn("# Merchant brief: Test Product", output.getvalue())
            self.assertIn("Best opening hook", output.getvalue())
        finally:
            server.shutdown()
            server.server_close()


class SseTests(unittest.TestCase):
    def test_parse_sse(self):
        text = 'event: message\ndata: {"jsonrpc":"2.0","id":1,"result":{}}\n\n'
        self.assertEqual(ps.parse_sse(text)["id"], 1)

    def test_parse_sse_without_data_raises(self):
        with self.assertRaises(ValueError):
            ps.parse_sse("event: ping\n\n")


if __name__ == "__main__":
    unittest.main()
