"""Allow running the MCP server via `python -m ui_design_audit_mcp`."""

from .server import main

if __name__ == "__main__":
    raise SystemExit(main())
