"""Tests for Layer 2 HTTP probes (PR-01..PR-06) including P2-06..P2-08 edge cases."""

from __future__ import annotations

import json
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

TOOL_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOL_ROOT))

from conformance_check.models import Status  # noqa: E402
from conformance_check.probes.http_probe import run_probes  # noqa: E402


class _MockHandler(BaseHTTPRequestHandler):
    idem_cache: dict[str, dict[str, str]] = {}
    idem_counter = 0

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        return

    def do_GET(self) -> None:
        if self.path == "/health":
            self._send(200, {"Content-Type": "application/json"}, '{"ok":true}')
        elif self.path == "/direct-blocked":
            self._send(403, {}, "forbidden")
        elif self.path == "/direct-redirect":
            self._send(302, {"Location": "/health"}, "")
        elif self.path == "/direct-open":
            self._send(200, {}, "leaked")
        elif self.path == "/ui-ok":
            self._send(
                200,
                {
                    "Content-Security-Policy": "default-src 'none'; script-src 'self'",
                    "Cache-Control": "public, max-age=10, s-maxage=10",
                },
                "<html>ok</html>",
            )
        elif self.path == "/ui-smaxage-bad":
            self._send(
                200,
                {
                    "Content-Security-Policy": "default-src 'none' 'unsafe-inline'; script-src-elem 'unsafe-inline'",
                    "Cache-Control": "public, max-age=10, s-maxage=3600",
                },
                "<html>bad</html>",
            )
        elif self.path == "/status-ok":
            self._send(200, {"Cache-Control": "no-store"}, '{"components":{}}')
        elif self.path == "/cookie-ok":
            self.send_response(200)
            self.send_header("Set-Cookie", "__Host-session=abc; HttpOnly; Secure; SameSite=Lax; Path=/")
            self.end_headers()
        elif self.path == "/cookie-redirect-bad":
            self.send_response(302)
            self.send_header("Location", "/health")
            self.send_header("Set-Cookie", "bad=1; Path=/")
            self.end_headers()
        elif self.path == "/cookie-value-trick":
            self.send_response(200)
            self.send_header("Set-Cookie", "__Host-s=httponly_secure_samesite=lax; Path=/")
            self.end_headers()
        elif self.path == "/cookie-flag-value-bad":
            self.send_response(200)
            self.send_header("Set-Cookie", "__Host-s=abc; HttpOnly=false; Secure=0; SameSite=Lax; Path=/")
            self.end_headers()
        elif self.path == "/cookie-domain-bad":
            self.send_response(200)
            self.send_header("Set-Cookie", "__Host-s=abc; HttpOnly; Secure; SameSite=Lax; Domain=example.com; Path=/")
            self.end_headers()
        elif self.path == "/cookie-path-bad":
            self.send_response(200)
            self.send_header("Set-Cookie", "__Host-s=abc; HttpOnly; Secure; SameSite=Lax; Path=/api")
            self.end_headers()
        elif self.path == "/cookie-secure-refresh-ok":
            self.send_response(200)
            self.send_header("Set-Cookie", "__Secure-refresh=abc; HttpOnly; Secure; SameSite=Strict; Path=/auth/refresh")
            self.end_headers()
        elif self.path == "/cookie-secure-refresh-bad":
            self.send_response(200)
            self.send_header("Set-Cookie", "__Secure-refresh=abc; HttpOnly; Secure; SameSite=Lax; Domain=example.com; Path=/auth/refresh")
            self.end_headers()
        elif self.path == "/cookie-secure-root-warn":
            self.send_response(200)
            self.send_header("Set-Cookie", "__Secure-other=abc; HttpOnly; Secure; SameSite=Lax; Path=/")
            self.end_headers()
        elif self.path == "/cookie-secure-refresh-api-bad":
            self.send_response(200)
            self.send_header("Set-Cookie", "__Secure-refresh=abc; HttpOnly; Secure; SameSite=Strict; Path=/api")
            self.end_headers()
        elif self.path == "/cookie-secure-refresh-root-bad":
            self.send_response(200)
            self.send_header("Set-Cookie", "__Secure-refresh=abc; HttpOnly; Secure; SameSite=Strict; Path=/")
            self.end_headers()
        elif self.path == "/cookie-secure-refresh-auth-bad":
            self.send_response(200)
            self.send_header("Set-Cookie", "__Secure-refresh=abc; HttpOnly; Secure; SameSite=Strict; Path=/auth")
            self.end_headers()
        elif self.path == "/cookie-secure-refresh-nopath-bad":
            self.send_response(200)
            self.send_header("Set-Cookie", "__Secure-refresh=abc; HttpOnly; Secure; SameSite=Strict")
            self.end_headers()
        elif self.path == "/cookie-dup-secure-bad":
            self.send_response(200)
            self.send_header("Set-Cookie", "__Host-session=abc; Secure; Secure=0; HttpOnly; SameSite=Lax; Path=/")
            self.end_headers()
        elif self.path == "/cookie-dup-httponly-bad":
            self.send_response(200)
            self.send_header("Set-Cookie", "__Host-session=abc; Secure; HttpOnly; HttpOnly=false; SameSite=Lax; Path=/")
            self.end_headers()
        elif self.path == "/ui-nostore-smaxage-bad":
            self._send(
                200,
                {
                    "Content-Security-Policy": "default-src 'none'; script-src 'self'",
                    "Cache-Control": "no-store, s-maxage=3600",
                },
                "<html>bad</html>",
            )
        elif self.path == "/fallback-ok":
            self._send(200, {"Content-Type": "text/plain"}, "service fallback ready")
        else:
            self._send(404, {}, "not found")

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        _ = self.rfile.read(length)
        if self.path == "/auth-csrf-ok":
            origin = self.headers.get("Origin", "")
            if origin != "https://trusted.example":
                self._send(403, {}, "bad or missing origin")
            else:
                self._send(200, {}, "ok")
        elif self.path == "/auth-csrf-missing-accept":
            if "Origin" not in self.headers:
                self._send(200, {}, "accepted missing origin")
            else:
                self._send(403, {}, "rejected bad origin")
        elif self.path == "/auth-csrf-404":
            self._send(404, {}, "wrong url")
        elif self.path == "/idem-ok":
            key = self.headers.get("Idempotency-Key", "")
            if key not in self.idem_cache:
                type(self).idem_counter += 1
                self.idem_cache[key] = {"receipt": f"r-{type(self).idem_counter}"}
            self._send(200, {"Content-Type": "application/json"}, json.dumps(self.idem_cache[key]))
        elif self.path == "/idem-500":
            self._send(500, {"Content-Type": "application/json"}, '{"error":"boom"}')
        elif self.path == "/idem-missing-field":
            self._send(200, {"Content-Type": "application/json"}, '{"other":1}')
        else:
            self._send(404, {}, "not found")

    def _send(self, code: int, headers: dict[str, str], body: str) -> None:
        data = body.encode("utf-8")
        self.send_response(code)
        for k, v in headers.items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


class TestHttpProbe(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), _MockHandler)
        cls.port = cls.server.server_address[1]
        cls.base = f"http://127.0.0.1:{cls.port}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=5)

    def test_all_probes_pass(self) -> None:
        cfg = {
            "health_urls": [f"{self.base}/health"],
            "direct_origin_urls": [f"{self.base}/direct-blocked", f"{self.base}/direct-redirect"],
            "ui_entry_url": f"{self.base}/ui-ok",
            "status_file_url": f"{self.base}/status-ok",
            "auth_probe": {
                "url": f"{self.base}/auth-csrf-ok",
                "cookie_check_url": f"{self.base}/cookie-ok",
            },
            "idempotency_probe": {
                "url": f"{self.base}/idem-ok",
                "key_value": "k-1",
                "compare_json_field": "receipt",
            },
            "fallback_probes": [
                {"url": f"{self.base}/fallback-ok", "expected_status": 200, "max_seconds": 2.0, "contains": "fallback"}
            ],
        }
        findings = run_probes(cfg)
        bad = [f for f in findings if f.status != Status.PASS]
        self.assertEqual(bad, [], msg=str(bad))

    def test_probes_catch_redirects_smaxage_csrf_cookie_trick_and_idem_errors(self) -> None:
        cfg = {
            "health_urls": ["file:///etc/passwd"],
            "direct_origin_urls": [f"{self.base}/direct-open"],
            "ui_entry_url": f"{self.base}/ui-smaxage-bad",
            "auth_probe": {
                "url": f"{self.base}/auth-csrf-404",
                "cookie_check_url": f"{self.base}/cookie-redirect-bad",
            },
            "idempotency_probe": {
                "url": f"{self.base}/idem-500",
                "key_value": "k-2",
                "compare_json_field": "receipt",
            },
            "fallback_probes": [
                {"url": f"{self.base}/fallback-ok", "expected_status": 200, "max_seconds": 2.0, "contains": "NO_MATCH"}
            ],
        }
        findings = run_probes(cfg)
        failed_ids = {f.rule_id for f in findings if f.status == Status.FAIL}
        self.assertEqual(failed_ids, {"PR-01", "PR-02", "PR-03", "PR-04", "PR-05", "PR-06"})
        pr03_msgs = " ".join(f.message for f in findings if f.rule_id == "PR-03")
        self.assertIn("s-maxage", pr03_msgs)
        self.assertIn("script-src-elem", pr03_msgs)

        # Cookie value trick and missing Origin acceptance
        f2 = run_probes(
            {
                "auth_probe": {
                    "url": f"{self.base}/auth-csrf-missing-accept",
                    "cookie_check_url": f"{self.base}/cookie-value-trick",
                },
                "idempotency_probe": {
                    "url": f"{self.base}/idem-missing-field",
                    "compare_json_field": "receipt",
                },
            }
        )
        self.assertTrue(any("Origin 欠落" in f.message and f.status == Status.FAIL for f in f2))
        self.assertTrue(any("Cookie '__Host-s'" in f.message and f.status == Status.FAIL for f in f2))
        self.assertTrue(any("含まれていない" in f.message and f.status == Status.FAIL for f in f2))

    def test_cookie_flag_values_domain_path_and_nostore_smaxage(self) -> None:
        # HttpOnly=false / Secure=0 must FAIL
        f_flag = run_probes(
            {"auth_probe": {"url": f"{self.base}/auth-csrf-ok", "cookie_check_url": f"{self.base}/cookie-flag-value-bad"}}
        )
        self.assertTrue(any(f.status == Status.FAIL and "HttpOnly" in f.message and "Secure" in f.message for f in f_flag), msg=str(f_flag))

        # Domain on __Host- cookie must FAIL
        f_dom = run_probes(
            {"auth_probe": {"url": f"{self.base}/auth-csrf-ok", "cookie_check_url": f"{self.base}/cookie-domain-bad"}}
        )
        self.assertTrue(any(f.status == Status.FAIL and "Domain" in f.message for f in f_dom), msg=str(f_dom))

        # Non-'/' Path on __Host- cookie must FAIL per ADR-0056
        f_path = run_probes(
            {"auth_probe": {"url": f"{self.base}/auth-csrf-ok", "cookie_check_url": f"{self.base}/cookie-path-bad"}}
        )
        self.assertTrue(any(f.status == Status.FAIL and "Path=/" in f.message for f in f_path), msg=str(f_path))
        self.assertFalse(any("Cookie 属性 OK" in f.message for f in f_path), msg=str(f_path))

        # __Secure-refresh with HttpOnly; Secure; SameSite=Strict; Path=/auth/refresh (no Domain) must PASS
        f_sec_ok = run_probes(
            {"auth_probe": {"url": f"{self.base}/auth-csrf-ok", "cookie_check_url": f"{self.base}/cookie-secure-refresh-ok"}}
        )
        self.assertEqual([f for f in f_sec_ok if f.rule_id == "PR-04" and f.status != Status.PASS], [], msg=str(f_sec_ok))

        # __Secure-refresh with SameSite=Lax and Domain must FAIL
        f_sec_bad = run_probes(
            {"auth_probe": {"url": f"{self.base}/auth-csrf-ok", "cookie_check_url": f"{self.base}/cookie-secure-refresh-bad"}}
        )
        self.assertTrue(
            any(f.status == Status.FAIL and "SameSite=Strict" in f.message and "Domain" in f.message for f in f_sec_bad),
            msg=str(f_sec_bad),
        )

        # __Secure-refresh with Path=/api, Path=/, Path=/auth, or missing Path must FAIL (no WARN duplication)
        for route in (
            "/cookie-secure-refresh-api-bad",
            "/cookie-secure-refresh-root-bad",
            "/cookie-secure-refresh-auth-bad",
            "/cookie-secure-refresh-nopath-bad",
        ):
            f_sr_path = run_probes(
                {"auth_probe": {"url": f"{self.base}/auth-csrf-ok", "cookie_check_url": f"{self.base}{route}"}}
            )
            self.assertTrue(
                any(f.rule_id == "PR-04" and f.status == Status.FAIL and "Path=/auth/refresh" in f.message for f in f_sr_path),
                msg=str(f_sr_path),
            )
            self.assertFalse(any(f.rule_id == "PR-04" and f.status == Status.WARN for f in f_sr_path), msg=str(f_sr_path))

        # Duplicate flag + key=value (Secure; Secure=0 / HttpOnly; HttpOnly=false) must FAIL
        for route, token in (("/cookie-dup-secure-bad", "Secure"), ("/cookie-dup-httponly-bad", "HttpOnly")):
            f_dup = run_probes(
                {"auth_probe": {"url": f"{self.base}/auth-csrf-ok", "cookie_check_url": f"{self.base}{route}"}}
            )
            self.assertTrue(
                any(f.rule_id == "PR-04" and f.status == Status.FAIL and token in f.message for f in f_dup),
                msg=str(f_dup),
            )

        # __Secure-other with Path=/ must WARN only (no FAIL and no Cookie 属性 OK PASS)
        f_sec_warn = run_probes(
            {"auth_probe": {"url": f"{self.base}/auth-csrf-ok", "cookie_check_url": f"{self.base}/cookie-secure-root-warn"}}
        )
        self.assertFalse(any(f.status == Status.FAIL for f in f_sec_warn), msg=str(f_sec_warn))
        self.assertTrue(any(f.status == Status.WARN and "Path 限定" in f.message for f in f_sec_warn), msg=str(f_sec_warn))
        self.assertFalse(any("Cookie 属性 OK" in f.message for f in f_sec_warn), msg=str(f_sec_warn))

        # no-store combined with s-maxage=3600 must FAIL PR-03
        f_cc = run_probes({"ui_entry_url": f"{self.base}/ui-nostore-smaxage-bad"})
        self.assertTrue(any(f.rule_id == "PR-03" and f.status == Status.FAIL and "s-maxage" in f.message for f in f_cc), msg=str(f_cc))


if __name__ == "__main__":
    unittest.main()
