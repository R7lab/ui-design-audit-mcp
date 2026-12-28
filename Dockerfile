FROM python:3.12-slim

LABEL io.modelcontextprotocol.server.name="io.github.R7lab/ui-design-audit-mcp" \
      org.opencontainers.image.title="ui-design-audit-mcp" \
      org.opencontainers.image.description="Zero-dependency offline UI/UX Design System, WCAG 2.1 Contrast, Token Extractor & CRO Audit MCP server" \
      org.opencontainers.image.url="https://github.com/R7lab/ui-design-audit-mcp" \
      org.opencontainers.image.source="https://github.com/R7lab/ui-design-audit-mcp" \
      org.opencontainers.image.licenses="MIT"

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

COPY LICENSE pyproject.toml README.md /app/
COPY ui_design_audit_mcp/ /app/ui_design_audit_mcp/

RUN useradd --system --no-create-home --uid 10001 appuser

USER 10001:10001

ENTRYPOINT ["python3", "-m", "ui_design_audit_mcp", "--stdio"]
CMD []
