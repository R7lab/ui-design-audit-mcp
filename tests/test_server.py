"""Unit, stdio framing, and Streamable HTTP tests for ui-design-audit-mcp."""

from __future__ import annotations

import json
import subprocess
import sys
import threading
import unittest
from http.server import ThreadingHTTPServer
from urllib import error as urlerror
from urllib import request as urlrequest

from ui_design_audit_mcp import __version__
from ui_design_audit_mcp.engine import evaluate_contrast
from ui_design_audit_mcp.server import (
    SERVER_NAME,
    TOOLS,
    _SessionStore,
    _make_http_handler,
    execute_tool,
    handle_rpc_message,
)

SAMPLE_FLAWED_HTML = """<!DOCTYPE html>
<html>
<head>
  <title>Landing</title>
  <style>
    body { font-family: Inter, sans-serif; font-size: 13px; line-height: 1.2; background: #ffffff; color: #9ca3af; margin: 13px; padding: 11px; }
    .btn { color: #cbd5e1; background: rgba(255, 255, 255, 0.95); height: 32px; outline: none; border-radius: 6px; }
  </style>
</head>
<body>
  <div class="hero">
    <h1>Hi</h1>
    <h3>Skipped heading</h3>
    <img src="hero.png">
    <form>
      <input type="text" placeholder="Email">
      <button class="btn">Submit</button>
    </form>
  </div>
</body>
</html>
"""

SAMPLE_GOOD_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="description" content="Audit accessibility, contrast, tokens, and conversions in seconds.">
  <title>Design System Audit Pro</title>
  <style>
    :root { --bg: #0f172a; --fg: #f8fafc; --accent: #38bdf8; }
    body { font-family: Inter, sans-serif; font-size: 16px; line-height: 1.6; background: var(--bg); color: var(--fg); padding: 16px; margin: 0; }
    .btn { background: var(--accent); color: #0f172a; min-height: 48px; padding: 12px 24px; border-radius: 8px; }
  </style>
</head>
<body>
  <main>
    <h1>Ship Accessible High-Converting Interfaces Faster</h1>
    <p>Trusted by 1,200 engineering teams with verified security, FAQ, pricing, and money-back guarantee.</p>
    <a class="btn" href="/start">Start Free Audit</a>
    <img src="preview.png" alt="Audit preview" width="800" height="450">
  </main>
</body>
</html>
"""

SAMPLE_CSS = """
:root {
  --surface: #ffffff;
  --ink: #111827;
  --brand: #2563eb;
}
body {
  font-family: "Inter", system-ui, sans-serif;
  font-size: 16px;
  line-height: 1.5;
  color: var(--ink);
  background-color: var(--surface);
  padding: 16px 24px;
}
.card {
  background: #f8fafc;
  color: #334155;
  border-radius: 12px;
  padding: 24px;
  margin-bottom: 16px;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.08);
}
"""


class EngineAndToolTests(unittest.TestCase):
    def test_tool_registry_annotations(self) -> None:
        self.assertEqual(len(TOOLS), 4)
        for tool in TOOLS:
            ann = tool["annotations"]
            self.assertTrue(ann["readOnlyHint"])
            self.assertFalse(ann["destructiveHint"])
            self.assertTrue(ann["idempotentHint"])
            self.assertFalse(ann["openWorldHint"])

    def test_check_wcag_contrast_exact_ratios(self) -> None:
        is_err, bw = execute_tool("check_wcag_contrast", {"foreground": "#000000", "background": "#ffffff"})
        self.assertFalse(is_err)
        self.assertEqual(bw["ratio"], 21.0)
        self.assertEqual(bw["wcag_grade"], "AAA")
        self.assertTrue(bw["aaa_normal_7_0"])

        is_err, low = execute_tool("check_wcag_contrast", {"foreground": "#9ca3af", "background": "#ffffff"})
        self.assertFalse(is_err)
        self.assertFalse(low["aa_normal_4_5"])
        self.assertFalse(low["aa_large_3_0"])
        fixed = evaluate_contrast(low["suggested_aa_fg"], "#ffffff")
        self.assertTrue(fixed["aa_normal_4_5"])

        # Named + rgba + hsl formats
        is_err, rgba_res = execute_tool("check_wcag_contrast", {"foreground": "rgba(15, 23, 42, 0.85)", "background": "hsl(0, 0%, 100%)"})
        self.assertFalse(is_err)
        self.assertTrue(rgba_res["aa_normal_4_5"])

    def test_audit_ui_html_css_flawed_vs_good(self) -> None:
        is_err, flawed = execute_tool(
            "audit_ui_html_css",
            {"content": SAMPLE_FLAWED_HTML, "label": "flawed-page", "include_markdown": True},
        )
        self.assertFalse(is_err)
        self.assertEqual(flawed["mode"], "html_and_css")
        self.assertLess(flawed["overall_score"], 60.0)
        self.assertIn("# UI/UX, WCAG Contrast & CRO Audit", flawed["markdown"])
        categories = {i["category"] for i in flawed["issues"]}
        self.assertIn("contrast", categories)
        self.assertIn("a11y", categories)
        self.assertIn("cro", categories)
        self.assertIn("spacing", categories)

        is_err, good = execute_tool(
            "audit_ui_html_css",
            {"content": SAMPLE_GOOD_HTML, "label": "good-page"},
        )
        self.assertFalse(is_err)
        self.assertGreater(good["overall_score"], 85.0)
        self.assertEqual(good["summary"]["contrast_aa_failures"], 0)
        self.assertTrue(good["cro_checks"]["specific_action_cta"])

    def test_audit_ui_css_merge(self) -> None:
        html = '<html lang="en"><head><meta name="viewport" content="width=device-width"><title>T</title></head><body><main><h1>Clean Accessible Design Page</h1><button class="btn">Get Started</button></main></body></html>'
        extra_css = ".btn { color: #cbd5e1; background: #ffffff; }"
        is_err, res = execute_tool("audit_ui_html_css", {"content": html, "css": extra_css})
        self.assertFalse(is_err)
        self.assertGreaterEqual(res["summary"]["contrast_aa_failures"], 1)

    def test_extract_design_tokens(self) -> None:
        is_err, tok = execute_tool("extract_design_tokens", {"content": SAMPLE_CSS})
        self.assertFalse(is_err)
        self.assertEqual(tok["mode"], "css_only")
        self.assertIn("--surface", tok["css_custom_properties"])
        self.assertEqual(tok["spacing_4px_grid_pct"], 100.0)
        self.assertEqual(tok["spacing_8px_grid_pct"], 100.0)
        self.assertIn("Inter", [f["family"] for f in tok["font_families"]])
        self.assertIn(":root {", tok["generated_css_root"])
        self.assertIn("theme", tok["generated_tailwind_theme"])

    def test_audit_color_palette_matrix_and_brand_ramp(self) -> None:
        is_err, res = execute_tool(
            "audit_color_palette",
            {
                "palette": {
                    "bg": "#0f172a",
                    "text": "#f8fafc",
                    "muted": "#64748b",
                    "brand": "#3b82f6",
                },
                "min_level": "aa_normal",
                "include_passing": True,
                "brand_color": "#2563eb",
            },
        )
        self.assertFalse(is_err)
        self.assertEqual(res["summary"]["total_pairs"], 12)
        self.assertGreater(res["summary"]["passing_pairs"], 0)
        self.assertGreater(res["summary"]["failing_pairs"], 0)
        self.assertIn("brand_ramp", res)
        self.assertEqual(len(res["brand_ramp"]["scale"]), 11)

        # Brand-only mode
        is_err, brand_only = execute_tool(
            "audit_color_palette",
            {"brand_color": "#10b981", "include_passing": False},
        )
        self.assertFalse(is_err)
        self.assertEqual(brand_only["summary"]["total_pairs"], 16)
        self.assertEqual(len(brand_only["matrix"]), brand_only["summary"]["failing_pairs"])

    def test_input_validation_errors(self) -> None:
        for tool_name, args in (
            ("check_wcag_contrast", {"foreground": "notacolor", "background": "#fff"}),
            ("audit_ui_html_css", {"content": "   "}),
            ("audit_ui_html_css", {"content": "<p>ok</p>", "unknown_arg": 1}),
            ("audit_color_palette", {}),
            ("audit_color_palette", {"palette": {"only_one": "#000000"}}),
            ("extract_design_tokens", {"content": "body{}", "mode": "xml"}),
        ):
            is_err, msg = execute_tool(tool_name, args)
            self.assertTrue(is_err, f"Expected error for {tool_name}({args})")
            self.assertIn("Invalid input", str(msg))

    def test_unknown_rpc_method(self) -> None:
        resp = handle_rpc_message({"jsonrpc": "2.0", "id": 9, "method": "bogus/method"})
        self.assertEqual(resp["error"]["code"], -32601)


class StdioTransportTests(unittest.TestCase):
    def test_stdio_roundtrip_zero_stray_stdout(self) -> None:
        requests = [
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "test", "version": "1.0"}},
            },
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {
                    "name": "check_wcag_contrast",
                    "arguments": {"foreground": "#ffffff", "background": "#0f172a"},
                },
            },
        ]
        proc = subprocess.run(
            [sys.executable, "-m", "ui_design_audit_mcp", "--stdio"],
            input="\n".join(json.dumps(r) for r in requests) + "\n",
            text=True,
            capture_output=True,
            timeout=10,
            check=True,
        )
        self.assertEqual(proc.stderr, "")
        lines = [json.loads(ln) for ln in proc.stdout.splitlines() if ln.strip()]
        self.assertEqual(len(lines), 3)
        self.assertEqual(lines[0]["result"]["protocolVersion"], "2025-03-26")
        self.assertEqual(lines[0]["result"]["serverInfo"]["name"], SERVER_NAME)
        self.assertEqual(len(lines[1]["result"]["tools"]), 4)
        payload = json.loads(lines[2]["result"]["content"][0]["text"])
        self.assertTrue(payload["aaa_normal_7_0"])


class HttpTransportTests(unittest.TestCase):
    def setUp(self) -> None:
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), _make_http_handler(_SessionStore()))
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=3)

    def _url(self, path: str) -> str:
        return f"http://127.0.0.1:{self.port}{path}"

    def test_http_lifecycle(self) -> None:
        with urlrequest.urlopen(self._url("/healthz"), timeout=5) as resp:
            self.assertEqual(resp.status, 200)
            data = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(data["status"], "ok")
            self.assertEqual(data["version"], __version__)
            self.assertEqual(data["tools"], 4)

        # GET /mcp must return 405
        with self.assertRaises(urlerror.HTTPError) as ctx:
            urlrequest.urlopen(self._url("/mcp"), timeout=5)
        self.assertEqual(ctx.exception.code, 405)

        # POST initialize returns Mcp-Session-Id
        init_req = urlrequest.Request(
            self._url("/mcp"),
            data=json.dumps({
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "http-test", "version": "1.0"}},
            }).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlrequest.urlopen(init_req, timeout=5) as resp:
            self.assertEqual(resp.status, 200)
            sid = resp.headers.get("Mcp-Session-Id")
            self.assertTrue(sid)
            body = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(body["result"]["protocolVersion"], "2025-03-26")

        # POST tools/call
        call_req = urlrequest.Request(
            self._url("/mcp"),
            data=json.dumps({
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {"name": "extract_design_tokens", "arguments": {"content": SAMPLE_CSS}},
            }).encode("utf-8"),
            headers={"Content-Type": "application/json", "Mcp-Session-Id": sid or ""},
            method="POST",
        )
        with urlrequest.urlopen(call_req, timeout=5) as resp:
            self.assertEqual(resp.status, 200)
            body = json.loads(resp.read().decode("utf-8"))
            self.assertFalse(body["result"]["isError"])
            tokens = json.loads(body["result"]["content"][0]["text"])
            self.assertEqual(tokens["spacing_4px_grid_pct"], 100.0)

        # DELETE /mcp returns 204
        del_req = urlrequest.Request(
            self._url("/mcp"),
            headers={"Mcp-Session-Id": sid or ""},
            method="DELETE",
        )
        with urlrequest.urlopen(del_req, timeout=5) as resp:
            self.assertEqual(resp.status, 204)


if __name__ == "__main__":
    unittest.main()
