# ui-design-audit-mcp

Zero-dependency, 100% offline open-source **UI/UX Design System, WCAG 2.1 Contrast, Design Token & CRO Audit** MCP server (`2025-03-26`), built strictly on the Python 3.10+ standard library.

- **No API keys**, **no pip runtime dependencies**, **no network calls** (`openWorldHint: false`)
- Dual transport: **stdio** (Claude Desktop, Cursor, Windsurf, Cline) & **Streamable HTTP** (`--http --port 8080`)
- Multi-arch GHCR container: `ghcr.io/r7lab/ui-design-audit-mcp:1.0.0` (`linux/amd64`, `linux/arm64`, non-root UID `10001`)
- Official MCP Registry: `io.github.R7lab/ui-design-audit-mcp`

## Tools

| Tool | Purpose |
| --- | --- |
| `audit_ui_html_css` | Full WCAG 2.1 AA/AAA contrast, typography scale, 4px/8px spacing-grid, semantic HTML, focus/tap-target & CTA/above-the-fold CRO audit on HTML/CSS strings (optional Markdown report). |
| `check_wcag_contrast` | Exact WCAG 2.1 relative luminance contrast ratio with alpha compositing, AA/AAA normal & large pass/fail, UI component 3:1 check, and hue-preserving accessible hex foreground fix. |
| `extract_design_tokens` | Extract colors, custom properties, token adoption %, fonts, type-scale ratio, spacing-grid compliance, radii, shadows & z-indexes into `:root` CSS vars and Tailwind `theme.extend` JSON. |
| `audit_color_palette` | Full foreground × background WCAG 2.1 contrast matrix audit for a design system palette, with optional subset filtering, target level (`aa_normal` / `aa_large` / `aaa_normal`), and 50–950 brand ramp generator. |

All 4 tools declare `readOnlyHint: true`, `destructiveHint: false`, `idempotentHint: true`, and `openWorldHint: false`.

## Quick Start

### 1. Docker / GHCR OCI (stdio)

```json
{
  "mcpServers": {
    "ui-design-audit": {
      "command": "docker",
      "args": ["run", "-i", "--rm", "ghcr.io/r7lab/ui-design-audit-mcp:1.0.0"]
    }
  }
}
```

### 2. Local Python (stdio, zero dependencies)

```bash
pip install git+https://github.com/R7lab/ui-design-audit-mcp.git
ui-design-audit-mcp --stdio
```

Or directly from a clone:

```bash
python3 -m ui_design_audit_mcp --stdio
```

### 3. Streamable HTTP

```bash
python3 -m ui_design_audit_mcp --http --host 127.0.0.1 --port 8080
```

Endpoints:
- `POST /mcp` — JSON-RPC 2.0 (`Mcp-Session-Id` issued on `initialize`)
- `GET /healthz` — health & tool count
- `GET /mcp` — `405 Method Not Allowed`
- `DELETE /mcp` — `204 No Content` (session cleanup)

## Upgrade Path & Hosted Ecosystem

- **Pro CLI & Full Batch Workflow (`$9`)**: Need multi-file directory batch audits, standalone dark-mode HTML visual reports, CI gating, and brand palette CLI automation? Grab **[UI/UX Design System, WCAG Contrast & CRO Audit Pro](https://www.agensi.io/skills/ui-ux-design-system-wcag-contrast-cro-audit-pro)**.
- **Hosted Remote MCP Hub**: Explore R7lab's live remote Streamable HTTP MCP suite at **[https://r7ai.xyz/mcp](https://r7ai.xyz/mcp)**.

## Development & Tests

```bash
python3 -m compileall -q ui_design_audit_mcp tests
python3 -m unittest discover -s tests -v
```

## License

MIT © 2026 R7lab
