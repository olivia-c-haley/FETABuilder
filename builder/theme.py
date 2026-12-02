"""Look & Feel support: the font catalog, ready-made palettes, and the
colour maths that turns a handful of user-picked colours into the full
set of CSS custom properties the generated app's stylesheet expects.

The generated stylesheet (`static/css/feta_style.css`) never names a
colour or a font family directly — every rule reads a `var(--…)`. This
module decides what those variables are set to, and codegen writes them
into a small `static/css/feta_theme.css` that loads after the stylesheet.
Nothing here touches layout: the Look & Feel step is deliberately limited
to the things that repeat on every page (palette, typography, hero
backdrop), which are also the things that are safe to change without
knowing any CSS.
"""
from __future__ import annotations

import colorsys
import re

# ─────────────────────────────────────────────────────────────────────────
# Fonts
# ─────────────────────────────────────────────────────────────────────────
# Each entry carries the exact Google Fonts css2 query fragment for that
# family, rather than one built from the name: the axes a family supports
# differ (DM Serif Display has no weight axis, most sans families do), and
# asking for an axis a family lacks makes Google return an error instead of
# a stylesheet. `query = None` means a system stack — nothing to download.

SANS_FONTS = [
    {"label": "Instrument Sans (FETA default)", "stack": "'Instrument Sans', sans-serif",
     "query": "Instrument+Sans:wght@400;500;600;700"},
    {"label": "Inter", "stack": "'Inter', sans-serif", "query": "Inter:wght@400;500;600;700"},
    {"label": "Source Sans 3", "stack": "'Source Sans 3', sans-serif", "query": "Source+Sans+3:wght@400;600;700"},
    {"label": "Work Sans", "stack": "'Work Sans', sans-serif", "query": "Work+Sans:wght@400;500;600;700"},
    {"label": "Nunito Sans", "stack": "'Nunito Sans', sans-serif", "query": "Nunito+Sans:wght@400;600;700"},
    {"label": "Lato", "stack": "'Lato', sans-serif", "query": "Lato:wght@400;700"},
    {"label": "Open Sans", "stack": "'Open Sans', sans-serif", "query": "Open+Sans:wght@400;600;700"},
    {"label": "IBM Plex Sans", "stack": "'IBM Plex Sans', sans-serif", "query": "IBM+Plex+Sans:wght@400;500;600;700"},
    {"label": "Public Sans", "stack": "'Public Sans', sans-serif", "query": "Public+Sans:wght@400;500;600;700"},
    {"label": "System sans-serif (no download)",
     "stack": "-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif", "query": None},
]

DISPLAY_FONTS = [
    {"label": "DM Serif Display (FETA default)", "stack": "'DM Serif Display', serif",
     "query": "DM+Serif+Display:ital@0;1"},
    {"label": "Playfair Display", "stack": "'Playfair Display', serif",
     "query": "Playfair+Display:ital,wght@0,500;0,700;1,500"},
    {"label": "Lora", "stack": "'Lora', serif", "query": "Lora:ital,wght@0,400;0,600;1,400"},
    {"label": "Merriweather", "stack": "'Merriweather', serif", "query": "Merriweather:ital,wght@0,400;0,700;1,400"},
    {"label": "Libre Baskerville", "stack": "'Libre Baskerville', serif",
     "query": "Libre+Baskerville:ital,wght@0,400;0,700;1,400"},
    {"label": "Source Serif 4", "stack": "'Source Serif 4', serif",
     "query": "Source+Serif+4:ital,wght@0,400;0,600;1,400"},
    {"label": "Instrument Serif", "stack": "'Instrument Serif', serif", "query": "Instrument+Serif:ital@0;1"},
    {"label": "Bitter", "stack": "'Bitter', serif", "query": "Bitter:ital,wght@0,400;0,600;1,400"},
    {"label": "Same as body font", "stack": "var(--font-body)", "query": None},
    {"label": "System serif (no download)", "stack": "Georgia, 'Times New Roman', serif", "query": None},
]

MONO_FONTS = [
    {"label": "DM Mono (FETA default)", "stack": "'DM Mono', monospace", "query": "DM+Mono:wght@400;500"},
    {"label": "IBM Plex Mono", "stack": "'IBM Plex Mono', monospace", "query": "IBM+Plex+Mono:wght@400;500;600"},
    {"label": "JetBrains Mono", "stack": "'JetBrains Mono', monospace", "query": "JetBrains+Mono:wght@400;500;600"},
    {"label": "Space Mono", "stack": "'Space Mono', monospace", "query": "Space+Mono:wght@400;700"},
    {"label": "Roboto Mono", "stack": "'Roboto Mono', monospace", "query": "Roboto+Mono:wght@400;500;600"},
    {"label": "Source Code Pro", "stack": "'Source Code Pro', monospace", "query": "Source+Code+Pro:wght@400;500;600"},
    {"label": "System monospace (no download)",
     "stack": "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace", "query": None},
]

_ALL_FONTS = SANS_FONTS + DISPLAY_FONTS + MONO_FONTS


def google_fonts_href(stacks: list[str]) -> str:
    """Build one Google Fonts css2 URL covering every catalog family used.
    Custom stacks and system stacks contribute nothing; if that's all the
    user picked, the generated app loads no webfont at all."""
    queries: list[str] = []
    for stack in stacks:
        for font in _ALL_FONTS:
            if font["stack"] == stack and font["query"] and font["query"] not in queries:
                queries.append(font["query"])
    if not queries:
        return ""
    return "https://fonts.googleapis.com/css2?" + "&".join(f"family={q}" for q in queries) + "&display=swap"


# ─────────────────────────────────────────────────────────────────────────
# Colour maths
# ─────────────────────────────────────────────────────────────────────────

_HEX_RE = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")


def is_hex_color(value: str) -> bool:
    return bool(_HEX_RE.match((value or "").strip()))


def _to_rgb(hex_color: str) -> tuple[float, float, float]:
    h = hex_color.strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))  # type: ignore[return-value]


def _to_hex(rgb: tuple[float, float, float]) -> str:
    return "#" + "".join(f"{max(0, min(255, round(c * 255))):02x}" for c in rgb)


def shift(hex_color: str, lightness: float = 0.0, saturation: float = 0.0) -> str:
    """Return `hex_color` with its HLS lightness/saturation nudged.
    `lightness=+0.2` moves 20% of the way toward white, `-0.2` toward
    black, so a derived shade keeps the hue the user picked."""
    if not is_hex_color(hex_color):
        return hex_color
    r, g, b = _to_rgb(hex_color)
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    l = min(1.0, max(0.0, l + lightness * (1 - l) if lightness > 0 else l * (1 + lightness)))
    s = min(1.0, max(0.0, s + saturation))
    return _to_hex(colorsys.hls_to_rgb(h, l, s))


def relative_luminance(hex_color: str) -> float:
    """WCAG relative luminance — used to decide whether text on a filled
    surface should be light or dark."""
    def chan(c: float) -> float:
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (chan(c) for c in _to_rgb(hex_color))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_ratio(fg: str, bg: str) -> float:
    a, b = relative_luminance(fg), relative_luminance(bg)
    hi, lo = max(a, b), min(a, b)
    return (hi + 0.05) / (lo + 0.05)


def rgba(hex_color: str, alpha: float) -> str:
    r, g, b = (round(c * 255) for c in _to_rgb(hex_color))
    return f"rgba({r}, {g}, {b}, {alpha})"


# ─────────────────────────────────────────────────────────────────────────
# Ready-made palettes
# ─────────────────────────────────────────────────────────────────────────
# Each preset sets only the handful of colours the user picks by hand; the
# rest are derived. "feta" reproduces the reference instance exactly, so
# the default look is unchanged for anyone who never opens this step.

PRESETS = {
    "feta": {
        "label": "FETA (default)",
        "colors": {
            "primary": "#407F3D", "accent": "#e8b84b", "secondary": "#4a9ab0",
            "background": "#f4f2eb", "surface": "#f0ead8", "text": "#1c1c14",
            "border": "#d4cebc", "highlight": "#c9784a", "warning": "#d47800",
        },
    },
    "indigo": {
        "label": "Indigo & Sand",
        "colors": {
            "primary": "#3f4b8f", "accent": "#e0a458", "secondary": "#4f8fa8",
            "background": "#f5f3ef", "surface": "#eae6dd", "text": "#1b1b22",
            "border": "#d3cec4", "highlight": "#a8577a", "warning": "#c2571a",
        },
    },
    "ocean": {
        "label": "Ocean",
        "colors": {
            "primary": "#1f6f7a", "accent": "#f2b134", "secondary": "#3d7ea6",
            "background": "#f2f7f8", "surface": "#e2eff1", "text": "#12242a",
            "border": "#c6dade", "highlight": "#d16a55", "warning": "#c8641a",
        },
    },
    "terracotta": {
        "label": "Terracotta",
        "colors": {
            "primary": "#9c4a2f", "accent": "#dfa03a", "secondary": "#6b8f71",
            "background": "#faf5ef", "surface": "#f2e6d8", "text": "#241a14",
            "border": "#ddcab4", "highlight": "#7d5ba6", "warning": "#b3541e",
        },
    },
    "slate": {
        "label": "Slate (high contrast)",
        "colors": {
            "primary": "#2f3e46", "accent": "#e9c46a", "secondary": "#527d8f",
            "background": "#ffffff", "surface": "#f1f3f4", "text": "#111418",
            "border": "#c9cfd4", "highlight": "#9b4d68", "warning": "#b3541e",
        },
    },
}


def resolve_variables(theme) -> dict[str, str]:
    """Expand a ThemeConfig into the full `--name: value` map the generated
    stylesheet reads. Shades (dark/light/pale variants, the shadow tint and
    the hero backdrop) are derived from the picked colours unless the user
    supplied explicit overrides."""
    c = theme.colors
    primary = c.get("primary", "#407F3D")
    accent = c.get("accent", "#e8b84b")
    secondary = c.get("secondary", "#4a9ab0")
    highlight = c.get("highlight", "#c9784a")

    v = {
        "--ink": c.get("text", "#1c1c14"),
        "--paper": c.get("background", "#f4f2eb"),
        "--cream": c.get("surface", "#f0ead8"),
        "--border": c.get("border", "#d4cebc"),
        "--green": primary,
        # Offsets chosen so the default FETA green/gold/sky/peach reproduce
        # the reference instance's own shades to within a hair.
        "--green-dark": shift(primary, -0.28),
        "--green-light": shift(primary, 0.20, -0.05),
        "--green-pale": shift(primary, 0.80),
        "--gold": accent,
        "--gold-dark": shift(accent, -0.34, 0.10),
        "--sky-dark": secondary,
        "--sky-pale": shift(secondary, 0.80),
        "--peach": highlight,
        "--peach-pale": shift(highlight, 0.78, 0.02),
        "--red-soft": c.get("warning", "#d47800"),
        "--shadow": rgba(shift(primary, -0.28), 0.14),
        "--font-body": theme.font_body,
        "--font-display": theme.font_display,
        "--font-mono": theme.font_mono,
    }

    if theme.hero_style == "flat":
        v["--hero-bg"] = v["--green-dark"]
    elif theme.hero_style == "solid_primary":
        v["--hero-bg"] = primary
    else:
        v["--hero-bg"] = (
            f"linear-gradient(135deg, {v['--green-dark']} 0%, {primary} 70%, {v['--green-light']} 100%)"
        )

    # Explicit overrides win over everything derived above.
    for name, value in (theme.advanced_overrides or {}).items():
        key = name if name.startswith("--") else f"--{name}"
        if str(value).strip():
            v[key] = str(value).strip()
    return v


def contrast_warnings(variables: dict[str, str]) -> list[str]:
    """Flag combinations that would be hard to read. Advisory only — the
    user can ignore them and still generate."""
    warnings: list[str] = []
    checks = [
        ("body text on the page background", variables["--ink"], variables["--paper"], 4.5),
        ("body text on panels", variables["--ink"], variables["--cream"], 4.5),
        ("hero heading on the hero backdrop", variables["--cream"], variables["--green-dark"], 3.0),
        ("nav links on the nav bar", "#ffffff", variables["--green"], 3.0),
        ("accent text on the hero backdrop", variables["--gold"], variables["--green-dark"], 3.0),
    ]
    for what, fg, bg, floor in checks:
        if is_hex_color(fg) and is_hex_color(bg):
            ratio = contrast_ratio(fg, bg)
            if ratio < floor:
                warnings.append(f"Low contrast for {what} ({ratio:.1f}:1, aim for {floor:g}:1 or more).")
    return warnings

def theme_css(variables: dict[str, str]) -> str:
    """Render the resolved variables as the generated app's
    `static/css/feta_theme.css`."""
    lines = [
        "/* ════════════════════════════════════════════",
        "   FETA — Look & Feel",
        "   Written by FETABuilder from the Look & Feel step.",
        "   Loads after feta_style.css and overrides its :root defaults,",
        "   so every page picks these up at once. Safe to hand-edit; the",
        "   next generation overwrites this file only.",
        "   ════════════════════════════════════════════ */",
        "",
        ":root {",
    ]
    for name, value in variables.items():
        lines.append(f"  {name}: {value};")
    lines.append("}")
    lines.append("")
    return "\n".join(lines)
