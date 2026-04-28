"""Simplified template-aware PPTX generation engine.

This implementation uses python-pptx directly and supports:
- Template manifest loading
- Layout lookup by layout XML file name
- Slide generation from slide specs
- Basic shape rendering with semantic fill/line roles
- Connector binding with begin_connect/end_connect
- Connector dash styles and configurable head/tail arrowheads
"""

from __future__ import annotations

import base64
import io
import json
from pathlib import Path

from lxml import etree
from pptx import Presentation as PptxPresentation
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
from pptx.enum.dml import MSO_LINE_DASH_STYLE
from pptx.enum.shapes import MSO_CONNECTOR_TYPE, MSO_SHAPE
from pptx.util import Emu, Pt


P_NS = "http://schemas.openxmlformats.org/presentationml/2006/main"
A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"


class TemplateManifest:
    """Parsed template manifest with layout and color lookups."""

    def __init__(self, manifest_path: str | Path):
        self.manifest_path = Path(manifest_path)
        self.template_dir = self.manifest_path.parent

        with open(self.manifest_path, encoding="utf-8") as f:
            self.data = json.load(f)

        self.template_id = self.data["templateId"]
        self.source_pptx = Path(self.data["source"]["filePath"])
        self.color_scheme = self.data["theme"]["colorScheme"]
        self.semantic_roles = self.data["theme"]["semanticRoles"]

        self._layouts = {}
        for master in self.data.get("masters", []):
            for layout in master.get("layouts", []):
                file_name = Path(layout.get("file", "")).name
                if file_name:
                    self._layouts[file_name] = layout

        self.palette_override = {}
        override_path = self.template_dir / "palette.override.json"
        if override_path.exists():
            with open(override_path, encoding="utf-8") as f:
                self.palette_override = json.load(f)

    def get_color(self, role: str) -> str:
        """Get color hex by semantic role, with palette override support."""
        if role in self.palette_override:
            return self.palette_override[role]
        if role in self.semantic_roles:
            return self.semantic_roles[role]
        if role in self.color_scheme:
            return self.color_scheme[role]
        raise KeyError(f"Unknown color role: {role}")

    def get_layout_by_file(self, file_name: str) -> dict | None:
        """Get layout metadata by layout XML filename (e.g. slideLayout3.xml)."""
        return self._layouts.get(file_name)


class PptxGenerator:
    """Generate a PPTX from a template manifest and slide specs."""

    _PRESET_MAP = {
        "rect": MSO_SHAPE.RECTANGLE,
        "roundRect": MSO_SHAPE.ROUNDED_RECTANGLE,
        "ellipse": MSO_SHAPE.OVAL,
        "diamond": MSO_SHAPE.DIAMOND,
        "cube": MSO_SHAPE.CUBE,
        "can": MSO_SHAPE.CAN,
        "star4": MSO_SHAPE.STAR_4_POINT,
        "star5": MSO_SHAPE.STAR_5_POINT,
        "star6": MSO_SHAPE.STAR_6_POINT,
        "star8": MSO_SHAPE.STAR_8_POINT,
        "lightningBolt": MSO_SHAPE.LIGHTNING_BOLT,
        "foldedCorner": MSO_SHAPE.FOLDED_CORNER,
    }

    _CONNECTOR_MAP = {
        "straightConnector1": MSO_CONNECTOR_TYPE.STRAIGHT,
        "bentConnector3": MSO_CONNECTOR_TYPE.ELBOW,
        "curvedConnector3": MSO_CONNECTOR_TYPE.CURVE,
    }

    _SHAPE_ALIASES = {
        "RECT": "RECTANGLE",
        "ROUNDRECT": "ROUNDED_RECTANGLE",
        "ELLIPSE": "OVAL",
        "TRIANGLE": "ISOSCELES_TRIANGLE",
        "STAR4": "STAR_4_POINT",
        "STAR5": "STAR_5_POINT",
        "STAR6": "STAR_6_POINT",
        "STAR8": "STAR_8_POINT",
        "LIGHTNINGBOLT": "LIGHTNING_BOLT",
        "FOLDEDCORNER": "FOLDED_CORNER",
    }

    _CONNECTOR_ALIASES = {
        "STRAIGHTCONNECTOR1": "STRAIGHT",
        "BENTCONNECTOR3": "ELBOW",
        "CURVEDCONNECTOR3": "CURVE",
    }

    _DASH_MAP = {
        "dot": MSO_LINE_DASH_STYLE.ROUND_DOT,
        "dash": MSO_LINE_DASH_STYLE.DASH,
        "lgDash": MSO_LINE_DASH_STYLE.LONG_DASH,
        "sysDash": MSO_LINE_DASH_STYLE.DASH,
    }

    def __init__(self, manifest: TemplateManifest | None = None, default_font_name: str | None = None):
        self.manifest = manifest
        self.default_font_name = default_font_name

    def generate(self, slide_specs: list[dict], output_path: str | Path) -> Path:
        """Generate PPTX file and return output path."""
        if self.manifest is None:
            raise ValueError("manifest is required for template-based generation")

        output_path = Path(output_path)
        prs = PptxPresentation(str(self.manifest.source_pptx))

        self._remove_all_slides(prs)

        for slide_spec in slide_specs:
            layout_file = slide_spec.get("layout", "slideLayout3.xml")
            layout = self._find_layout(prs, layout_file)
            slide = prs.slides.add_slide(layout)

            self._fill_placeholders(slide, slide_spec.get("content") or {})
            self._add_shapes(slide, slide_spec.get("shapes") or [])

        output_path.parent.mkdir(parents=True, exist_ok=True)
        prs.save(str(output_path))
        return output_path

    def generate_white_canvas(
        self,
        slide_specs: list[dict],
        output_path: str | Path,
        slide_width: int = 12192000,
        slide_height: int = 6858000,
        background_color: str = "FFFFFF",
    ) -> Path:
        """Generate PPTX on a blank white canvas without custom templates."""
        output_path = Path(output_path)
        prs = PptxPresentation()
        prs.slide_width = Emu(int(slide_width))
        prs.slide_height = Emu(int(slide_height))

        if not self.default_font_name:
            self.default_font_name = _extract_theme_default_font(prs) or "Segoe UI"

        blank_layout = prs.slide_layouts[6] if len(prs.slide_layouts) > 6 else prs.slide_layouts[0]

        for slide_spec in slide_specs:
            slide = prs.slides.add_slide(blank_layout)
            self._apply_slide_background(slide, background_color)
            self._add_shapes(slide, slide_spec.get("shapes") or [])

        output_path.parent.mkdir(parents=True, exist_ok=True)
        prs.save(str(output_path))
        return output_path

    def _apply_slide_background(self, slide, background_color: str) -> None:
        fill = slide.background.fill
        fill.solid()
        fill.fore_color.rgb = _rgb(background_color)

    def _remove_all_slides(self, prs: PptxPresentation) -> None:
        """Remove all slides from presentation while keeping layouts/themes."""
        slide_ids = list(prs.slides._sldIdLst)
        for slide_id in slide_ids:
            rel_id = slide_id.rId
            prs.part.drop_rel(rel_id)
            prs.slides._sldIdLst.remove(slide_id)

    def _find_layout(self, prs: PptxPresentation, layout_file: str):
        """Find slide layout by OOXML partname suffix, fallback to first layout."""
        target = f"/{'ppt/slideLayouts/' + layout_file}"
        for layout in prs.slide_layouts:
            try:
                partname = str(layout.part.partname)
                if partname == target:
                    return layout
            except Exception:
                continue
        return prs.slide_layouts[0]

    def _fill_placeholders(self, slide, content: dict) -> None:
        """Fill title/subtitle placeholders when present."""
        title = content.get("title")
        subtitle = content.get("subtitle")

        if title and slide.shapes.title is not None:
            slide.shapes.title.text = str(title)

        if subtitle:
            for shape in slide.placeholders:
                if getattr(shape, "placeholder_format", None) is None:
                    continue
                if shape.placeholder_format.type == 1:  # subtitle
                    shape.text = str(subtitle)
                    break

    def _add_shapes(self, slide, shapes: list[dict]) -> None:
        """Render node shapes first, then connectors for proper binding."""
        connector_specs = [s for s in shapes if s.get("shape_type") == "connector"]
        picture_specs = [s for s in shapes if s.get("shape_type") == "picture"]
        node_specs = [s for s in shapes if s.get("shape_type") != "connector"]
        node_specs = [s for s in node_specs if s.get("shape_type") != "picture"]

        name_to_shape = {}
        for spec in node_specs:
            shp = self._add_node_shape(slide, spec)
            if shp is not None:
                name = spec.get("name")
                if name:
                    shp.name = name
                    name_to_shape[name] = shp

        for spec in picture_specs:
            shp = self._add_picture(slide, spec)
            if shp is not None:
                name = spec.get("name")
                if name:
                    shp.name = name
                    name_to_shape[name] = shp

        for spec in connector_specs:
            self._add_connector(slide, spec, name_to_shape)

    def _add_picture(self, slide, spec: dict):
        x = Emu(int(spec.get("x", 0)))
        y = Emu(int(spec.get("y", 0)))
        cx = Emu(int(spec.get("cx", 914400)))
        cy = Emu(int(spec.get("cy", 914400)))

        image_stream = None
        if spec.get("image_data"):
            try:
                image_stream = io.BytesIO(base64.b64decode(spec["image_data"]))
            except Exception:
                image_stream = None

        image_path = spec.get("image_path")
        if image_stream is None and image_path:
            image_path = Path(image_path)
            if not image_path.exists():
                return None

        if image_stream is None and not image_path:
            return None

        pic = slide.shapes.add_picture(image_stream or str(image_path), x, y, cx, cy)

        crop_left = spec.get("crop_left")
        crop_top = spec.get("crop_top")
        crop_right = spec.get("crop_right")
        crop_bottom = spec.get("crop_bottom")

        if crop_left is not None:
            pic.crop_left = float(crop_left)
        if crop_top is not None:
            pic.crop_top = float(crop_top)
        if crop_right is not None:
            pic.crop_right = float(crop_right)
        if crop_bottom is not None:
            pic.crop_bottom = float(crop_bottom)

        return pic

    def _add_node_shape(self, slide, spec: dict):
        preset = spec.get("preset", "rect")
        x = Emu(int(spec.get("x", 0)))
        y = Emu(int(spec.get("y", 0)))
        cx = Emu(int(spec.get("cx", 914400)))
        cy = Emu(int(spec.get("cy", 914400)))

        shape_type = self._resolve_shape_type(preset)
        shape = slide.shapes.add_shape(shape_type, x, y, cx, cy)

        # Fill
        if spec.get("no_fill"):
            shape.fill.background()
        else:
            fill_color = spec.get("fill")
            if not fill_color and spec.get("fill_role"):
                if self.manifest is not None:
                    fill_color = self.manifest.get_color(spec["fill_role"])
            if fill_color:
                shape.fill.solid()
                shape.fill.fore_color.rgb = _rgb(fill_color)

        # Border
        if spec.get("no_line"):
            shape.line.fill.background()
            line_color = None
        else:
            line_color = spec.get("line_color")
            if not line_color and spec.get("line_role"):
                if self.manifest is not None:
                    line_color = self.manifest.get_color(spec["line_role"])
        if line_color:
            shape.line.color.rgb = _rgb(line_color)
            shape.line.width = Emu(int(spec.get("line_width", 12700)))
            dash = spec.get("dash_style")
            if dash in self._DASH_MAP:
                shape.line.dash_style = self._DASH_MAP[dash]

        # Text
        text = spec.get("text")
        if text:
            tf = shape.text_frame
            tf.clear()
            # Padding: 3 px top/bottom, 4 px left/right (1 px = 9525 EMU)
            tf.margin_top    = Emu(3 * 9525)
            tf.margin_bottom = Emu(3 * 9525)
            tf.margin_left   = Emu(4 * 9525)
            tf.margin_right  = Emu(4 * 9525)
            tf.word_wrap = True

            font_size = Pt(float(spec.get("font_size", 14)))
            font_name = spec.get("font_name") or self.default_font_name
            font_bold = spec.get("font_bold")
            text_align = spec.get("text_align")
            text_color = spec.get("text_color")
            if not text_color and spec.get("text_role"):
                if self.manifest is not None:
                    text_color = self.manifest.get_color(spec["text_role"])

            lines = str(text).split("\n")
            for idx, line in enumerate(lines):
                if idx == 0:
                    para = tf.paragraphs[0]
                else:
                    para = tf.add_paragraph()
                para.alignment = _paragraph_alignment(text_align)
                run = para.add_run()
                run.text = line
                run.font.size = font_size
                if font_name:
                    run.font.name = str(font_name)
                if font_bold is not None:
                    run.font.bold = bool(font_bold)
                if text_color:
                    run.font.color.rgb = _rgb(text_color)

        # Icon overlay (small marker at top-right corner)
        icon = spec.get("icon")
        if icon:
            self._add_icon_overlay(slide, spec, icon)

        self._strip_theme_effects(shape)

        return shape

    # ── ArchiMate-style icon markers ──────────────────────────────
    _ICON_PRESETS: dict[str, int] = {
        "circle":   MSO_SHAPE.OVAL,
        "gear":     MSO_SHAPE.STAR_16_POINT,   # 16-pt star approximates gear teeth
        "square":   MSO_SHAPE.RECTANGLE,
        "diamond":  MSO_SHAPE.DIAMOND,
        "star":     MSO_SHAPE.STAR_5_POINT,
        "hexagon":  MSO_SHAPE.HEXAGON,
        "triangle": MSO_SHAPE.ISOSCELES_TRIANGLE,
        "document": MSO_SHAPE.FLOWCHART_DOCUMENT,
    }

    def _add_icon_overlay(self, slide, parent_spec: dict, icon: str | dict) -> None:
        if isinstance(icon, str):
            icon = {"type": icon}

        icon_type = icon.get("type", "circle")

        # Dispatch to ArchiMate compound icon renderer
        if icon_type.startswith("archimate_"):
            self._add_archimate_icon(slide, parent_spec, icon)
            return

        icon_size = int(icon.get("size", 120000))
        margin = int(icon.get("margin", 20000))
        position = icon.get("position", "top-right")

        px = int(parent_spec.get("x", 0))
        py = int(parent_spec.get("y", 0))
        pcx = int(parent_spec.get("cx", 914400))
        pcy = int(parent_spec.get("cy", 914400))

        if position == "top-right":
            ix = px + pcx - icon_size - margin
            iy = py + margin
        elif position == "top-left":
            ix = px + margin
            iy = py + margin
        elif position == "bottom-right":
            ix = px + pcx - icon_size - margin
            iy = py + pcy - icon_size - margin
        else:
            ix = px + margin
            iy = py + pcy - icon_size - margin

        preset = self._ICON_PRESETS.get(icon_type, MSO_SHAPE.OVAL)
        shp = slide.shapes.add_shape(preset, Emu(ix), Emu(iy), Emu(icon_size), Emu(icon_size))

        icon_fill = icon.get("fill")
        if icon_fill:
            shp.fill.solid()
            shp.fill.fore_color.rgb = _rgb(icon_fill)
        else:
            shp.fill.solid()
            shp.fill.fore_color.rgb = RGBColor(0xFF, 0xFF, 0xFF)

        icon_line_color = icon.get("line_color") or parent_spec.get("line_color")
        if icon_line_color:
            shp.line.color.rgb = _rgb(icon_line_color)
            shp.line.width = Emu(9525)
        else:
            shp.line.fill.background()

        self._strip_theme_effects(shp)

    def _add_archimate_icon(self, slide, parent_spec: dict, icon: dict) -> None:
        """Render an ArchiMate element-type notation icon as compound shapes.

        Supported archimate_ types:
          archimate_goal        – 5-pt star   (Motivation/Goal)
          archimate_role        – circle       (Business Actor/Role)
          archimate_process     – 16-pt star   (Business Process / App Function)
          archimate_component   – box+tabs     (Application Component)
          archimate_node        – 3D cube      (Technology Node)
          archimate_data_store  – cylinder     (Data Object / Data Store)
          archimate_artifact    – cylinder     (Artifact)
        """
        icon_type = icon.get("type", "archimate_role")
        size      = int(icon.get("size", 150000))
        margin    = int(icon.get("margin", 18000))
        fill      = icon.get("fill", "FFFFFF")
        lc        = icon.get("line_color") or parent_spec.get("line_color", "888888")
        lw        = Emu(9525)

        px  = int(parent_spec.get("x",  0))
        py  = int(parent_spec.get("y",  0))
        pcx = int(parent_spec.get("cx", 914400))

        # Top-right corner placement
        ox = px + pcx - size - margin
        oy = py + margin

        def sub(preset, ax, ay, acx, acy):
            shp = slide.shapes.add_shape(
                preset, Emu(int(ax)), Emu(int(ay)), Emu(int(acx)), Emu(int(acy))
            )
            shp.fill.solid()
            shp.fill.fore_color.rgb = _rgb(fill)
            shp.line.color.rgb      = _rgb(lc)
            shp.line.width          = lw
            self._strip_theme_effects(shp)
            return shp

        if icon_type == "archimate_goal":
            # Motivation / Goal – 5-pointed star outline
            sub(MSO_SHAPE.STAR_5_POINT, ox, oy, size, size)

        elif icon_type == "archimate_role":
            # Business Actor / Role – hollow circle
            sub(MSO_SHAPE.OVAL, ox, oy, size, size)

        elif icon_type == "archimate_process":
            # Business Process / App Function – gear-like 16-pt star
            sub(MSO_SHAPE.STAR_16_POINT, ox, oy, size, size)

        elif icon_type == "archimate_component":
            # Application Component – large square + two small side tabs
            #   ┌──┐
            #   ├──┤  ← two small squares project from the left edge
            #   └──┘
            s = size
            off  = int(s * 0.30)
            body = int(s * 0.72)
            mini = int(s * 0.35)
            # main body (offset right+down)
            sub(MSO_SHAPE.RECTANGLE, ox + off, oy + off, body, body)
            # top tab
            sub(MSO_SHAPE.RECTANGLE, ox, oy + int(s * 0.12), mini, mini)
            # bottom tab
            sub(MSO_SHAPE.RECTANGLE, ox, oy + int(s * 0.53), mini, mini)

        elif icon_type == "archimate_node":
            # Technology Node – 3-D cube (two offset rectangles)
            s    = size
            face = int(s * 0.72)
            off  = int(s * 0.28)
            # back face (top-left)
            sub(MSO_SHAPE.RECTANGLE, ox,       oy,       face + off // 2, face)
            # front face (bottom-right, rendered on top)
            sub(MSO_SHAPE.RECTANGLE, ox + off, oy + off, face,            face)

        elif icon_type in ("archimate_data_store", "archimate_artifact"):
            # Data Store / Artifact – standing cylinder (ellipse cap + rect body)
            s  = size
            eh = int(s * 0.28)           # ellipse cap height
            # body rectangle (overlaps ellipse centre)
            sub(MSO_SHAPE.RECTANGLE, ox, oy + eh // 2, s, s - eh // 2)
            # top ellipse (drawn last → on top of body)
            sub(MSO_SHAPE.OVAL,      ox, oy,            s, eh)

        else:
            # Fallback: strip "archimate_" prefix and look up simple preset
            key    = icon_type.replace("archimate_", "")
            preset = self._ICON_PRESETS.get(key, MSO_SHAPE.OVAL)
            sub(preset, ox, oy, size, size)

    def _add_connector(self, slide, spec: dict, name_to_shape: dict[str, object]) -> None:
        # Waypoint mode: draw as freeform polyline for precise path control
        waypoints = spec.get("waypoints")
        if waypoints and len(waypoints) >= 2:
            self._add_freeform_connector(slide, spec, waypoints)
            return

        src = name_to_shape.get(spec.get("source_name"))
        tgt = name_to_shape.get(spec.get("target_name"))
        if not src or not tgt:
            return

        cxn_type = self._resolve_connector_type(spec.get("connector_preset", "curvedConnector3"))

        # Compute proper start/end from shape center + anchor direction
        x = int(spec.get("x", 0))
        y = int(spec.get("y", 0))
        cx = int(spec.get("cx", 1))
        cy = int(spec.get("cy", 0))

        # Ensure non-degenerate connector box
        end_x = x + cx
        end_y = y + cy
        if abs(cx) < 100:
            cx = 100
            end_x = x + cx
        if abs(cy) < 100 and cy != 0:
            cy = 100 if cy > 0 else -100
            end_y = y + cy

        conn = slide.shapes.add_connector(cxn_type, Emu(min(x, end_x)), Emu(min(y, end_y)),
                                          Emu(max(x, end_x)), Emu(max(y, end_y)))

        source_anchor = spec.get("source_anchor_idx")
        target_anchor = spec.get("target_anchor_idx")

        # Preserve explicit anchors by default; auto-anchor only when anchors are missing
        # unless caller explicitly sets auto_anchor=true.
        auto_anchor = bool(spec.get("auto_anchor", source_anchor is None or target_anchor is None))
        if auto_anchor:
            source_anchor, target_anchor = self._nearest_anchor_pair(src, tgt)

        if source_anchor is None:
            source_anchor = 3
        if target_anchor is None:
            target_anchor = 1

        try:
            conn.begin_connect(src, int(source_anchor))
        except Exception:
            pass
        try:
            conn.end_connect(tgt, int(target_anchor))
        except Exception:
            pass

        if spec.get("name"):
            conn.name = spec["name"]

        line_color = spec.get("line_color")
        if not line_color and spec.get("line_role"):
            if self.manifest is not None:
                line_color = self.manifest.get_color(spec["line_role"])
        if line_color:
            conn.line.color.rgb = _rgb(line_color)
        conn.line.width = Emu(int(spec.get("line_width", 12700)))

        dash = spec.get("dash_style")
        if dash in self._DASH_MAP:
            conn.line.dash_style = self._DASH_MAP[dash]

        self._apply_connector_ends(conn, spec)
        self._strip_theme_effects(conn)

    def _resolve_shape_type(self, preset: str | None):
        if not preset:
            return MSO_SHAPE.RECTANGLE
        if preset in self._PRESET_MAP:
            return self._PRESET_MAP[preset]

        normalized = str(preset).strip()
        upper = normalized.upper()
        upper = self._SHAPE_ALIASES.get(upper, upper)
        enum_name = upper.replace("-", "_").replace(" ", "_")
        return getattr(MSO_SHAPE, enum_name, MSO_SHAPE.RECTANGLE)

    def _resolve_connector_type(self, preset: str | None):
        if not preset:
            return MSO_CONNECTOR_TYPE.CURVE
        if preset in self._CONNECTOR_MAP:
            return self._CONNECTOR_MAP[preset]

        normalized = str(preset).strip()
        upper = normalized.upper()
        upper = self._CONNECTOR_ALIASES.get(upper, upper)
        enum_name = upper.replace("-", "_").replace(" ", "_")
        return getattr(MSO_CONNECTOR_TYPE, enum_name, MSO_CONNECTOR_TYPE.CURVE)

        line_color = spec.get("line_color")
        if not line_color and spec.get("line_role"):
            if self.manifest is not None:
                line_color = self.manifest.get_color(spec["line_role"])
        if line_color:
            conn.line.color.rgb = _rgb(line_color)
        conn.line.width = Emu(int(spec.get("line_width", 12700)))

        dash = spec.get("dash_style")
        if dash in self._DASH_MAP:
            conn.line.dash_style = self._DASH_MAP[dash]

        self._apply_connector_ends(conn, spec)
        self._strip_theme_effects(conn)
    def _add_freeform_connector(self, slide, spec: dict, waypoints: list[list[int]]) -> None:
        """Render a connector as a freeform polyline with explicit waypoints."""
        xs = [int(p[0]) for p in waypoints]
        ys = [int(p[1]) for p in waypoints]
        min_x, min_y = min(xs), min(ys)
        max_x, max_y = max(xs), max(ys)
        width = max(max_x - min_x, 1)
        height = max(max_y - min_y, 1)

        builder = slide.shapes.build_freeform(min_x, min_y)
        builder.add_line_segments([(x, y) for x, y in zip(xs, ys)])
        shape = builder.convert_to_shape(Emu(min_x), Emu(min_y))

        if spec.get("name"):
            shape.name = spec["name"]

        shape.fill.background()

        line_color = spec.get("line_color")
        if not line_color and spec.get("line_role"):
            if self.manifest is not None:
                line_color = self.manifest.get_color(spec["line_role"])
        if line_color:
            shape.line.color.rgb = _rgb(line_color)
        shape.line.width = Emu(int(spec.get("line_width", 12700)))

        dash = spec.get("dash_style")
        if dash in self._DASH_MAP:
            shape.line.dash_style = self._DASH_MAP[dash]

        self._strip_theme_effects(shape)

    def _strip_theme_effects(self, shape) -> None:
        """Remove theme-driven style/effects to keep visual output deterministic."""
        try:
            el = shape._element

            style = el.find(f"{{{P_NS}}}style")
            if style is not None:
                el.remove(style)

            sp_pr = el.find(f"{{{P_NS}}}spPr")
            if sp_pr is None:
                return

            for tag in ("effectLst", "effectDag", "scene3d", "sp3d"):
                node = sp_pr.find(f"{{{A_NS}}}{tag}")
                if node is not None:
                    sp_pr.remove(node)

            ln = sp_pr.find(f"{{{A_NS}}}ln")
            if ln is not None:
                for tag in ("effectLst", "effectDag"):
                    node = ln.find(f"{{{A_NS}}}{tag}")
                    if node is not None:
                        ln.remove(node)
        except Exception:
            return

    @staticmethod
    def _anchor_point(shape, anchor_idx: int) -> tuple[int, int]:
        """Return approximate anchor point for top/left/bottom/right indices."""
        left = int(shape.left)
        top = int(shape.top)
        width = int(shape.width)
        height = int(shape.height)

        cx = left + width // 2
        cy = top + height // 2

        # 0=top, 1=left, 2=bottom, 3=right (default for AutoShape)
        if anchor_idx == 0:
            return cx, top
        if anchor_idx == 1:
            return left, cy
        if anchor_idx == 2:
            return cx, top + height
        return left + width, cy

    def _nearest_anchor_pair(self, src_shape, tgt_shape) -> tuple[int, int]:
        """Pick the source/target anchor pair with minimum Euclidean distance."""
        candidate_idxs = (0, 1, 2, 3)
        best_src = 3
        best_tgt = 1
        best_d2: int | None = None

        for s_idx in candidate_idxs:
            sx, sy = self._anchor_point(src_shape, s_idx)
            for t_idx in candidate_idxs:
                tx, ty = self._anchor_point(tgt_shape, t_idx)
                d2 = (sx - tx) * (sx - tx) + (sy - ty) * (sy - ty)
                if best_d2 is None or d2 < best_d2:
                    best_d2 = d2
                    best_src = s_idx
                    best_tgt = t_idx

        return best_src, best_tgt

    def _apply_connector_ends(self, conn, spec: dict) -> None:
        """Apply OOXML arrowhead configuration (head/tail types)."""
        p_ns = P_NS
        a_ns = A_NS

        sp_pr = conn._element.find(f"{{{p_ns}}}spPr")
        if sp_pr is None:
            return

        ln = sp_pr.find(f"{{{a_ns}}}ln")
        if ln is None:
            ln = etree.SubElement(sp_pr, f"{{{a_ns}}}ln")

        # Clear existing end markers to avoid duplicates.
        for child in list(ln):
            tag = etree.QName(child).localname
            if tag in {"headEnd", "tailEnd"}:
                ln.remove(child)

        head_type = spec.get("head_type", "none")
        tail_type = spec.get("tail_type", "none")
        if not tail_type and spec.get("arrow"):
            tail_type = "triangle"

        if head_type and head_type != "none":
            head = etree.SubElement(ln, f"{{{a_ns}}}headEnd")
            head.set("type", head_type)
            head.set("w", "med")
            head.set("len", "med")

        if tail_type and tail_type != "none":
            tail = etree.SubElement(ln, f"{{{a_ns}}}tailEnd")
            tail.set("type", tail_type)
            tail.set("w", "med")
            tail.set("len", "med")


def _rgb(hex_color: str) -> RGBColor:
    """Convert RRGGBB hex string to RGBColor."""
    hex_color = hex_color.strip().lstrip("#")
    if len(hex_color) != 6:
        return RGBColor(0x48, 0x74, 0xCB)
    return RGBColor(int(hex_color[0:2], 16), int(hex_color[2:4], 16), int(hex_color[4:6], 16))


def _extract_theme_default_font(prs: PptxPresentation) -> str | None:
    """Extract default latin font from current presentation theme."""
    try:
        theme_xml = prs.slide_master.part.theme_part.blob
        root = etree.fromstring(theme_xml)
        ns = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main"}

        minor = root.find(".//a:themeElements/a:fontScheme/a:minorFont/a:latin", namespaces=ns)
        major = root.find(".//a:themeElements/a:fontScheme/a:majorFont/a:latin", namespaces=ns)

        for node in (minor, major):
            if node is None:
                continue
            typeface = node.get("typeface")
            if typeface and not typeface.startswith("+"):
                return typeface
    except Exception:
        return None


def _paragraph_alignment(value: str | None):
    mapping = {
        "left": PP_ALIGN.LEFT,
        "center": PP_ALIGN.CENTER,
        "right": PP_ALIGN.RIGHT,
        "justify": PP_ALIGN.JUSTIFY,
    }
    return mapping.get(str(value).lower() if value else "", PP_ALIGN.CENTER)
    return None
