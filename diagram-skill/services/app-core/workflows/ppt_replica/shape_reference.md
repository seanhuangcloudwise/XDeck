# PPT Shape Reference — for Agent Analysis Stage

> This document is loaded by the `@ppt-replicator` agent before analyzing images.
> It lists ALL supported PowerPoint shape presets, connector types, and the slide_specs JSON format.

## Coordinate System

- **Unit**: EMU (English Metric Units). 1 inch = 914,400 EMU. 1 cm = 360,000 EMU. 1 pt = 12,700 EMU.
- **16:9 Slide**: width = 12,192,000 EMU, height = 6,858,000 EMU
- **Origin**: top-left corner (0, 0)
- `x`: left edge, `y`: top edge, `cx`: width, `cy`: height
- All values must be **integers** (no floats).

## Shape Presets

Use the `preset` field in the spec. Names are UPPERCASE MSO_AUTO_SHAPE_TYPE enum values.

### Basic Shapes
| Preset | Visual |
|--------|--------|
| `RECTANGLE` | Standard rectangle |
| `ROUNDED_RECTANGLE` | Rectangle with rounded corners |
| `OVAL` | Circle or ellipse |
| `DIAMOND` | Rotated square / rhombus |
| `ISOSCELES_TRIANGLE` | Equilateral-ish triangle |
| `RIGHT_TRIANGLE` | Right-angle triangle |
| `PARALLELOGRAM` | Slanted rectangle |
| `TRAPEZOID` | Four-sided, two parallel edges |
| `HEXAGON` | 6-sided polygon |
| `OCTAGON` | 8-sided polygon / stop sign |
| `PENTAGON` | 5-sided polygon |
| `CROSS` | Plus sign shape |
| `CUBE` | 3D cube |
| `CAN` | Cylinder / database |
| `DONUT` | Ring shape |
| `NO_SYMBOL` | Circle with diagonal line |
| `PLAQUE` | Decorative frame |
| `FOLDED_CORNER` | Memo / sticky note |
| `FRAME` | Picture frame border |
| `BEVEL` | Beveled rectangle |

### Flowchart Shapes
| Preset | Visual |
|--------|--------|
| `FLOWCHART_PROCESS` | Rectangle (same as RECTANGLE) |
| `FLOWCHART_DECISION` | Diamond for yes/no branching |
| `FLOWCHART_DATA` | Parallelogram for input/output |
| `FLOWCHART_PREDEFINED_PROCESS` | Rectangle with side bars |
| `FLOWCHART_INTERNAL_STORAGE` | Rectangle with inner corner lines |
| `FLOWCHART_DOCUMENT` | Wavy bottom edge |
| `FLOWCHART_MULTIDOCUMENT` | Stacked documents |
| `FLOWCHART_TERMINATOR` | Rounded ends (start/end) |
| `FLOWCHART_PREPARATION` | Hexagon for prep steps |
| `FLOWCHART_MANUAL_INPUT` | Sloped top edge |
| `FLOWCHART_MANUAL_OPERATION` | Inverted trapezoid |
| `FLOWCHART_CONNECTOR` | Small circle for flow junction |
| `FLOWCHART_OFFPAGE_CONNECTOR` | Pentagon arrow for page links |
| `FLOWCHART_CARD` | Cut corner rectangle |
| `FLOWCHART_PUNCHED_TAPE` | Wavy top and bottom |
| `FLOWCHART_SUMMING_JUNCTION` | Circle with X |
| `FLOWCHART_OR` | Circle with cross |
| `FLOWCHART_COLLATE` | Hourglass / bowtie |
| `FLOWCHART_SORT` | Diamond with center line |
| `FLOWCHART_EXTRACT` | Upward triangle |
| `FLOWCHART_MERGE` | Downward triangle |
| `FLOWCHART_STORED_DATA` | Cylindrical side |
| `FLOWCHART_DELAY` | Half-circle right edge |
| `FLOWCHART_ALTERNATE_PROCESS` | Rounded rectangle |
| `FLOWCHART_SEQUENTIAL_ACCESS_STORAGE` | Tape reel |
| `FLOWCHART_MAGNETIC_DISK` | Cylinder |
| `FLOWCHART_DIRECT_ACCESS_STORAGE` | Horizontal cylinder |
| `FLOWCHART_DISPLAY` | CRT monitor shape |

### Block Arrows
| Preset | Visual |
|--------|--------|
| `RIGHT_ARROW` | → arrow |
| `LEFT_ARROW` | ← arrow |
| `UP_ARROW` | ↑ arrow |
| `DOWN_ARROW` | ↓ arrow |
| `LEFT_RIGHT_ARROW` | ↔ bidirectional |
| `UP_DOWN_ARROW` | ↕ bidirectional |
| `BENT_ARROW` | L-shaped arrow |
| `U_TURN_ARROW` | U-shaped arrow |
| `CURVED_RIGHT_ARROW` | Curved → |
| `CURVED_LEFT_ARROW` | Curved ← |
| `CURVED_UP_ARROW` | Curved ↑ |
| `CURVED_DOWN_ARROW` | Curved ↓ |
| `STRIPED_RIGHT_ARROW` | Barred → |
| `NOTCHED_RIGHT_ARROW` | Notched → |
| `CHEVRON` | > shaped block |
| `RIGHT_ARROW_CALLOUT` | Arrow with callout box |
| `CIRCULAR_ARROW` | Rotating arrow |

### Stars & Banners
| Preset | Visual |
|--------|--------|
| `STAR_4_POINT` | 4-pointed star |
| `STAR_5_POINT` | Classic 5-pointed star |
| `STAR_6_POINT` | Star of David |
| `STAR_7_POINT` | 7-pointed star |
| `STAR_8_POINT` | 8-pointed star |
| `STAR_10_POINT` | 10-pointed star |
| `STAR_12_POINT` | 12-pointed star |
| `STAR_16_POINT` | Gear-like star |
| `STAR_24_POINT` | Dense star |
| `STAR_32_POINT` | Very dense star |
| `EXPLOSION_1` | Burst / bang 1 |
| `EXPLOSION_2` | Burst / bang 2 |
| `HORIZONTAL_SCROLL` | Horizontal scroll banner |
| `VERTICAL_SCROLL` | Vertical scroll banner |
| `WAVE` | Single wave |
| `DOUBLE_WAVE` | Double wave |
| `RIBBON` | Down-curved ribbon |
| `RIBBON_2` | Up-curved ribbon |

### Callouts
| Preset | Visual |
|--------|--------|
| `LINE_CALLOUT_1` | Line callout (1 segment) |
| `LINE_CALLOUT_2` | Line callout (2 segments) |
| `LINE_CALLOUT_3` | Line callout (3 segments) |
| `LINE_CALLOUT_4` | Line callout (4 segments) |
| `WEDGE_RECTANGLE_CALLOUT` | Speech bubble (rectangle) |
| `WEDGE_ROUND_RECTANGLE_CALLOUT` | Speech bubble (rounded) |
| `WEDGE_ELLIPSE_CALLOUT` | Speech bubble (oval) |
| `CLOUD_CALLOUT` | Thought bubble |

### Other
| Preset | Visual |
|--------|--------|
| `HEART` | Heart shape |
| `LIGHTNING_BOLT` | Lightning bolt |
| `SUN` | Sun with rays |
| `MOON` | Crescent moon |
| `CLOUD` | Cloud shape |
| `ARC` | Arc segment |
| `BLOCK_ARC` | Thick arc |
| `PIE` | Pie slice |
| `CHORD` | Circle chord segment |
| `SMILEY_FACE` | Smiley face |

## Connector Presets

Use `shape_type: "connector"` and `connector_preset`:

| Preset | Engine Alias | Visual |
|--------|-------------|--------|
| `STRAIGHT` | `straightConnector1` | Direct straight line |
| `ELBOW` | `bentConnector3` | Right-angle routed line |
| `CURVE` | `curvedConnector3` | S-curve line |

Both UPPERCASE names and engine aliases are accepted.

### Connector Anchors

`source_anchor_idx` and `target_anchor_idx` (0–3):
| Index | Position |
|-------|----------|
| 0 | Top center |
| 1 | Left center |
| 2 | Bottom center |
| 3 | Right center |

### Arrowheads

- `"arrow": true` — adds a standard triangle arrowhead at the target end
- `"head_type"` / `"tail_type"` — for custom arrowheads: `"triangle"`, `"stealth"`, `"oval"`, `"diamond"`, `"open"`, `"none"`

## Line Styles

### Line Width
`line_width` in EMU. Common values:
- Thin (0.5pt): `6350`
- Normal (1pt): `12700`
- Medium (1.5pt): `19050`
- Thick (2pt): `25400`
- Heavy (3pt): `38100`

### Dash Styles
`dash_style` values:
| Value | Visual |
|-------|--------|
| `dot` | Round dots ····· |
| `dash` | Short dashes - - - |
| `lgDash` | Long dashes — — — |
| `sysDash` | System dashes |
| *(omit)* | Solid line ───── |

## Color Format

All colors are **6-digit hex RGB without `#` prefix**: `"00BCD4"`, `"FFFFFF"`, `"333333"`

## Text Properties

| Field | Type | Description |
|-------|------|-------------|
| `text` | string | Text content. Use `\n` for line breaks. |
| `font_size` | number | Font size in points (e.g., `14`) |
| `font_name` | string | Font family (e.g., `"Calibri"`, `"Arial"`) |
| `font_bold` | bool | Bold text |
| `text_align` | string | `"left"`, `"center"`, `"right"`, `"justify"` |
| `text_color` | string | 6-digit hex RGB |

## slide_specs JSON Format

This is the **exact format** that the rendering engine consumes. Output this structure directly.

```json
{
  "slide_width": 12192000,
  "slide_height": 6858000,
  "background_color": "FFFFFF",
  "slides": [
    {
      "shapes": [
        {
          "shape_type": "node",
          "preset": "ROUNDED_RECTANGLE",
          "x": 1000000,
          "y": 500000,
          "cx": 2000000,
          "cy": 800000,
          "name": "process_a",
          "fill": "00BCD4",
          "line_color": "008B8B",
          "line_width": 12700,
          "text": "Process A",
          "font_size": 14,
          "font_name": "Calibri",
          "font_bold": true,
          "text_align": "center",
          "text_color": "FFFFFF"
        },
        {
          "shape_type": "node",
          "preset": "DIAMOND",
          "x": 5000000,
          "y": 400000,
          "cx": 1600000,
          "cy": 1000000,
          "name": "decision_1",
          "fill": "FF9800",
          "line_color": "E65100",
          "text": "Approved?",
          "font_size": 12,
          "text_color": "FFFFFF"
        },
        {
          "shape_type": "node",
          "preset": "RECTANGLE",
          "x": 8000000,
          "y": 500000,
          "cx": 2000000,
          "cy": 800000,
          "name": "process_b",
          "fill": "4CAF50",
          "text": "Process B",
          "font_size": 14,
          "text_color": "FFFFFF"
        },
        {
          "shape_type": "node",
          "preset": "RECTANGLE",
          "x": 500000,
          "y": 2500000,
          "cx": 3000000,
          "cy": 400000,
          "name": "label_zone",
          "text": "Zone: Production",
          "font_size": 10,
          "no_fill": true,
          "no_line": true,
          "text_color": "888888"
        },
        {
          "shape_type": "connector",
          "connector_preset": "straightConnector1",
          "source_name": "process_a",
          "target_name": "decision_1",
          "source_anchor_idx": 3,
          "target_anchor_idx": 1,
          "line_color": "666666",
          "line_width": 12700,
          "arrow": true,
          "name": "conn_a_to_d"
        },
        {
          "shape_type": "connector",
          "connector_preset": "straightConnector1",
          "source_name": "decision_1",
          "target_name": "process_b",
          "source_anchor_idx": 3,
          "target_anchor_idx": 1,
          "line_color": "666666",
          "arrow": true,
          "name": "conn_d_to_b"
        }
      ]
    }
  ]
}
```

### Node Shape Fields

| Field | Required | Default | Description |
|-------|----------|---------|-------------|
| `shape_type` | yes | — | Must be `"node"` |
| `preset` | no | `"RECTANGLE"` | Shape preset name (see tables above) |
| `x` | yes | — | Left edge in EMU |
| `y` | yes | — | Top edge in EMU |
| `cx` | yes | — | Width in EMU |
| `cy` | yes | — | Height in EMU |
| `name` | yes | — | Unique ID (snake_case recommended) |
| `fill` | no | theme | Fill color (6-digit hex) |
| `no_fill` | no | false | Transparent fill |
| `line_color` | no | theme | Border color |
| `line_width` | no | 12700 | Border width in EMU |
| `no_line` | no | false | No border |
| `dash_style` | no | solid | Border dash style |
| `text` | no | — | Text content |
| `font_size` | no | 14 | Font size in pt |
| `font_name` | no | auto | Font family |
| `font_bold` | no | — | Bold text |
| `text_align` | no | — | Text alignment |
| `text_color` | no | — | Text color (6-digit hex) |

### Connector Fields

| Field | Required | Default | Description |
|-------|----------|---------|-------------|
| `shape_type` | yes | — | Must be `"connector"` |
| `connector_preset` | no | `"curvedConnector3"` | Connector type |
| `source_name` | yes | — | Name of source shape |
| `target_name` | yes | — | Name of target shape |
| `source_anchor_idx` | no | auto | 0=top, 1=left, 2=bottom, 3=right |
| `target_anchor_idx` | no | auto | Same as above |
| `line_color` | no | — | Line color |
| `line_width` | no | 12700 | Line width in EMU |
| `dash_style` | no | solid | Line dash style |
| `arrow` | no | false | Add arrowhead at target |
| `name` | yes | — | Unique connector ID |

### Text Box (Floating Text)

Use `shape_type: "node"` with `no_fill: true` and `no_line: true`:
```json
{
  "shape_type": "node",
  "preset": "RECTANGLE",
  "x": 100000, "y": 100000, "cx": 2000000, "cy": 300000,
  "name": "floating_label",
  "no_fill": true,
  "no_line": true,
  "text": "Some floating text",
  "font_size": 10,
  "text_color": "888888"
}
```

## Quick Sizing Guide

| Object | Typical Width | Typical Height |
|--------|--------------|----------------|
| Standard box | 1,800,000–2,500,000 | 600,000–1,000,000 |
| Small label | 1,000,000–1,500,000 | 300,000–400,000 |
| Large container | 4,000,000–10,000,000 | 2,000,000–5,000,000 |
| Icon circle | 400,000–600,000 | 400,000–600,000 |
| Decision diamond | 1,200,000–1,800,000 | 800,000–1,200,000 |
| Full-width zone | 11,000,000 | varies |

## Tips for High-Fidelity Analysis

1. **Identify ALL objects** — don't miss floating labels, zone borders, or decorations
2. **Use the right preset** — `ROUNDED_RECTANGLE` ≠ `RECTANGLE`; check corner radius
3. **Preserve relative spacing** — maintain proportional gaps between objects
4. **Extract exact colors** — sample from the most saturated area of each object
5. **Track connector routing** — note which sides shapes connect from (anchor indices)
6. **Group similar styles** — shapes of the same type should use consistent sizes/colors
7. **Zone/container borders** — use `no_fill: true` with `dash_style: "dash"` for dashed regions
8. **Center alignment** — if objects are center-aligned, use the same x + cx/2 value
