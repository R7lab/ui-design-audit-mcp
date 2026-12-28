#!/usr/bin/env python3
"""Standalone pure-stdlib MCP 2025-03-26 server for UI/UX Design System, WCAG Contrast & CRO Audits.

Zero external dependencies, zero API keys, 100% offline local computation.

Supports both transports:
- stdio (default, or `--stdio`): Claude Desktop, Cursor, Windsurf, Cline, etc.
  Zero stray stdout logs; all diagnostics go strictly to stderr.
- Streamable HTTP (`--http --port 8080`): JSON-RPC 2.0 over POST /mcp (or POST /),
  GET /healthz, DELETE /mcp (204), GET /mcp (405).
"""

from __future__ import annotations

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import sys
import threading
from typing import Any
import uuid

from . import __version__
from .engine import (
    audit_color_palette,
    audit_ui_string,
    evaluate_contrast,
    extract_design_tokens_from_string,
    render_audit_markdown,
)

SERVER_NAME = "ui-design-audit-mcp"
SUPPORTED_PROTOCOL_VERSIONS = ("2025-03-26", "2024-11-05")
DEFAULT_PROTOCOL_VERSION = "2025-03-26"
MAX_HTTP_BODY_BYTES = 4 * 1024 * 1024  # 4 MiB
MAX_CONTENT_LEN = 2 * 1024 * 1024  # 2M chars
MAX_LABEL_LEN = 128
MAX_PALETTE_COLORS = 24

_VALID_MODES = ("auto", "html", "css")
_VALID_MIN_LEVELS = ("aa_normal", "aa_large", "aaa_normal")

_READ_ONLY_ANNOTATIONS: dict[str, bool] = {
    "readOnlyHint": True,
    "destructiveHint": False,
    "idempotentHint": True,
    "openWorldHint": False,
}

TOOLS: list[dict[str, Any]] = [
    {
        "name": "audit_ui_html_css",
        "title": "UI/UX, WCAG 2.1 Contrast & CRO Audit",
        "description": (
            "Run a comprehensive offline static audit on an HTML/CSS string covering WCAG 2.1 AA/AAA color contrast, "
            "accessibility hygiene (labels, alt, landmarks, focus outlines, tap targets), typography scale, "
            "4px/8px spacing-grid compliance, CSS token adoption, and above-the-fold CTA/CRO readiness."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {
                    "type": "string",
                    "description": "Raw HTML document/snippet or CSS stylesheet string to audit.",
                },
                "css": {
                    "type": "string",
                    "description": "Optional additional CSS stylesheet string merged with inline <style> blocks.",
                },
                "mode": {
                    "type": "string",
                    "enum": list(_VALID_MODES),
                    "default": "auto",
                    "description": "Audit mode: 'auto' detects HTML vs CSS-only, or force 'html' / 'css'.",
                },
                "label": {
                    "type": "string",
                    "default": "snippet",
                    "description": "Optional display label for the audited component or page.",
                },
                "include_markdown": {
                    "type": "boolean",
                    "default": False,
                    "description": "When true, include a formatted Markdown audit report alongside JSON.",
                },
            },
            "required": ["content"],
            "additionalProperties": False,
        },
        "annotations": _READ_ONLY_ANNOTATIONS,
    },
    {
        "name": "check_wcag_contrast",
        "title": "WCAG 2.1 Contrast Checker & Fixer",
        "description": (
            "Compute the exact WCAG 2.1 relative luminance contrast ratio between any foreground and background CSS colors "
            "(hex, rgb/rgba, hsl/hsla, or named color), alpha-composited accurately. Reports AA/AAA pass/fail for normal "
            "and large text plus UI components, and suggests accessible hue-preserving hex foreground fixes."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "foreground": {
                    "type": "string",
                    "description": "Foreground text/icon color (hex, rgb/rgba, hsl/hsla, or CSS color name).",
                },
                "background": {
                    "type": "string",
                    "description": "Background surface color (hex, rgb/rgba, hsl/hsla, or CSS color name).",
                },
            },
            "required": ["foreground", "background"],
            "additionalProperties": False,
        },
        "annotations": _READ_ONLY_ANNOTATIONS,
    },
    {
        "name": "extract_design_tokens",
        "title": "Design Token Extractor (CSS Vars & Tailwind)",
        "description": (
            "Extract colors, custom properties, token adoption ratio, font families, typography scale ratios, "
            "4px/8px spacing-grid compliance, border radii, shadows, and z-indexes from CSS or HTML, outputting "
            "ready-to-paste :root CSS custom properties and Tailwind theme.extend JSON."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {
                    "type": "string",
                    "description": "Raw CSS stylesheet or HTML document/snippet.",
                },
                "mode": {
                    "type": "string",
                    "enum": list(_VALID_MODES),
                    "default": "auto",
                    "description": "Parsing mode: 'auto' detects HTML vs CSS-only, or force 'html' / 'css'.",
                },
                "include_inline_styles": {
                    "type": "boolean",
                    "default": True,
                    "description": "Include inline style=\"...\" attributes when parsing HTML.",
                },
            },
            "required": ["content"],
            "additionalProperties": False,
        },
        "annotations": _READ_ONLY_ANNOTATIONS,
    },
    {
        "name": "audit_color_palette",
        "title": "Design System Palette Contrast Matrix Audit",
        "description": (
            "Check the full foreground-by-background WCAG 2.1 contrast matrix for a design system color palette "
            "(named token map), with optional subset filtering, target level (aa_normal, aa_large, aaa_normal), "
            "and accessible 50-950 tint/shade ramp generation from a brand hex color."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "palette": {
                    "type": "object",
                    "description": "Map of token name -> CSS color string (2-24 colors), e.g. {\"bg\": \"#0f172a\", \"text\": \"#f8fafc\"}.",
                    "additionalProperties": {"type": "string"},
                },
                "foregrounds": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional subset of palette token names or CSS colors to test as foregrounds.",
                },
                "backgrounds": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional subset of palette token names or CSS colors to test as backgrounds.",
                },
                "brand_color": {
                    "type": "string",
                    "description": "Optional brand hex/CSS color to generate an accessible 50-950 tint/shade ramp.",
                },
                "min_level": {
                    "type": "string",
                    "enum": list(_VALID_MIN_LEVELS),
                    "default": "aa_normal",
                    "description": "Minimum WCAG compliance level for pass/fail summary.",
                },
                "include_passing": {
                    "type": "boolean",
                    "default": True,
                    "description": "Include passing pairs in 'matrix' (failing pairs are always listed).",
                },
            },
            "additionalProperties": False,
        },
        "annotations": _READ_ONLY_ANNOTATIONS,
    },
]

_TOOL_SCHEMAS: dict[str, dict[str, Any]] = {t["name"]: t["inputSchema"] for t in TOOLS}


def _check_unexpected_args(tool_name: str, args: dict[str, Any]) -> None:
    allowed = set(_TOOL_SCHEMAS[tool_name]["properties"].keys())
    extra = sorted(set(args.keys()) - allowed)
    if extra:
        raise ValueError(f"Unexpected argument(s) for '{tool_name}': {', '.join(extra)}")


def _validate_str(args: dict[str, Any], key: str, *, required: bool = False, max_len: int = MAX_CONTENT_LEN, default: str = "") -> str:
    if key not in args or args[key] is None:
        if required:
            raise ValueError(f"Missing required argument '{key}'.")
        return default
    val = args[key]
    if not isinstance(val, str):
        raise ValueError(f"'{key}' must be a string.")
    if len(val) > max_len:
        raise ValueError(f"'{key}' exceeds maximum length ({max_len} chars).")
    if required and not val.strip():
        raise ValueError(f"'{key}' must not be empty.")
    return val


def _validate_enum(args: dict[str, Any], key: str, allowed: tuple[str, ...], default: str) -> str:
    if key not in args or args[key] is None:
        return default
    val = args[key]
    if not isinstance(val, str) or val not in allowed:
        raise ValueError(f"'{key}' must be one of {list(allowed)}.")
    return val


def _validate_bool(args: dict[str, Any], key: str, default: bool = False) -> bool:
    if key not in args or args[key] is None:
        return default
    val = args[key]
    if not isinstance(val, bool):
        raise ValueError(f"'{key}' must be a boolean.")
    return val


def _validate_str_list(args: dict[str, Any], key: str, max_items: int = MAX_PALETTE_COLORS) -> list[str] | None:
    if key not in args or args[key] is None:
        return None
    val = args[key]
    if not isinstance(val, list):
        raise ValueError(f"'{key}' must be an array of strings.")
    if len(val) > max_items:
        raise ValueError(f"'{key}' exceeds maximum size ({max_items}).")
    out: list[str] = []
    for item in val:
        if not isinstance(item, str) or not item.strip():
            raise ValueError(f"All items in '{key}' must be non-empty strings.")
        out.append(item.strip())
    return out


def execute_tool(name: str, arguments: dict[str, Any] | None) -> tuple[bool, dict[str, Any] | str]:
    """Execute one MCP tool safely. Returns (is_error, payload)."""
    if name not in _TOOL_SCHEMAS:
        return True, f"Unknown tool: {name!r}"

    args = {} if arguments is None else arguments
    if not isinstance(args, dict):
        return True, "Tool arguments must be a JSON object."

    try:
        _check_unexpected_args(name, args)

        if name == "audit_ui_html_css":
            content = _validate_str(args, "content", required=True)
            css = _validate_str(args, "css", required=False, default="")
            mode = _validate_enum(args, "mode", _VALID_MODES, "auto")
            label = _validate_str(args, "label", required=False, max_len=MAX_LABEL_LEN, default="snippet").strip() or "snippet"
            include_markdown = _validate_bool(args, "include_markdown", False)
            report = audit_ui_string(content, css=css, mode=mode, label=label)
            if include_markdown:
                report["markdown"] = render_audit_markdown(report)
            return False, report

        if name == "check_wcag_contrast":
            fg = _validate_str(args, "foreground", required=True, max_len=128)
            bg = _validate_str(args, "background", required=True, max_len=128)
            return False, evaluate_contrast(fg, bg)

        if name == "extract_design_tokens":
            content = _validate_str(args, "content", required=True)
            mode = _validate_enum(args, "mode", _VALID_MODES, "auto")
            include_inline = _validate_bool(args, "include_inline_styles", True)
            return False, extract_design_tokens_from_string(
                content,
                mode=mode,
                include_inline_styles=include_inline,
            )

        if name == "audit_color_palette":
            raw_palette = args.get("palette")
            palette: dict[str, str] | None = None
            if raw_palette is not None:
                if not isinstance(raw_palette, dict):
                    raise ValueError("'palette' must be an object mapping token names to CSS color strings.")
                if len(raw_palette) > MAX_PALETTE_COLORS:
                    raise ValueError(f"'palette' exceeds maximum size ({MAX_PALETTE_COLORS} colors).")
                palette = {}
                for k, v in raw_palette.items():
                    if not isinstance(k, str) or not k.strip() or not isinstance(v, str) or not v.strip():
                        raise ValueError("All 'palette' keys and values must be non-empty strings.")
                    palette[k.strip()] = v.strip()

            foregrounds = _validate_str_list(args, "foregrounds")
            backgrounds = _validate_str_list(args, "backgrounds")
            brand_color_raw = _validate_str(args, "brand_color", required=False, max_len=128, default="").strip()
            brand_color = brand_color_raw or None
            min_level = _validate_enum(args, "min_level", _VALID_MIN_LEVELS, "aa_normal")
            include_passing = _validate_bool(args, "include_passing", True)

            if palette is not None and len(palette) < 2 and not brand_color:
                raise ValueError("'palette' must contain at least 2 colors (or provide 'brand_color').")

            return False, audit_color_palette(
                palette,
                foregrounds=foregrounds,
                backgrounds=backgrounds,
                brand_color=brand_color,
                min_level=min_level,
                include_passing=include_passing,
            )

        return True, f"Unhandled tool: {name!r}"

    except ValueError as exc:
        return True, f"Invalid input: {exc}"
    except Exception as exc:
        return True, f"Tool execution error ({type(exc).__name__}): {exc}"


def _jsonrpc_result(req_id: Any, result: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _jsonrpc_error(req_id: Any, code: int, message: str, data: Any | None = None) -> dict[str, Any]:
    err: dict[str, Any] = {"code": code, "message": message}
    if data is not None:
        err["data"] = data
    return {"jsonrpc": "2.0", "id": req_id, "error": err}


def handle_rpc_message(msg: Any) -> dict[str, Any] | None:
    """Process a single JSON-RPC 2.0 request or notification. Returns None for notifications."""
    if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0":
        return _jsonrpc_error(None, -32600, "Invalid Request: expected JSON-RPC 2.0 object.")

    method = msg.get("method")
    if not isinstance(method, str) or not method:
        return _jsonrpc_error(msg.get("id"), -32600, "Invalid Request: missing or invalid 'method'.")

    is_notification = "id" not in msg
    req_id = msg.get("id")
    params = msg.get("params")
    if params is None:
        params = {}
    elif not isinstance(params, dict):
        if is_notification:
            return None
        return _jsonrpc_error(req_id, -32602, "Invalid params: expected object.")

    if method.startswith("notifications/") or is_notification:
        return None

    if method == "initialize":
        requested_ver = params.get("protocolVersion")
        proto = requested_ver if requested_ver in SUPPORTED_PROTOCOL_VERSIONS else DEFAULT_PROTOCOL_VERSION
        return _jsonrpc_result(
            req_id,
            {
                "protocolVersion": proto,
                "capabilities": {
                    "tools": {"listChanged": False},
                },
                "serverInfo": {
                    "name": SERVER_NAME,
                    "version": __version__,
                },
            },
        )

    if method == "ping":
        return _jsonrpc_result(req_id, {})

    if method == "tools/list":
        return _jsonrpc_result(req_id, {"tools": TOOLS})

    if method == "tools/call":
        tool_name = params.get("name")
        if not isinstance(tool_name, str) or not tool_name:
            return _jsonrpc_error(req_id, -32602, "Invalid params: missing tool 'name'.")
        if tool_name not in _TOOL_SCHEMAS:
            return _jsonrpc_error(req_id, -32602, f"Unknown tool: {tool_name!r}")
        tool_args = params.get("arguments", {})
        is_error, payload = execute_tool(tool_name, tool_args)
        text = payload if isinstance(payload, str) else json.dumps(payload, indent=2, ensure_ascii=False)
        return _jsonrpc_result(
            req_id,
            {
                "content": [{"type": "text", "text": text}],
                "isError": is_error,
            },
        )

    if method in ("resources/list", "resources/templates/list"):
        key = "resources" if method == "resources/list" else "resourceTemplates"
        return _jsonrpc_result(req_id, {key: []})

    if method == "prompts/list":
        return _jsonrpc_result(req_id, {"prompts": []})

    return _jsonrpc_error(req_id, -32601, f"Method not found: {method!r}")


def run_stdio() -> int:
    """Run newline-delimited JSON-RPC 2.0 MCP server over stdin/stdout."""
    stdout = sys.stdout
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            parsed = json.loads(line)
        except json.JSONDecodeError as exc:
            err = _jsonrpc_error(None, -32700, f"Parse error: {exc}")
            stdout.write(json.dumps(err, separators=(",", ":")) + "\n")
            stdout.flush()
            continue

        if isinstance(parsed, list):
            if not parsed:
                err = _jsonrpc_error(None, -32600, "Invalid Request: empty batch.")
                stdout.write(json.dumps(err, separators=(",", ":")) + "\n")
                stdout.flush()
                continue
            responses = []
            for item in parsed:
                resp = handle_rpc_message(item)
                if resp is not None:
                    responses.append(resp)
            if responses:
                stdout.write(json.dumps(responses, separators=(",", ":")) + "\n")
                stdout.flush()
        else:
            resp = handle_rpc_message(parsed)
            if resp is not None:
                stdout.write(json.dumps(resp, separators=(",", ":")) + "\n")
                stdout.flush()
    return 0


class _SessionStore:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._sessions: set[str] = set()

    def create(self) -> str:
        sid = uuid.uuid4().hex
        with self._lock:
            if len(self._sessions) > 4096:
                self._sessions.clear()
            self._sessions.add(sid)
        return sid

    def delete(self, sid: str) -> None:
        with self._lock:
            self._sessions.discard(sid)


def _make_http_handler(sessions: _SessionStore) -> type[BaseHTTPRequestHandler]:
    class MCPHTTPHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            sys.stderr.write(f"[{SERVER_NAME}] {self.address_string()} - {format % args}\n")

        def _send_cors_headers(self) -> None:
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, DELETE, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, Accept, Mcp-Session-Id, MCP-Protocol-Version")
            self.send_header("Access-Control-Expose-Headers", "Mcp-Session-Id")

        def _send_json(self, status: int, body: Any, *, session_id: str | None = None) -> None:
            data = json.dumps(body, separators=(",", ":")).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            if session_id:
                self.send_header("Mcp-Session-Id", session_id)
            self._send_cors_headers()
            self.end_headers()
            self.wfile.write(data)

        def _send_empty(self, status: int, *, allow: str | None = None) -> None:
            self.send_response(status)
            self.send_header("Content-Length", "0")
            if allow:
                self.send_header("Allow", allow)
            self._send_cors_headers()
            self.end_headers()

        def do_OPTIONS(self) -> None:  # noqa: N802
            self._send_empty(204)

        def do_GET(self) -> None:  # noqa: N802
            path = self.path.split("?", 1)[0]
            if path == "/healthz":
                self._send_json(200, {"status": "ok", "server": SERVER_NAME, "version": __version__, "tools": len(TOOLS)})
                return
            if path == "/":
                self._send_json(
                    200,
                    {
                        "name": SERVER_NAME,
                        "version": __version__,
                        "protocol": DEFAULT_PROTOCOL_VERSION,
                        "transport": "streamable-http",
                        "endpoint": "/mcp",
                        "tools": [t["name"] for t in TOOLS],
                    },
                )
                return
            if path == "/mcp":
                self._send_empty(405, allow="POST, DELETE, OPTIONS")
                return
            self._send_json(404, {"error": "Not found"})

        def do_DELETE(self) -> None:  # noqa: N802
            path = self.path.split("?", 1)[0]
            if path not in ("/mcp", "/"):
                self._send_json(404, {"error": "Not found"})
                return
            sid = self.headers.get("Mcp-Session-Id")
            if sid:
                sessions.delete(sid)
            self._send_empty(204)

        def do_POST(self) -> None:  # noqa: N802
            path = self.path.split("?", 1)[0]
            if path not in ("/mcp", "/"):
                self._send_json(404, {"error": "Not found"})
                return

            cl_raw = self.headers.get("Content-Length")
            try:
                content_length = int(cl_raw) if cl_raw is not None else 0
            except ValueError:
                self._send_json(400, _jsonrpc_error(None, -32700, "Invalid Content-Length header."))
                return
            if content_length < 0 or content_length > MAX_HTTP_BODY_BYTES:
                self._send_json(413, _jsonrpc_error(None, -32600, "Request body exceeds 4 MiB limit."))
                return

            raw_body = self.rfile.read(content_length) if content_length > 0 else b""
            try:
                parsed = json.loads(raw_body.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                self._send_json(400, _jsonrpc_error(None, -32700, f"Parse error: {exc}"))
                return

            sid = self.headers.get("Mcp-Session-Id")
            if isinstance(parsed, list):
                if not parsed:
                    self._send_json(400, _jsonrpc_error(None, -32600, "Invalid Request: empty batch."))
                    return
                responses = []
                for item in parsed:
                    if isinstance(item, dict) and item.get("method") == "initialize" and not sid:
                        sid = sessions.create()
                    resp = handle_rpc_message(item)
                    if resp is not None:
                        responses.append(resp)
                if not responses:
                    self._send_empty(202)
                else:
                    self._send_json(200, responses, session_id=sid)
                return

            if isinstance(parsed, dict) and parsed.get("method") == "initialize" and not sid:
                sid = sessions.create()
            resp = handle_rpc_message(parsed)
            if resp is None:
                self._send_empty(202)
            else:
                self._send_json(200, resp, session_id=sid)

    return MCPHTTPHandler


def run_http(host: str, port: int) -> int:
    sessions = _SessionStore()
    server = ThreadingHTTPServer((host, port), _make_http_handler(sessions))
    sys.stderr.write(
        f"[{SERVER_NAME}] v{__version__} listening on http://{host}:{port}/mcp (Streamable HTTP, MCP {DEFAULT_PROTOCOL_VERSION})\n"
    )
    sys.stderr.flush()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ui-design-audit-mcp",
        description="Zero-dependency offline UI/UX Design System, WCAG 2.1 Contrast, Token Extractor & CRO Audit MCP server (pure Python stdlib).",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--stdio", action="store_true", help="Run over stdio transport (default).")
    mode.add_argument("--http", action="store_true", help="Run over Streamable HTTP transport.")
    parser.add_argument("--host", default="127.0.0.1", help="HTTP bind host (default: 127.0.0.1).")
    parser.add_argument("--port", type=int, default=8080, help="HTTP bind port (default: 8080).")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.http:
        return run_http(args.host, args.port)
    return run_stdio()


if __name__ == "__main__":
    raise SystemExit(main())
