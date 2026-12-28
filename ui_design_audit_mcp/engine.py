"""Pure Python 3.10+ stdlib UI/UX Design System, WCAG 2.1 Contrast, Token & CRO Audit Engine.

100% offline, zero external dependencies, zero filesystem reads in audit calls.
"""

from __future__ import annotations

import colorsys
import re
from collections import Counter
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import Any

# Standard CSS named colors covering common design tokens.
NAMED_COLORS: dict[str, str] = {
    "black": "#000000", "white": "#ffffff", "red": "#ff0000", "green": "#008000",
    "blue": "#0000ff", "yellow": "#ffff00", "cyan": "#00ffff", "magenta": "#ff00ff",
    "silver": "#c0c0c0", "gray": "#808080", "grey": "#808080", "maroon": "#800000",
    "olive": "#808000", "purple": "#800080", "teal": "#008080", "navy": "#000080",
    "orange": "#ffa500", "orangered": "#ff4500", "coral": "#ff7f50", "tomato": "#ff6347",
    "gold": "#ffd700", "lime": "#00ff00", "aqua": "#00ffff", "indigo": "#4b0082",
    "violet": "#ee82ee", "pink": "#ffc0cb", "crimson": "#dc143c", "firebrick": "#b22222",
    "darkred": "#8b0000", "darkblue": "#00008b", "darkgreen": "#006400", "darkgray": "#a9a9a9",
    "darkgrey": "#a9a9a9", "lightgray": "#d3d3d3", "lightgrey": "#d3d3d3", "dimgray": "#696969",
    "dimgrey": "#696969", "slategray": "#708090", "slategrey": "#708090", "darkslategray": "#2f4f4f",
    "lightslategray": "#778899", "steelblue": "#4682b4", "royalblue": "#4169e1",
    "dodgerblue": "#1e90ff", "skyblue": "#87ceeb", "deepskyblue": "#00bfff",
    "lightskyblue": "#87cefa", "midnightblue": "#191970", "cornflowerblue": "#6495ed",
    "rebeccapurple": "#663399", "blueviolet": "#8a2be2", "mediumpurple": "#9370db",
    "lavender": "#e6e6fa", "plum": "#dda0dd", "hotpink": "#ff69b4", "deeppink": "#ff1493",
    "salmon": "#fa8072", "peachpuff": "#ffdab9", "khaki": "#f0e68c", "beige": "#f5f5dc",
    "ivory": "#fffff0", "linen": "#faf0e6", "snow": "#fffafa", "whitesmoke": "#f5f5f5",
    "gainsboro": "#dcdcdc", "aliceblue": "#f0f8ff", "ghostwhite": "#f8f8ff",
    "mintcream": "#f5fffa", "honeydew": "#f0fff0", "azure": "#f0ffff", "wheat": "#f5deb3",
    "tan": "#d2b48c", "peru": "#cd853f", "chocolate": "#d2691e", "sienna": "#a0522d",
    "brown": "#a52a2a", "forestgreen": "#228b22", "seagreen": "#2e8b57", "mediumseagreen": "#3cb371",
    "emerald": "#10b981", "turquoise": "#40e0d0", "cadetblue": "#5f9ea0", "chartreuse": "#7fff00",
    "yellowgreen": "#9acd32", "lawngreen": "#7cfc00", "limegreen": "#32cd32", "aquamarine": "#7fffd4",
    "powderblue": "#b0e0e6", "lightblue": "#add8e6", "lightcoral": "#f08080", "lightyellow": "#ffffe0",
}

VAGUE_CTA_TEXTS = {
    "submit", "click", "click here", "here", "learn more", "more", "go", "ok", "send",
    "read more", "continue", "next", "enter", "info", "details", "link",
}
ACTION_CTA_WORDS = {
    "start", "get", "try", "book", "claim", "download", "build", "create", "launch",
    "audit", "scan", "compare", "request", "schedule", "unlock", "buy", "join", "free",
    "trial", "demo", "quote", "install", "upgrade", "signup", "sign up", "subscribe",
}
TRUST_KEYWORDS = (
    "testimonial", "review", "customer", "trusted by", "used by", "case study",
    "guarantee", "refund", "cancel anytime", "soc 2", "soc2", "gdpr", "iso 27001",
    "money-back", "no credit card", "rated", "stars", "pricing", "faq", "security",
    "verified", "enterprise", "uptime", "sla",
)
SYSTEM_GENERIC_FONTS = {
    "sans-serif", "serif", "monospace", "cursive", "fantasy", "system-ui",
    "-apple-system", "blinkmacsystemfont", "ui-sans-serif", "ui-serif", "ui-monospace",
    "inherit", "initial", "unset", "revert",
}

_COLOR_TOKEN_RE = re.compile(
    r"#[0-9a-fA-F]{3,8}|rgba?\([^)]+\)|hsla?\([^)]+\)|\b[a-zA-Z]{3,20}\b"
)


# ---------------------------------------------------------------------------
# Color parsing & WCAG 2.1 luminance math
# ---------------------------------------------------------------------------

def _clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, v))


def parse_color(raw: str) -> tuple[int, int, int, float] | None:
    """Parse hex, rgb/rgba, hsl/hsla, or CSS named color into (r, g, b, a)."""
    if not raw or not isinstance(raw, str):
        return None
    s = raw.strip().lower()
    if s == "transparent":
        return (0, 0, 0, 0.0)
    if s in ("currentcolor", "inherit", "initial", "unset", "none"):
        return None
    if s in NAMED_COLORS:
        s = NAMED_COLORS[s]
    if s.startswith("#"):
        hx = s[1:]
        try:
            if len(hx) == 3:
                r, g, b = (int(c * 2, 16) for c in hx)
                return (r, g, b, 1.0)
            if len(hx) == 4:
                r, g, b, a = (int(c * 2, 16) for c in hx)
                return (r, g, b, a / 255.0)
            if len(hx) == 6:
                return (int(hx[0:2], 16), int(hx[2:4], 16), int(hx[4:6], 16), 1.0)
            if len(hx) == 8:
                return (int(hx[0:2], 16), int(hx[2:4], 16), int(hx[4:6], 16), int(hx[6:8], 16) / 255.0)
        except ValueError:
            return None
        return None

    m = re.match(r"rgba?\(\s*([^)]+)\s*\)", s)
    if m:
        body = m.group(1).replace("/", " ")
        parts = [p for p in re.split(r"[\s,]+", body.strip()) if p]
        if len(parts) < 3:
            return None

        def _chan(tok: str) -> int:
            if tok.endswith("%"):
                return round(_clamp(float(tok[:-1]) / 100.0) * 255)
            return round(_clamp(float(tok) / 255.0) * 255)

        try:
            r, g, b = _chan(parts[0]), _chan(parts[1]), _chan(parts[2])
            a = 1.0
            if len(parts) >= 4:
                a = float(parts[3][:-1]) / 100.0 if parts[3].endswith("%") else float(parts[3])
            return (r, g, b, _clamp(a))
        except ValueError:
            return None

    m = re.match(r"hsla?\(\s*([^)]+)\s*\)", s)
    if m:
        body = m.group(1).replace("/", " ")
        parts = [p for p in re.split(r"[\s,]+", body.strip()) if p]
        if len(parts) < 3:
            return None
        try:
            h_tok = parts[0].replace("deg", "")
            h = (float(h_tok) % 360.0) / 360.0
            sat = _clamp(float(parts[1].rstrip("%")) / 100.0)
            lit = _clamp(float(parts[2].rstrip("%")) / 100.0)
            r_f, g_f, b_f = colorsys.hls_to_rgb(h, lit, sat)
            a = 1.0
            if len(parts) >= 4:
                a = float(parts[3][:-1]) / 100.0 if parts[3].endswith("%") else float(parts[3])
            return (round(r_f * 255), round(g_f * 255), round(b_f * 255), _clamp(a))
        except ValueError:
            return None
    return None


def _extract_first_color(raw: str) -> str | None:
    """Extract the first recognizable CSS color token from a shorthand value."""
    for match in _COLOR_TOKEN_RE.finditer(raw):
        tok = match.group(0)
        if parse_color(tok) is not None:
            return tok
    return None


def rgba_to_hex(rgba: tuple[int, int, int, float]) -> str:
    return f"#{rgba[0]:02x}{rgba[1]:02x}{rgba[2]:02x}"


def composite_over(fg: tuple[int, int, int, float], bg: tuple[int, int, int, float]) -> tuple[int, int, int]:
    a = fg[3]
    r = round(fg[0] * a + bg[0] * (1.0 - a))
    g = round(fg[1] * a + bg[1] * (1.0 - a))
    b = round(fg[2] * a + bg[2] * (1.0 - a))
    return (max(0, min(255, r)), max(0, min(255, g)), max(0, min(255, b)))


def _lin(c: int) -> float:
    s = c / 255.0
    return s / 12.92 if s <= 0.04045 else ((s + 0.055) / 1.055) ** 2.4


def relative_luminance(rgb: tuple[int, int, int]) -> float:
    return 0.2126 * _lin(rgb[0]) + 0.7152 * _lin(rgb[1]) + 0.0722 * _lin(rgb[2])


def contrast_ratio(fg_rgb: tuple[int, int, int], bg_rgb: tuple[int, int, int]) -> float:
    l1 = relative_luminance(fg_rgb)
    l2 = relative_luminance(bg_rgb)
    lighter, darker = (l1, l2) if l1 >= l2 else (l2, l1)
    return (lighter + 0.05) / (darker + 0.05)


def suggest_accessible_fg(fg_rgb: tuple[int, int, int], bg_rgb: tuple[int, int, int], target: float = 4.5) -> str:
    """Shift foreground lightness in HLS space while keeping hue/saturation to meet target ratio."""
    if contrast_ratio(fg_rgb, bg_rgb) >= target:
        return rgba_to_hex((*fg_rgb, 1.0))
    bg_lum = relative_luminance(bg_rgb)
    h, l, s = colorsys.rgb_to_hls(fg_rgb[0] / 255.0, fg_rgb[1] / 255.0, fg_rgb[2] / 255.0)
    directions = (1, -1) if bg_lum < 0.5 else (-1, 1)
    for d in directions:
        step_l = l
        for _ in range(100):
            step_l = _clamp(step_l + d * 0.01)
            cand_f = colorsys.hls_to_rgb(h, step_l, s)
            cand = (round(cand_f[0] * 255), round(cand_f[1] * 255), round(cand_f[2] * 255))
            if contrast_ratio(cand, bg_rgb) >= target:
                return rgba_to_hex((*cand, 1.0))
    return "#ffffff" if bg_lum < 0.5 else "#111827"


def _contrast_grade(ratio: float) -> str:
    if ratio >= 7.0:
        return "AAA"
    if ratio >= 4.5:
        return "AA"
    if ratio >= 3.0:
        return "AA_LARGE"
    return "FAIL"


def evaluate_contrast(fg_raw: str, bg_raw: str) -> dict[str, Any]:
    fg = parse_color(fg_raw)
    bg = parse_color(bg_raw)
    if fg is None or bg is None:
        raise ValueError(f"Could not parse color(s): fg={fg_raw!r}, bg={bg_raw!r}")
    bg_rgb = (bg[0], bg[1], bg[2]) if bg[3] >= 0.99 else composite_over(bg, (255, 255, 255, 1.0))
    fg_rgb = composite_over(fg, (*bg_rgb, 1.0))
    ratio = round(contrast_ratio(fg_rgb, bg_rgb), 2)
    return {
        "foreground_input": fg_raw,
        "background_input": bg_raw,
        "foreground_hex": rgba_to_hex((*fg_rgb, 1.0)),
        "background_hex": rgba_to_hex((*bg_rgb, 1.0)),
        "foreground_luminance": round(relative_luminance(fg_rgb), 4),
        "background_luminance": round(relative_luminance(bg_rgb), 4),
        "ratio": ratio,
        "wcag_grade": _contrast_grade(ratio),
        "aa_normal_4_5": ratio >= 4.5,
        "aa_large_3_0": ratio >= 3.0,
        "aaa_normal_7_0": ratio >= 7.0,
        "aaa_large_4_5": ratio >= 4.5,
        "ui_component_3_0": ratio >= 3.0,
        "suggested_aa_fg": suggest_accessible_fg(fg_rgb, bg_rgb, 4.5),
        "suggested_aaa_fg": suggest_accessible_fg(fg_rgb, bg_rgb, 7.0),
    }


def generate_brand_ramp(brand_hex: str) -> dict[str, Any]:
    rgba = parse_color(brand_hex)
    if rgba is None:
        raise ValueError(f"Invalid brand color: {brand_hex!r}")
    h, _l, s = colorsys.rgb_to_hls(rgba[0] / 255.0, rgba[1] / 255.0, rgba[2] / 255.0)
    stops = [
        ("50", 0.96, s * 0.65), ("100", 0.91, s * 0.72), ("200", 0.82, s * 0.80),
        ("300", 0.71, s * 0.88), ("400", 0.58, s * 0.95), ("500", 0.47, s),
        ("600", 0.39, min(1.0, s * 1.04)), ("700", 0.32, min(1.0, s * 1.05)),
        ("800", 0.25, s * 0.96), ("900", 0.19, s * 0.88), ("950", 0.12, s * 0.80),
    ]
    white_rgb = (255, 255, 255)
    dark_rgb = (15, 23, 42)
    scale: dict[str, Any] = {}
    for label, lit, sat in stops:
        r_f, g_f, b_f = colorsys.hls_to_rgb(h, lit, _clamp(sat))
        rgb = (round(r_f * 255), round(g_f * 255), round(b_f * 255))
        hx = rgba_to_hex((*rgb, 1.0))
        cw = round(contrast_ratio(rgb, white_rgb), 2)
        cd = round(contrast_ratio(rgb, dark_rgb), 2)
        scale[label] = {
            "hex": hx,
            "contrast_vs_white": cw,
            "contrast_vs_slate900": cd,
            "best_text": "#ffffff" if cw >= cd else "#0f172a",
            "aa_on_white": cw >= 4.5,
            "aa_on_slate900": cd >= 4.5,
        }
    return {
        "brand_input": brand_hex,
        "scale": scale,
        "css_vars": "\n".join(f"  --brand-{k}: {v['hex']};" for k, v in scale.items()),
        "tailwind_snippet": {"theme": {"extend": {"colors": {"brand": {k: v["hex"] for k, v in scale.items()}}}}},
    }


def _resolve_token_entry(entry: str, palette_norm: dict[str, str]) -> tuple[str, str]:
    """Return (label, color_value) from either a palette token name or raw CSS color."""
    if entry in palette_norm:
        return entry, palette_norm[entry]
    if parse_color(entry) is not None:
        return entry, entry
    raise ValueError(f"Unknown palette token or invalid color: {entry!r}")


def audit_color_palette(
    palette: dict[str, str] | None = None,
    *,
    foregrounds: list[str] | None = None,
    backgrounds: list[str] | None = None,
    brand_color: str | None = None,
    min_level: str = "aa_normal",
    include_passing: bool = True,
) -> dict[str, Any]:
    """Audit foreground x background WCAG 2.1 contrast matrix for a design system palette."""
    level_key_map = {
        "aa_normal": ("aa_normal_4_5", 4.5),
        "aa_large": ("aa_large_3_0", 3.0),
        "aaa_normal": ("aaa_normal_7_0", 7.0),
    }
    if min_level not in level_key_map:
        raise ValueError(f"Unsupported min_level: {min_level!r}")
    pass_field, target_ratio = level_key_map[min_level]

    brand_ramp: dict[str, Any] | None = None
    if brand_color:
        brand_ramp = generate_brand_ramp(brand_color)

    if palette:
        palette_norm: dict[str, str] = {}
        for name, col in palette.items():
            parsed = parse_color(col)
            if parsed is None:
                raise ValueError(f"Invalid color for token {name!r}: {col!r}")
            palette_norm[str(name)] = col
        fg_items = (
            [_resolve_token_entry(x, palette_norm) for x in foregrounds]
            if foregrounds
            else list(palette_norm.items())
        )
        bg_items = (
            [_resolve_token_entry(x, palette_norm) for x in backgrounds]
            if backgrounds
            else list(palette_norm.items())
        )
    elif brand_ramp is not None:
        palette_norm = {
            f"brand-{k}": v["hex"]
            for k, v in brand_ramp["scale"].items()
            if k in ("50", "100", "300", "500", "600", "700", "900", "950")
        }
        palette_norm["white"] = "#ffffff"
        palette_norm["slate-900"] = "#0f172a"
        fg_items = [(k, v) for k, v in palette_norm.items() if k.startswith("brand-")]
        bg_items = [("white", "#ffffff"), ("slate-900", "#0f172a")]
        if foregrounds:
            fg_items = [_resolve_token_entry(x, palette_norm) for x in foregrounds]
        if backgrounds:
            bg_items = [_resolve_token_entry(x, palette_norm) for x in backgrounds]
    else:
        raise ValueError("Provide either 'palette' (object of token -> color) or 'brand_color'.")

    matrix: list[dict[str, Any]] = []
    failing: list[dict[str, Any]] = []
    aa_norm_pass = 0
    aa_large_pass = 0
    aaa_norm_pass = 0
    target_pass = 0

    for fg_name, fg_col in fg_items:
        for bg_name, bg_col in bg_items:
            if fg_name == bg_name and not (foregrounds or backgrounds):
                continue
            ev = evaluate_contrast(fg_col, bg_col)
            passes_target = bool(ev[pass_field])
            if ev["aa_normal_4_5"]:
                aa_norm_pass += 1
            if ev["aa_large_3_0"]:
                aa_large_pass += 1
            if ev["aaa_normal_7_0"]:
                aaa_norm_pass += 1
            if passes_target:
                target_pass += 1

            row = {
                "foreground_token": fg_name,
                "foreground_hex": ev["foreground_hex"],
                "background_token": bg_name,
                "background_hex": ev["background_hex"],
                "ratio": ev["ratio"],
                "wcag_grade": ev["wcag_grade"],
                "passes_target": passes_target,
                "aa_normal_4_5": ev["aa_normal_4_5"],
                "aa_large_3_0": ev["aa_large_3_0"],
                "aaa_normal_7_0": ev["aaa_normal_7_0"],
                "suggested_aa_fg": ev["suggested_aa_fg"],
                "suggested_aaa_fg": ev["suggested_aaa_fg"],
            }
            if not passes_target:
                failing.append(row)
            if include_passing or not passes_target:
                matrix.append(row)

    total = len(failing) + target_pass
    result: dict[str, Any] = {
        "schema_version": "1.0",
        "min_level": min_level,
        "target_ratio": target_ratio,
        "palette_size": len(palette_norm),
        "summary": {
            "total_pairs": total,
            "passing_pairs": target_pass,
            "failing_pairs": len(failing),
            "target_pass_rate_pct": round((target_pass / total) * 100.0, 1) if total else 0.0,
            "aa_normal_pass_pct": round((aa_norm_pass / total) * 100.0, 1) if total else 0.0,
            "aa_large_pass_pct": round((aa_large_pass / total) * 100.0, 1) if total else 0.0,
            "aaa_normal_pass_pct": round((aaa_norm_pass / total) * 100.0, 1) if total else 0.0,
        },
        "failing_pairs": sorted(failing, key=lambda r: r["ratio"]),
        "matrix": matrix,
    }
    if brand_ramp is not None:
        result["brand_ramp"] = brand_ramp
    return result


# ---------------------------------------------------------------------------
# CSS parsing, spacing grid, typography & token extraction
# ---------------------------------------------------------------------------

def _strip_css_comments(css: str) -> str:
    return re.sub(r"/\*.*?\*/", "", css, flags=re.S)


def _parse_decls(block: str) -> dict[str, str]:
    decls: dict[str, str] = {}
    for part in block.split(";"):
        if ":" not in part:
            continue
        prop, val = part.split(":", 1)
        p = prop.strip().lower()
        v = val.strip()
        if p and v:
            decls[p] = v
    return decls


def parse_css_rules(css_text: str) -> list[tuple[str, dict[str, str]]]:
    cleaned = _strip_css_comments(css_text)
    rules: list[tuple[str, dict[str, str]]] = []
    for m in re.finditer(r"([^{}]+)\{([^{}]+)\}", cleaned):
        sel = " ".join(m.group(1).strip().split())
        if sel.startswith("@") and not sel.startswith("@layer"):
            continue
        decls = _parse_decls(m.group(2))
        if decls:
            rules.append((sel, decls))
    return rules


def _resolve_var(val: str, css_vars: dict[str, str]) -> str:
    out = val.strip()
    for _ in range(4):
        m = re.search(r"var\(\s*(--[a-zA-Z0-9_-]+)(?:\s*,\s*([^)]+))?\s*\)", out)
        if not m:
            break
        key = m.group(1).lower()
        fallback = (m.group(2) or "").strip()
        rep = css_vars.get(key, fallback)
        if not rep:
            break
        out = out[: m.start()] + rep + out[m.end() :]
    return out


def _length_to_px(tok: str) -> float | None:
    t = tok.strip().lower()
    m = re.match(r"^(-?\d+(?:\.\d+)?)(px|rem|em)$", t)
    if not m:
        return None
    n = float(m.group(1))
    unit = m.group(2)
    return n if unit == "px" else n * 16.0


def extract_design_tokens(css_blocks: list[str], inline_styles: list[str] | None = None) -> dict[str, Any]:
    rules: list[tuple[str, dict[str, str]]] = []
    for block in css_blocks:
        rules.extend(parse_css_rules(block))

    css_vars: dict[str, str] = {}
    for sel, decls in rules:
        if ":root" in sel or sel == "html" or "[data-theme" in sel:
            for k, v in decls.items():
                if k.startswith("--"):
                    css_vars[k.lower()] = v
    for _sel, decls in rules:
        for k, v in decls.items():
            if k.startswith("--") and k.lower() not in css_vars:
                css_vars[k.lower()] = v

    all_decl_lists: list[tuple[str, dict[str, str]]] = list(rules)
    for idx, st in enumerate(inline_styles or []):
        d = _parse_decls(st)
        if d:
            all_decl_lists.append((f"[inline #{idx + 1}]", d))

    colors: Counter[str] = Counter()
    hardcoded_color_uses = 0
    var_color_uses = 0
    font_sizes_px: list[float] = []
    body_font_sizes: list[float] = []
    line_heights: list[float] = []
    font_families: Counter[str] = Counter()
    spacing_values_px: list[tuple[str, str, float]] = []
    radii_values: Counter[str] = Counter()
    shadows: list[str] = []
    z_indexes: list[tuple[str, int]] = []
    focus_none_selectors: list[str] = []
    tap_height_warnings: list[tuple[str, float]] = []
    contrast_pairs: list[dict[str, Any]] = []

    color_props = {"color", "background", "background-color", "border-color", "fill", "stroke"}
    spacing_props = {
        "padding", "padding-top", "padding-right", "padding-bottom", "padding-left",
        "margin", "margin-top", "margin-right", "margin-bottom", "margin-left",
        "gap", "row-gap", "column-gap",
    }

    for sel, decls in all_decl_lists:
        sel_low = sel.lower()
        outline_val = decls.get("outline", "").lower()
        outline_w = decls.get("outline-width", "").lower()
        if (":focus" in sel_low or "button" in sel_low or "input" in sel_low or sel_low == "a") and (
            outline_val in ("none", "0", "0px") or outline_w in ("0", "0px")
        ):
            if "box-shadow" not in decls and "border-color" not in decls:
                focus_none_selectors.append(sel)

        if any(k in sel_low for k in ("button", ".btn", ".cta", "a.btn", "input[type")):
            for hp in ("height", "min-height"):
                if hp in decls:
                    px = _length_to_px(_resolve_var(decls[hp], css_vars))
                    if px is not None and 0 < px < 44:
                        tap_height_warnings.append((sel, round(px, 1)))

        raw_fg = decls.get("color")
        raw_bg = decls.get("background-color") or decls.get("background")
        if raw_fg and raw_bg and "gradient(" not in raw_bg.lower() and "url(" not in raw_bg.lower():
            fg_res = _extract_first_color(_resolve_var(raw_fg, css_vars))
            bg_res = _extract_first_color(_resolve_var(raw_bg, css_vars))
            if fg_res and bg_res:
                bg_parsed = parse_color(bg_res)
                if bg_parsed and bg_parsed[3] > 0.05:
                    try:
                        ev = evaluate_contrast(fg_res, bg_res)
                        ev["selector"] = sel
                        contrast_pairs.append(ev)
                    except ValueError:
                        pass

        for prop, raw_val in decls.items():
            if prop.startswith("--"):
                parsed_var = parse_color(raw_val)
                if parsed_var and parsed_var[3] > 0.05:
                    colors[rgba_to_hex(parsed_var)] += 1
                continue
            val = _resolve_var(raw_val, css_vars)
            if prop in color_props:
                if "var(" in raw_val:
                    var_color_uses += 1
                for tok in _COLOR_TOKEN_RE.findall(val):
                    parsed = parse_color(tok)
                    if parsed and parsed[3] > 0.05:
                        colors[rgba_to_hex(parsed)] += 1
                        if "var(" not in raw_val:
                            hardcoded_color_uses += 1
            elif prop == "font-size":
                px = _length_to_px(val)
                if px and 4 <= px <= 200:
                    font_sizes_px.append(round(px, 2))
                    if sel_low in ("body", "html", "p", "main", "li", "td", ".body") or sel_low.startswith("[inline"):
                        body_font_sizes.append(round(px, 2))
            elif prop == "line-height":
                if re.match(r"^\d+(?:\.\d+)?$", val.strip()):
                    line_heights.append(float(val.strip()))
            elif prop == "font-family":
                first = val.split(",")[0].strip().strip("'\"")
                if first and first.lower() not in SYSTEM_GENERIC_FONTS:
                    font_families[first] += 1
            elif prop in spacing_props:
                for tok in val.split():
                    px = _length_to_px(tok)
                    if px is not None and px > 0:
                        spacing_values_px.append((sel, prop, round(px, 2)))
            elif prop == "border-radius":
                radii_values[val] += 1
            elif prop == "box-shadow" and val.lower() != "none":
                shadows.append(val)
            elif prop == "z-index":
                if re.match(r"^-?\d+$", val.strip()):
                    z_indexes.append((sel, int(val.strip())))

    total_sp = len(spacing_values_px)
    on_4px = sum(1 for _, _, px in spacing_values_px if abs(px - round(px / 4.0) * 4.0) < 0.05)
    on_8px = sum(1 for _, _, px in spacing_values_px if abs(px - round(px / 8.0) * 8.0) < 0.05)
    off_grid_items = [
        {"selector": s, "property": p, "px": px}
        for s, p, px in spacing_values_px
        if abs(px - round(px / 4.0) * 4.0) >= 0.05 and px > 2
    ]

    unique_sizes = sorted(set(font_sizes_px))
    ratios: list[float] = []
    for a, b in zip(unique_sizes, unique_sizes[1:]):
        if a > 0 and b / a <= 2.5:
            ratios.append(round(b / a, 2))
    median_ratio = round(sorted(ratios)[len(ratios) // 2], 2) if ratios else None

    top_colors = [c for c, _ in colors.most_common(12)]
    tailwind_colors = {f"palette-{i + 1}": hx for i, hx in enumerate(top_colors)}
    spacing_scale = sorted({int(px) if px.is_integer() else px for _, _, px in spacing_values_px if px <= 160})
    css_root_lines = [":root {"]
    for k, v in list(css_vars.items())[:24]:
        css_root_lines.append(f"  {k}: {v};")
    if not css_vars:
        for i, hx in enumerate(top_colors):
            css_root_lines.append(f"  --color-palette-{i + 1}: {hx};")
    css_root_lines.append("}")

    return {
        "css_custom_properties": css_vars,
        "colors_top": [{"hex": c, "count": n} for c, n in colors.most_common(16)],
        "unique_color_count": len(colors),
        "var_color_uses": var_color_uses,
        "hardcoded_color_uses": hardcoded_color_uses,
        "token_adoption_pct": round(
            (var_color_uses / max(1, var_color_uses + hardcoded_color_uses)) * 100.0, 1
        ) if (var_color_uses + hardcoded_color_uses) > 0 else 0.0,
        "font_families": [{"family": f, "count": n} for f, n in font_families.most_common(8)],
        "font_sizes_px": unique_sizes,
        "body_font_sizes_px": sorted(set(body_font_sizes)),
        "line_heights": sorted(set(round(x, 2) for x in line_heights)),
        "type_scale_median_ratio": median_ratio,
        "spacing_total_declarations": total_sp,
        "spacing_4px_grid_pct": round((on_4px / total_sp) * 100.0, 1) if total_sp else 100.0,
        "spacing_8px_grid_pct": round((on_8px / total_sp) * 100.0, 1) if total_sp else 100.0,
        "spacing_off_grid": off_grid_items[:25],
        "radii_values": [{"value": r, "count": n} for r, n in radii_values.most_common(10)],
        "shadow_count": len(shadows),
        "max_z_index": max((z for _, z in z_indexes), default=0),
        "high_z_indexes": [{"selector": s, "z": z} for s, z in z_indexes if z >= 999][:10],
        "focus_none_selectors": sorted(set(focus_none_selectors)),
        "tap_height_warnings": [{"selector": s, "px": px} for s, px in tap_height_warnings[:15]],
        "contrast_pairs": contrast_pairs,
        "generated_css_root": "\n".join(css_root_lines),
        "generated_tailwind_theme": {
            "theme": {
                "extend": {
                    "colors": tailwind_colors,
                    "fontFamily": {"primary": [font_families.most_common(1)[0][0], "sans-serif"]} if font_families else {},
                    "spacing": {str(v): f"{v}px" for v in spacing_scale[:16]},
                    "borderRadius": {f"r-{i + 1}": r for i, (r, _) in enumerate(radii_values.most_common(6))},
                }
            }
        },
    }


# ---------------------------------------------------------------------------
# HTML Static Analyzer
# ---------------------------------------------------------------------------

@dataclass
class HtmlAuditData:
    has_doctype: bool = False
    html_lang: str = ""
    title: str = ""
    has_viewport: bool = False
    has_meta_desc: bool = False
    landmarks: Counter[str] = field(default_factory=Counter)
    headings: list[tuple[int, str]] = field(default_factory=list)
    images: list[dict[str, Any]] = field(default_factory=list)
    ctas: list[dict[str, Any]] = field(default_factory=list)
    empty_interactive: list[str] = field(default_factory=list)
    inputs: list[dict[str, Any]] = field(default_factory=list)
    labels_for: set[str] = field(default_factory=set)
    tabindex_positive: list[str] = field(default_factory=list)
    style_blocks: list[str] = field(default_factory=list)
    inline_styles: list[str] = field(default_factory=list)
    all_text_parts: list[str] = field(default_factory=list)
    forms_count: int = 0
    form_field_counts: list[int] = field(default_factory=list)


class StaticUiParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.data = HtmlAuditData()
        self._in_style = False
        self._in_script = False
        self._in_title = False
        self._active_heading: int | None = None
        self._heading_buf: list[str] = []
        self._active_cta: dict[str, Any] | None = None
        self._cta_buf: list[str] = []
        self._label_depth = 0
        self._form_depth = 0
        self._current_form_fields = 0

    def handle_decl(self, decl: str) -> None:
        if decl.strip().lower().startswith("doctype html"):
            self.data.has_doctype = True

    def handle_starttag(self, tag: str, attrs_list: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        attrs = {k.lower(): (v or "") for k, v in attrs_list}
        if attrs.get("style"):
            self.data.inline_styles.append(attrs["style"])
        if attrs.get("tabindex"):
            try:
                if int(attrs["tabindex"]) > 0:
                    self.data.tabindex_positive.append(f"<{t} tabindex={attrs['tabindex']}>")
            except ValueError:
                pass

        if t == "html":
            self.data.html_lang = attrs.get("lang", "").strip()
        elif t == "title":
            self._in_title = True
        elif t == "style":
            self._in_style = True
        elif t == "script":
            self._in_script = True
        elif t == "meta":
            name = attrs.get("name", "").lower()
            if name == "viewport":
                self.data.has_viewport = True
            elif name == "description" and attrs.get("content", "").strip():
                self.data.has_meta_desc = True
        elif t in ("header", "nav", "main", "footer", "aside", "section", "article"):
            self.data.landmarks[t] += 1
        elif t in ("h1", "h2", "h3", "h4", "h5", "h6"):
            self._active_heading = int(t[1])
            self._heading_buf = []
        elif t == "img":
            self.data.images.append({
                "src": attrs.get("src", ""),
                "alt": attrs.get("alt"),
                "has_alt_attr": "alt" in attrs,
                "has_dimensions": bool(attrs.get("width") and attrs.get("height")),
            })
        elif t == "label":
            self._label_depth += 1
            if attrs.get("for"):
                self.data.labels_for.add(attrs["for"])
        elif t == "form":
            self._form_depth += 1
            self.data.forms_count += 1
            self._current_form_fields = 0
        elif t in ("input", "select", "textarea"):
            itype = attrs.get("type", "text").lower()
            if itype not in ("hidden", "submit", "button", "reset"):
                if self._form_depth > 0:
                    self._current_form_fields += 1
                self.data.inputs.append({
                    "tag": t,
                    "type": itype,
                    "id": attrs.get("id", ""),
                    "name": attrs.get("name", ""),
                    "has_aria": bool(attrs.get("aria-label") or attrs.get("aria-labelledby")),
                    "wrapped_in_label": self._label_depth > 0,
                    "placeholder": attrs.get("placeholder", ""),
                })
        elif t in ("button", "a"):
            cls = attrs.get("class", "").lower()
            is_cta = (t == "button") or any(k in cls for k in ("btn", "cta", "button", "primary"))
            self._active_cta = {
                "tag": t,
                "is_cta": is_cta,
                "href": attrs.get("href", ""),
                "class": cls,
                "aria_label": attrs.get("aria-label", "").strip(),
                "position_order": len(self.data.all_text_parts),
            }
            self._cta_buf = []

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t == "title":
            self._in_title = False
        elif t == "style":
            self._in_style = False
        elif t == "script":
            self._in_script = False
        elif t == "label" and self._label_depth > 0:
            self._label_depth -= 1
        elif t == "form" and self._form_depth > 0:
            self.data.form_field_counts.append(self._current_form_fields)
            self._form_depth -= 1
        elif t in ("h1", "h2", "h3", "h4", "h5", "h6") and self._active_heading == int(t[1]):
            text = " ".join("".join(self._heading_buf).split())
            self.data.headings.append((self._active_heading, text))
            self._active_heading = None
        elif t in ("button", "a") and self._active_cta and self._active_cta["tag"] == t:
            label = " ".join("".join(self._cta_buf).split()) or self._active_cta["aria_label"]
            if not label:
                self.data.empty_interactive.append(f"<{t} class={self._active_cta['class']!r}>")
            if self._active_cta["is_cta"]:
                self.data.ctas.append({
                    "tag": t,
                    "text": label,
                    "class": self._active_cta["class"],
                    "href": self._active_cta["href"],
                    "early": self._active_cta["position_order"] < 40,
                })
            self._active_cta = None

    def handle_data(self, chunk: str) -> None:
        if self._in_style:
            self.data.style_blocks.append(chunk)
            return
        if self._in_script:
            return
        if self._in_title:
            self.data.title += chunk
        stripped = chunk.strip()
        if stripped:
            self.data.all_text_parts.append(stripped)
        if self._active_heading is not None:
            self._heading_buf.append(chunk)
        if self._active_cta is not None:
            self._cta_buf.append(chunk)


def _detect_css_only(raw_text: str, mode: str) -> bool:
    if mode == "css":
        return True
    if mode == "html":
        return False
    low = raw_text.lower()
    return (
        "<html" not in low
        and "<div" not in low
        and "<main" not in low
        and "<body" not in low
        and "<button" not in low
        and "{" in raw_text
        and ":" in raw_text
        and not raw_text.lstrip().startswith("<")
    )


def extract_design_tokens_from_string(
    content: str,
    *,
    mode: str = "auto",
    include_inline_styles: bool = True,
) -> dict[str, Any]:
    is_css_only = _detect_css_only(content, mode)
    if is_css_only:
        tokens = extract_design_tokens([content])
    else:
        parser = StaticUiParser()
        parser.feed(content)
        inline = parser.data.inline_styles if include_inline_styles else None
        tokens = extract_design_tokens(parser.data.style_blocks, inline)
    tokens["mode"] = "css_only" if is_css_only else "html_and_css"
    return tokens


def _grade(score: float) -> str:
    if score >= 90:
        return "A"
    if score >= 80:
        return "B"
    if score >= 70:
        return "C"
    if score >= 55:
        return "D"
    return "F"


def audit_ui_string(
    content: str,
    *,
    css: str = "",
    mode: str = "auto",
    label: str = "snippet",
) -> dict[str, Any]:
    """Audit raw HTML/CSS string offline for WCAG contrast, spacing, typography, semantics & CRO."""
    is_css_only = _detect_css_only(content, mode)
    css_blocks: list[str] = []
    if is_css_only:
        css_blocks.append(content)
        if css:
            css_blocks.append(css)
        hd = HtmlAuditData()
    else:
        parser = StaticUiParser()
        parser.feed(content)
        hd = parser.data
        css_blocks.extend(hd.style_blocks)
        if css:
            css_blocks.append(css)

    tokens = extract_design_tokens(css_blocks, hd.inline_styles)
    issues: list[dict[str, str]] = []

    def add_issue(sev: str, cat: str, title: str, fix: str) -> None:
        issues.append({"severity": sev, "category": cat, "title": title, "fix": fix})

    # 1. Accessibility & WCAG Contrast (30 pts)
    a11y_score = 30.0
    failing_aa = [p for p in tokens["contrast_pairs"] if not p["aa_normal_4_5"]]
    failing_large = [p for p in tokens["contrast_pairs"] if not p["aa_large_3_0"]]
    if failing_large:
        a11y_score -= min(16.0, len(failing_large) * 6.0)
        for p in failing_large[:4]:
            add_issue(
                "critical", "contrast",
                f"Fail WCAG AA Large ({p['ratio']}:1) on {p['selector']} ({p['foreground_hex']} on {p['background_hex']})",
                f"Update foreground to {p['suggested_aa_fg']} (>=4.5:1 AA normal).",
            )
    elif failing_aa:
        a11y_score -= min(10.0, len(failing_aa) * 4.0)
        for p in failing_aa[:4]:
            add_issue(
                "high", "contrast",
                f"Fail WCAG AA Normal ({p['ratio']}:1) on {p['selector']} ({p['foreground_hex']} on {p['background_hex']})",
                f"Update foreground to {p['suggested_aa_fg']} (>=4.5:1 AA normal).",
            )

    if not is_css_only:
        if not hd.html_lang:
            a11y_score -= 4.0
            add_issue("high", "a11y", "Missing lang attribute on <html>", 'Add lang="en" (or page locale) for screen readers.')
        unlabeled_inputs = [
            inp for inp in hd.inputs
            if not inp["has_aria"] and not inp["wrapped_in_label"] and (not inp["id"] or inp["id"] not in hd.labels_for)
        ]
        if unlabeled_inputs:
            a11y_score -= min(8.0, len(unlabeled_inputs) * 3.0)
            add_issue(
                "critical", "a11y",
                f"{len(unlabeled_inputs)} form field(s) missing accessible <label> or aria-label",
                'Associate every input with <label for="...">; do not rely on placeholder alone.',
            )
        missing_alt = [im for im in hd.images if not im["has_alt_attr"]]
        if missing_alt:
            a11y_score -= min(6.0, len(missing_alt) * 3.0)
            add_issue("high", "a11y", f"{len(missing_alt)} <img> element(s) missing alt attribute", 'Add descriptive alt text or alt="" for decorative images.')
        if hd.empty_interactive:
            a11y_score -= min(6.0, len(hd.empty_interactive) * 3.0)
            add_issue("critical", "a11y", f"{len(hd.empty_interactive)} empty button/link control(s)", "Provide visible text or aria-label on every button and link.")
        if hd.tabindex_positive:
            a11y_score -= 3.0
            add_issue("medium", "a11y", f"Positive tabindex found: {', '.join(hd.tabindex_positive[:3])}", 'Use natural DOM order and tabindex="0" or "-1".')

    if tokens["focus_none_selectors"]:
        a11y_score -= 5.0
        add_issue(
            "high", "a11y",
            f"Focus outline removed without replacement on: {', '.join(tokens['focus_none_selectors'][:4])}",
            "Use :focus-visible with a high-contrast outline or box-shadow ring.",
        )
    a11y_score = max(0.0, round(a11y_score, 1))

    # 2. Layout, Spacing Grid & Typography (25 pts)
    design_score = 25.0
    if tokens["spacing_total_declarations"] > 0 and tokens["spacing_4px_grid_pct"] < 85.0:
        design_score -= min(10.0, (100.0 - tokens["spacing_4px_grid_pct"]) * 0.22)
        add_issue(
            "medium", "spacing",
            f"Only {tokens['spacing_4px_grid_pct']}% of spacing declarations align to a 4px grid ({len(tokens['spacing_off_grid'])} off-grid values)",
            "Snap padding/margin/gap values to a 4px/8px scale (4, 8, 12, 16, 24, 32, 48, 64px).",
        )
    small_body = [s for s in tokens["body_font_sizes_px"] if s < 14.0]
    if small_body:
        design_score -= 5.0
        add_issue("high", "typography", f"Body font size below 14px detected: {small_body}", "Use >=16px body text (14px minimum for secondary UI).")
    tight_lh = [lh for lh in tokens["line_heights"] if 0 < lh < 1.35]
    if tight_lh and len(tokens["body_font_sizes_px"]) > 0:
        design_score -= 3.0
        add_issue("medium", "typography", f"Tight line-height detected: {tight_lh}", "Use 1.5-1.65 for body copy and 1.15-1.25 for large headings.")
    if len(tokens["font_families"]) > 3:
        design_score -= 3.0
        add_issue("low", "typography", f"{len(tokens['font_families'])} distinct font families detected", "Limit to 1-2 cohesive families (display + body/mono).")
    if tokens["token_adoption_pct"] < 35.0 and tokens["hardcoded_color_uses"] >= 6:
        design_score -= 4.0
        add_issue(
            "medium", "tokens",
            f"Low CSS token adoption ({tokens['token_adoption_pct']}%, {tokens['hardcoded_color_uses']} hardcoded colors)",
            "Consolidate colors into :root CSS variables or Tailwind theme tokens.",
        )
    if tokens["tap_height_warnings"]:
        design_score -= 3.0
        add_issue(
            "medium", "mobile",
            f"Small interactive target height (<44px): {tokens['tap_height_warnings'][0]['selector']} ({tokens['tap_height_warnings'][0]['px']}px)",
            "Increase primary tap targets to >=44px height for mobile ergonomics.",
        )
    design_score = max(0.0, round(design_score, 1))

    # 3. Semantic & UX Hygiene (20 pts)
    semantic_score = 20.0
    if not is_css_only:
        if not hd.has_doctype:
            semantic_score -= 3.0
            add_issue("medium", "semantic", "Missing <!DOCTYPE html>", "Add <!DOCTYPE html> to avoid quirks mode.")
        if not hd.has_viewport:
            semantic_score -= 5.0
            add_issue("critical", "mobile", "Missing viewport meta tag", 'Add <meta name="viewport" content="width=device-width, initial-scale=1">.')
        if not hd.title.strip():
            semantic_score -= 2.0
            add_issue("medium", "semantic", "Missing <title> tag", "Add a clear, value-oriented page title.")
        if hd.landmarks["main"] == 0:
            semantic_score -= 4.0
            add_issue("medium", "semantic", "Missing <main> landmark", "Wrap primary page content in <main>.")
        h1s = [txt for lvl, txt in hd.headings if lvl == 1]
        if len(h1s) == 0:
            semantic_score -= 5.0
            add_issue("high", "semantic", "Missing <h1> heading", "Add a single clear H1 headline describing the core value proposition.")
        elif len(h1s) > 1:
            semantic_score -= 3.0
            add_issue("medium", "semantic", f"Multiple <h1> headings ({len(h1s)})", "Keep one primary H1 per page and demote others to H2.")
        skips = []
        for (l1, _), (l2, _) in zip(hd.headings, hd.headings[1:]):
            if l2 > l1 + 1:
                skips.append(f"H{l1}->H{l2}")
        if skips:
            semantic_score -= min(4.0, len(skips) * 2.0)
            add_issue("medium", "semantic", f"Skipped heading levels: {', '.join(skips[:4])}", "Advance headings sequentially (H1 -> H2 -> H3).")
        no_dim_imgs = [im for im in hd.images if not im["has_dimensions"]]
        if no_dim_imgs:
            semantic_score -= 2.0
            add_issue("low", "cls", f"{len(no_dim_imgs)} image(s) missing width/height attributes", "Set explicit width/height or aspect-ratio to prevent CLS.")
    else:
        if tokens["max_z_index"] >= 9999:
            semantic_score -= 3.0
            add_issue("low", "tokens", f"Extreme z-index detected ({tokens['max_z_index']})", "Use a documented z-index scale (10/20/30/40/50).")
    semantic_score = max(0.0, round(semantic_score, 1))

    # 4. CRO & Above-the-Fold Checklist (25 pts)
    cro_checks: dict[str, bool] = {}
    cro_score = 25.0
    if not is_css_only:
        full_text = " ".join(hd.all_text_parts).lower()
        h1_texts = [t for lvl, t in hd.headings if lvl == 1]
        h1_words = len(h1_texts[0].split()) if h1_texts else 0
        cro_checks["clear_h1_4_to_14_words"] = 4 <= h1_words <= 14
        if not cro_checks["clear_h1_4_to_14_words"]:
            cro_score -= 4.0
            add_issue("medium", "cro", f"Hero H1 word count is {h1_words} (ideal 4-14 words)", "Write a punchy outcome-driven headline in 4-14 words.")

        has_early_cta = any(c["early"] for c in hd.ctas)
        cro_checks["above_the_fold_cta"] = has_early_cta or bool(hd.ctas)
        if not hd.ctas:
            cro_score -= 8.0
            add_issue("critical", "cro", "No primary CTA button/link detected", "Add one unmistakable primary action button above the fold.")
        elif not has_early_cta:
            cro_score -= 4.0
            add_issue("high", "cro", "No CTA detected near the top of the document", "Place a primary CTA directly beneath the hero subhead.")

        vague_ctas = [c["text"] for c in hd.ctas if c["text"].strip().lower() in VAGUE_CTA_TEXTS]
        cro_checks["specific_action_cta"] = len(vague_ctas) == 0 and any(
            any(w in c["text"].lower() for w in ACTION_CTA_WORDS) for c in hd.ctas
        )
        if vague_ctas:
            cro_score -= min(6.0, len(vague_ctas) * 3.0)
            add_issue("high", "cro", f"Vague CTA copy found: {', '.join(sorted(set(vague_ctas)))}", "Use verb + outcome copy (e.g., 'Start Free Audit', 'Generate Report').")
        elif hd.ctas and not cro_checks["specific_action_cta"]:
            cro_score -= 2.0
            add_issue("low", "cro", "CTA copy lacks strong action verb", "Lead CTA text with a clear verb (Start, Get, Try, Book, Build).")

        trust_hits = [kw for kw in TRUST_KEYWORDS if kw in full_text]
        cro_checks["social_proof_or_trust_signals"] = len(trust_hits) >= 2
        if len(trust_hits) < 2:
            cro_score -= 4.0
            add_issue("medium", "cro", "Weak trust / social-proof signals detected", "Add metrics, customer logos, testimonials, guarantee, or pricing/FAQ near the CTA.")

        max_form_fields = max(hd.form_field_counts, default=0)
        cro_checks["low_friction_forms"] = max_form_fields <= 5
        if max_form_fields > 5:
            cro_score -= 3.0
            add_issue("medium", "cro", f"High-friction form with {max_form_fields} fields", "Trim lead forms to 1-4 essential fields above the fold.")
        cro_checks["meta_description_present"] = hd.has_meta_desc
        if not hd.has_meta_desc:
            cro_score -= 2.0
            add_issue("low", "cro", "Missing meta description", "Add a concise benefit-driven meta description for search/social snippets.")
    else:
        cro_checks["css_only_mode"] = True
        cro_score = round(design_score, 1)

    cro_score = max(0.0, round(cro_score, 1))
    total = round(a11y_score + design_score + semantic_score + cro_score, 1)
    sev_order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    issues.sort(key=lambda x: sev_order.get(x["severity"], 9))

    return {
        "schema_version": "1.0",
        "label": label,
        "mode": "css_only" if is_css_only else "html_and_css",
        "overall_score": total,
        "grade": _grade(total),
        "scores": {
            "accessibility_contrast": {"score": a11y_score, "max": 30},
            "spacing_typography_tokens": {"score": design_score, "max": 25},
            "semantic_ux_hygiene": {"score": semantic_score, "max": 20},
            "cro_checklist": {"score": cro_score, "max": 25},
        },
        "cro_checks": cro_checks,
        "summary": {
            "headings_count": len(hd.headings),
            "h1": [t for lvl, t in hd.headings if lvl == 1][:2],
            "images_count": len(hd.images),
            "ctas_found": [c["text"] for c in hd.ctas[:8]],
            "contrast_pairs_checked": len(tokens["contrast_pairs"]),
            "contrast_aa_failures": len(failing_aa),
            "spacing_4px_grid_pct": tokens["spacing_4px_grid_pct"],
            "spacing_8px_grid_pct": tokens["spacing_8px_grid_pct"],
            "token_adoption_pct": tokens["token_adoption_pct"],
        },
        "issues": issues,
        "tokens": tokens,
    }


def render_audit_markdown(res: dict[str, Any]) -> str:
    s = res["scores"]
    sm = res["summary"]
    lines = [
        f"# UI/UX, WCAG Contrast & CRO Audit — `{res['label']}`",
        "",
        f"- **Overall Score:** **{res['overall_score']} / 100** (Grade **{res['grade']}**)",
        f"- **Mode:** `{res['mode']}` | **Issues:** `{len(res['issues'])}`",
        "",
        "## Score Breakdown",
        "| Category | Score | Max |",
        "| --- | ---: | ---: |",
        f"| Accessibility & WCAG Contrast | {s['accessibility_contrast']['score']} | {s['accessibility_contrast']['max']} |",
        f"| Spacing Grid, Typography & Tokens | {s['spacing_typography_tokens']['score']} | {s['spacing_typography_tokens']['max']} |",
        f"| Semantic & UX Hygiene | {s['semantic_ux_hygiene']['score']} | {s['semantic_ux_hygiene']['max']} |",
        f"| CRO & Above-the-Fold Checklist | {s['cro_checklist']['score']} | {s['cro_checklist']['max']} |",
        "",
        "## Key Metrics",
        f"- **Contrast pairs checked:** `{sm['contrast_pairs_checked']}` (`{sm['contrast_aa_failures']}` AA failures)",
        f"- **4px / 8px spacing-grid compliance:** `{sm['spacing_4px_grid_pct']}%` / `{sm['spacing_8px_grid_pct']}%`",
        f"- **CSS token adoption:** `{sm['token_adoption_pct']}%`",
        f"- **Typography scale (px):** `{res['tokens']['font_sizes_px']}` (median ratio `{res['tokens']['type_scale_median_ratio']}`)",
        f"- **CTAs detected:** `{', '.join(sm['ctas_found']) or 'none'}`",
        "",
    ]
    if res["cro_checks"]:
        lines.append("## CRO Checklist")
        for k, ok in res["cro_checks"].items():
            lines.append(f"- [{'x' if ok else ' '}] `{k}`")
        lines.append("")

    if res["issues"]:
        lines.append("## Prioritized Issues & Fixes")
        lines.append("| Severity | Category | Finding | Recommended Fix |")
        lines.append("| --- | --- | --- | --- |")
        for iss in res["issues"]:
            lines.append(f"| **{iss['severity'].upper()}** | `{iss['category']}` | {iss['title']} | {iss['fix']} |")
        lines.append("")

    pairs = res["tokens"]["contrast_pairs"]
    if pairs:
        lines.append("## WCAG 2.1 Contrast Audit")
        lines.append("| Selector | FG | BG | Ratio | AA (4.5:1) | AAA (7:1) | Suggested AA FG |")
        lines.append("| --- | --- | --- | ---: | --- | --- | --- |")
        for p in pairs[:20]:
            lines.append(
                f"| `{p['selector']}` | `{p['foreground_hex']}` | `{p['background_hex']}` | {p['ratio']}:1 | "
                f"{'PASS' if p['aa_normal_4_5'] else 'FAIL'} | {'PASS' if p['aaa_normal_7_0'] else 'FAIL'} | `{p['suggested_aa_fg']}` |"
            )
        lines.append("")

    lines.append("## Extracted `:root` CSS Tokens")
    lines.append("```css")
    lines.append(res["tokens"]["generated_css_root"])
    lines.append("```")
    return "\n".join(lines) + "\n"
