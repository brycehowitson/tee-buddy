"""Pre-built t-shirt design style templates."""

from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class DesignTemplate:
    id: str
    name: str
    tagline: str
    badge_colors: tuple[str, str]
    style_prompt: str
    typography_style: str
    recommended_shirts: tuple[str, ...]
    example_topic: str
    example_text: str


TEMPLATES: dict[str, DesignTemplate] = {
    "retro-80s": DesignTemplate(
        id="retro-80s",
        name="Retro 80s Sunset",
        tagline="Synthwave stripes, bold chrome vibes, and nostalgic vector glow",
        badge_colors=("#ff5e62", "#ff9966"),
        style_prompt=(
            "1980s retro synthwave t-shirt graphic, vibrant sunset horizontal stripes in "
            "magenta, tangerine, and electric cyan, clean vector silhouettes, subtle vintage "
            "screen-print halftone shading, crisp self-contained badge composition"
        ),
        typography_style="bold italicized 80s chrome or neon brush lettering integrated cleanly below or across the graphic",
        recommended_shirts=("black", "navy", "heather-grey"),
        example_topic="a cruising cassette tape with palm tree silhouettes",
        example_text="ANALOG DREAMS",
    ),
    "minimalist-line": DesignTemplate(
        id="minimalist-line",
        name="Minimalist Line Art",
        tagline="Clean monoline ink illustration with refined negative space",
        badge_colors=("#1e293b", "#64748b"),
        style_prompt=(
            "minimalist editorial t-shirt illustration, clean consistent monoline ink linework, "
            "balanced negative space, high contrast, modern geometric framing, crisp vector edges "
            "suitable for single- or two-color screen printing"
        ),
        typography_style="clean wide-tracked modern geometric sans-serif typography",
        recommended_shirts=("cream", "white", "forest-green"),
        example_topic="a pour-over coffee carafe surrounded by mountain peaks",
        example_text="SLOW MORNINGS",
    ),
    "vintage-varsity": DesignTemplate(
        id="vintage-varsity",
        name="Vintage Varsity",
        tagline="Distressed collegiate crest with athletic block lettering",
        badge_colors=("#991b1b", "#d97706"),
        style_prompt=(
            "vintage 1970s collegiate athletic t-shirt graphic, classic mascot emblem or crest, "
            "authentic worn-in plastisol screen-print distress texture, bold two-tone athletic "
            "color palette, strong symmetrical emblem silhouette"
        ),
        typography_style="arched collegiate slab-serif block letters with subtle outline",
        recommended_shirts=("heather-grey", "navy", "cream"),
        example_topic="a determined raccoon holding a wrench",
        example_text="MIDNIGHT GARAGE",
    ),
    "cyberpunk-neon": DesignTemplate(
        id="cyberpunk-neon",
        name="Cyberpunk Neon",
        tagline="High-contrast futuristic street graphic with electric accents",
        badge_colors=("#06b6d4", "#d946ef"),
        style_prompt=(
            "futuristic cyberpunk streetwear t-shirt graphic, razor-sharp cel-shaded vector art, "
            "electric cyan, acid lime, and hot magenta highlights, technical UI decals and circuit "
            "accents, compact high-impact silhouette"
        ),
        typography_style="angular cybernetic stencil or futuristic display typography",
        recommended_shirts=("black", "navy"),
        example_topic="a robotic koi fish swimming through holographic glitch rings",
        example_text="NEON DRIFT",
    ),
    "woodblock-print": DesignTemplate(
        id="woodblock-print",
        name="Japanese Woodblock",
        tagline="Ukiyo-e inspired ink outlines and rich earthy print textures",
        badge_colors=("#1d4ed8", "#b45309"),
        style_prompt=(
            "Japanese ukiyo-e woodblock print inspired t-shirt illustration, bold hand-carved "
            "sumi ink outlines, limited indigo, vermilion, and ochre palette, stylized waves or "
            "botanical motifs, framed organic composition"
        ),
        typography_style="refined woodcut-style serif lettering integrated neatly into a stamp or banner",
        recommended_shirts=("cream", "white", "black"),
        example_topic="a ramen bowl with a giant ocean wave cresting behind it",
        example_text="MIDNIGHT RAMEN",
    ),
    "skate-zine": DesignTemplate(
        id="skate-zine",
        name="Distressed Skate Zine",
        tagline="Gritty punk halftone and hand-drawn street energy",
        badge_colors=("#16a34a", "#facc15"),
        style_prompt=(
            "90s underground skate zine t-shirt graphic, bold hand-inked cartoon illustration, "
            "risograph halftone dots, punchy 3-color screenprint ink palette, dynamic off-kilter "
            "energy with crisp outer contour"
        ),
        typography_style="bold hand-drawn marker or chunky distressed street lettering",
        recommended_shirts=("white", "black", "forest-green"),
        example_topic="a skeleton doing a kickflip over a slice of pizza",
        example_text="SHRED FOREVER",
    ),
}


SHIRT_COLORS: list[dict[str, str]] = [
    {"id": "white", "name": "White", "hex": "#f7f7f5", "shadow": "#d4d4d0", "highlight": "#ffffff"},
    {"id": "cream", "name": "Natural", "hex": "#eee6d3", "shadow": "#cfc4ab", "highlight": "#faf5ea"},
    {"id": "heather-grey", "name": "Heather Grey", "hex": "#b4b6b9", "shadow": "#878a8f", "highlight": "#d5d7da"},
    {"id": "asphalt", "name": "Asphalt", "hex": "#3f4145", "shadow": "#242629", "highlight": "#575a60"},
    {"id": "black", "name": "Black", "hex": "#161616", "shadow": "#070707", "highlight": "#2d2d2d"},
    {"id": "navy", "name": "Navy", "hex": "#1c2841", "shadow": "#0f172a", "highlight": "#2f4062"},
    {"id": "lapis", "name": "Lapis", "hex": "#1e4db7", "shadow": "#12327a", "highlight": "#3467d6"},
    {"id": "forest-green", "name": "Forest", "hex": "#1c4430", "shadow": "#0f291c", "highlight": "#2c6348"},
    {"id": "kelly-green", "name": "Kelly Green", "hex": "#177e43", "shadow": "#0d522a", "highlight": "#249c57"},
    {"id": "cranberry", "name": "Cranberry", "hex": "#9b1c2c", "shadow": "#68101c", "highlight": "#ba2c3e"},
    {"id": "sunshine", "name": "Sunshine", "hex": "#e8b923", "shadow": "#b88d0e", "highlight": "#f5cf52"},
    {"id": "truffle", "name": "Truffle", "hex": "#5c4338", "shadow": "#3c2a22", "highlight": "#78594b"},
]


def list_templates() -> list[dict]:
    return [asdict(t) for t in TEMPLATES.values()]


def get_template(template_id: str) -> DesignTemplate | None:
    return TEMPLATES.get(template_id)
