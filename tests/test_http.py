# SPDX-License-Identifier: Apache-2.0
"""HTTP-level tests against a live local server: CSRF, host checks, limits and the full UI workflow."""
import http.client
import re
import shutil
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.parse import urlencode

from sovereign_ai.engine import Engine
from sovereign_ai.web import make_server


class Client:
    def __init__(self, port: int):
        self.port = port
        self.cookie = None

    def request(self, method, path, fields=None, headers=None, raw_body=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        hdrs = {"Host": f"127.0.0.1:{self.port}"}
        if self.cookie:
            hdrs["Cookie"] = self.cookie
        body = raw_body
        if fields is not None:
            body = urlencode(fields)
            hdrs["Content-Type"] = "application/x-www-form-urlencoded"
        hdrs.update(headers or {})
        conn.request(method, path, body=body, headers=hdrs)
        resp = conn.getresponse()
        data = resp.read().decode("utf-8", "replace")
        sc = resp.getheader("Set-Cookie")
        if sc:
            self.cookie = sc.split(";")[0]
        conn.close()
        return resp, data

    def csrf(self, html):
        return re.search(r'name="csrf" value="([0-9a-f]{64})"', html).group(1)

    def post_form(self, path, page_html, **fields):
        fields["csrf"] = self.csrf(page_html)
        return self.request("POST", path, fields)


class HttpTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="sovai-http-"))
        self.eng = Engine(self.tmp / "data", env={})
        self.server = make_server(self.eng, "127.0.0.1", 0)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.c = Client(self.port)

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.eng.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_home_and_security_headers(self):
        resp, html = self.c.request("GET", "/")
        self.assertEqual(resp.status, 200)
        self.assertIn("OWN", html)
        self.assertIn("Start demo workflow", html)
        self.assertIn("synthetic data only", html)
        csp = resp.getheader("Content-Security-Policy")
        self.assertIn("default-src 'none'", csp)
        self.assertEqual(resp.getheader("X-Frame-Options"), "DENY")
        self.assertIn("HttpOnly", resp.getheader("Set-Cookie"))
        self.assertIn("SameSite=Strict", resp.getheader("Set-Cookie"))
        self.assertNotIn("<script", html)

    def test_rejects_foreign_host_header(self):
        resp, _ = self.c.request("GET", "/", headers={"Host": "attacker.example:80"})
        self.assertEqual(resp.status, 421)

    def test_post_requires_csrf_token(self):
        _, html = self.c.request("GET", "/")
        resp, _ = self.c.request("POST", "/runs", {"adapter": "fixture-alpha", "actor": "op-demo"})
        self.assertEqual(resp.status, 403)
        resp, _ = self.c.request("POST", "/runs", {"adapter": "fixture-alpha", "actor": "op-demo", "csrf": "0" * 64})
        self.assertEqual(resp.status, 403)
        self.assertEqual(self.eng.runs(), [])

    def test_post_without_session_refused(self):
        _, html = self.c.request("GET", "/")
        token = self.c.csrf(html)
        self.c.cookie = None
        resp, _ = self.c.request("POST", "/runs", {"adapter": "fixture-alpha", "actor": "op-demo", "csrf": token})
        self.assertEqual(resp.status, 403)

    def test_cross_origin_refused(self):
        _, html = self.c.request("GET", "/")
        resp, _ = self.c.request("POST", "/runs", {"adapter": "fixture-alpha", "actor": "op-demo", "csrf": self.c.csrf(html)},
                                 headers={"Origin": "http://evil.example"})
        self.assertEqual(resp.status, 403)
        resp, _ = self.c.request("POST", "/runs", {"adapter": "fixture-alpha", "actor": "op-demo", "csrf": self.c.csrf(html)},
                                 headers={"Origin": "null"})
        self.assertEqual(resp.status, 403)

    def test_same_origin_browser_post_accepted(self):
        # Browsers send the page's origin on same-origin form posts. The referrer policy must not be
        # "no-referrer", which makes Chromium send "Origin: null" and broke the real UI.
        resp, html = self.c.request("GET", "/")
        self.assertEqual(resp.getheader("Referrer-Policy"), "same-origin")
        for origin in (f"http://127.0.0.1:{self.port}", f"http://localhost:{self.port}"):
            r, _ = self.c.request("POST", "/runs", {"adapter": "fixture-alpha", "actor": "op-demo", "csrf": self.c.csrf(html)},
                                  headers={"Origin": origin})
            self.assertEqual(r.status, 303, origin)

    def test_body_size_and_content_type_limits(self):
        self.c.request("GET", "/")
        resp, _ = self.c.request("POST", "/runs", raw_body="a=" + "x" * 20000,
                                 headers={"Content-Type": "application/x-www-form-urlencoded"})
        self.assertEqual(resp.status, 413)
        resp, _ = self.c.request("POST", "/runs", raw_body="{}", headers={"Content-Type": "application/json"})
        self.assertEqual(resp.status, 415)

    def test_full_workflow_through_the_ui(self):
        _, home = self.c.request("GET", "/")
        resp, _ = self.c.post_form("/runs", home, adapter="fixture-alpha", actor="op-demo")
        self.assertEqual(resp.status, 303)
        run_path = resp.getheader("Location")
        _, page = self.c.request("GET", run_path)
        for _ in range(5):
            resp, _ = self.c.post_form(run_path + "/next", page)
            self.assertEqual(resp.status, 303)
            _, page = self.c.request("GET", run_path)
        self.assertIn("Held for approval", page)
        self.assertIn("BLOCK_DENIED_BY_POLICY", page)
        releases = self.tmp / "data" / "sandbox" / "releases"
        self.assertEqual(list(releases.glob("*.json")), [])
        approval_id = re.search(r'action="/approvals/(apr-[A-Za-z0-9_-]{16})"', page).group(1)
        # wrong actor through the UI is refused
        resp, _ = self.c.post_form(f"/approvals/{approval_id}", page, approver="op-demo", decision="approve")
        _, page = self.c.request("GET", run_path)
        self.assertIn("WRONG_ACTOR", page)
        resp, _ = self.c.post_form(f"/approvals/{approval_id}", page, approver="appr-amara", decision="approve")
        _, page = self.c.request("GET", run_path)
        resp, _ = self.c.post_form(run_path + "/next", page)
        _, page = self.c.request("GET", run_path)
        self.assertIn("ALLOW_APPROVED", page)
        self.assertEqual(len(list(releases.glob("*.json"))), 1)
        # stop control
        resp, _ = self.c.post_form("/control/stop", page, actor="op-demo", reason="test")
        _, page = self.c.request("GET", run_path)
        self.assertIn("STOPPED", page)
        # checkpoint, export, verify, tamper demo
        _, ex = self.c.request("GET", "/exports")
        self.c.post_form("/checkpoint", ex, actor="op-demo")
        _, ex = self.c.request("GET", "/exports")
        self.c.post_form("/export", ex, actor="op-demo")
        _, ex = self.c.request("GET", "/exports")
        bundle = re.search(r"(bundle-[0-9T]{15}-[0-9]{6})", ex).group(1)
        self.c.post_form("/verify", ex, bundle=bundle, use_checkpoint="1")
        _, ex = self.c.request("GET", "/exports")
        self.assertIn("✔ PASS", ex)
        self.c.post_form("/tamper-demo", ex, bundle=bundle)
        _, ex = self.c.request("GET", "/exports")
        self.assertIn("Tampering demonstration", ex)
        self.assertNotIn("✖ not detected</td><td>✖", ex)  # nothing escapes both checks
        resp, data = self.c.request("GET", f"/exports/{bundle}.zip")
        self.assertEqual(resp.status, 200)
        for path in ("/evidence", "/dependencies", "/runs"):
            resp, _ = self.c.request("GET", path)
            self.assertEqual(resp.status, 200, path)

    def test_path_traversal_in_download_refused(self):
        resp, _ = self.c.request("GET", "/exports/..%2F..%2Fevidence.sqlite3.zip")
        self.assertEqual(resp.status, 404)
        resp, _ = self.c.request("GET", "/checkpoints/../evidence.sqlite3")
        self.assertEqual(resp.status, 404)


if __name__ == "__main__":
    unittest.main()
