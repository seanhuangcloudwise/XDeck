"""Prompt templates for vision-based image analysis."""

from __future__ import annotations

# Standard 16:9 slide dimensions in EMU
SLIDE_WIDTH = 12192000
SLIDE_HEIGHT = 6858000

SYSTEM_CONTEXT = f"""You are an expert at analyzing diagram images and converting them into structured data for PowerPoint replication.
The target slide canvas is {SLIDE_WIDTH} x {SLIDE_HEIGHT} EMU (16:9 widescreen).
1 inch = 914400 EMU. 1 cm = 360000 EMU. 1 pt = 12700 EMU."""

ANALYSIS_PROMPT = f"""Analyze this diagram image and produce a JSON object describing every visual element.

**Output format** — return ONLY valid JSON, no extra text:
{{
  "slide_width": {SLIDE_WIDTH},
  "slide_height": {SLIDE_HEIGHT},
  "background_color": "FFFFFF",
  "pages": [
    {{
      "elements": [
        {{
          "kind": "shape | picture | text_box | connector",
          "name": "<unique_snake_case_id>",
          "preset": "<shape preset if kind=shape: rect, roundRect, ellipse, diamond, etc.>",
          "x": <left edge in EMU>,
          "y": <top edge in EMU>,
          "cx": <width in EMU>,
          "cy": <height in EMU>,
          "fill": "<hex color RRGGBB or null>",
          "line_color": "<hex RRGGBB or null>",
          "line_width": <EMU, default 12700>,
          "text": "<visible text or null>",
          "font_size": <pt number>,
          "text_color": "<hex RRGGBB>",
          "icon": {{"type": "circle|gear|square|diamond|star|hexagon|triangle|document", "size": 100000, "fill": "FFFFFF", "line_color": "<hex>"}},
          "source_name": "<for connectors: source element name>",
          "target_name": "<for connectors: target element name>",
          "connector_preset": "straightConnector1 | curvedConnector3 | bentConnector3",
          "source_anchor_idx": <0=top 1=left 2=bottom 3=right>,
          "target_anchor_idx": <0=top 1=left 2=bottom 3=right>,
          "extra": {{"no_fill": true, "dash_style": "dash|dot|lgDash"}}
        }}
      ]
    }}
  ]
}}

**Classification rules:**
- Rectangles, rounded rectangles, ovals, diamonds, etc. with text → kind: "shape"
- Dashed/dotted border regions (zones, swimlanes) → kind: "shape" with extra.no_fill=true and extra.dash_style
- Floating text labels (no visible border or fill) → kind: "text_box"
- Lines/arrows connecting shapes → kind: "connector"
- Photos, logos, or complex graphics that cannot be a builtin shape → kind: "picture"

**Icon detection:**
- Small circle/oval marker on a node corner → icon.type: "circle" (actor/team)
- Small gear/cog marker → icon.type: "gear" (process/service)
- Small square marker → icon.type: "square" (data object/artifact)

**Coordinate rules:**
- All coordinates must be in EMU (English Metric Units)
- Full slide width = {SLIDE_WIDTH}, height = {SLIDE_HEIGHT}
- Preserve source aspect ratio when mapping image -> slide: use ONE uniform scale factor for both axes.
- If aspect ratios differ, center the content and keep letterbox/pillarbox padding; do NOT stretch vertically or horizontally.
- Estimate positions by visual proportion inside the fitted content area (not by independent x/y full-canvas scaling).
- Ensure elements don't overflow slide boundaries
- Use consistent sizing for similar element types

**Connector rules:**
- source_name and target_name must reference existing element names
- anchor_idx: 0=top, 1=left, 2=bottom, 3=right
- Prefer straightConnector1 for horizontal/vertical lines
- Use curvedConnector3 for lines that curve around other elements
- For complex routing, add "waypoints": [[x1,y1],[x2,y2],...] as an ordered list of EMU coordinates along the path (start to end). When waypoints are present, the connector is drawn as a polyline through those exact points.

**Color rules:**
- Extract actual colors from the image as closely as possible
- Use 6-digit hex without # prefix (e.g. "00BCD4" not "#00BCD4")

Be thorough — include ALL visible elements including zone borders, labels, and all connectors."""
