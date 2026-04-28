"""Verify connector bindings in the generated PPTX."""
from pptx import Presentation
import lxml.etree as ET

PPTX_PATH = "/Volumes/work/Workspace/XDeck/diagram-skill/ppts/archimate-business-process-cyan/archimate-business-process-cyan.pptx"

prs = Presentation(PPTX_PATH)
a_ns = "http://schemas.openxmlformats.org/drawingml/2006/main"
p_ns = "http://schemas.openxmlformats.org/presentationml/2006/main"

for i, slide in enumerate(prs.slides):
    connectors = [s for s in slide.shapes if hasattr(s, "begin_x")]
    nodes = [s for s in slide.shapes if not hasattr(s, "begin_x")]
    print(f"\nSlide {i+1}: {len(nodes)} nodes, {len(connectors)} connectors")

    for c in connectors[:8]:
        el = c._element
        cNvCxnSpPr = el.find(f"{{{p_ns}}}nvCxnSpPr/{{{p_ns}}}cNvCxnSpPr")
        stCxn = cNvCxnSpPr.find(f"{{{a_ns}}}stCxn") if cNvCxnSpPr is not None else None
        endCxn = cNvCxnSpPr.find(f"{{{a_ns}}}endCxn") if cNvCxnSpPr is not None else None

        st = f"st(id={stCxn.get('id')},idx={stCxn.get('idx')})" if stCxn is not None else "no-st"
        en = f"en(id={endCxn.get('id')},idx={endCxn.get('idx')})" if endCxn is not None else "no-en"

        spPr = el.find(f"{{{p_ns}}}spPr")
        ln = spPr.find(f"{{{a_ns}}}ln") if spPr is not None else None
        has_arrow = ln is not None and ln.find(f"{{{a_ns}}}tailEnd") is not None
        has_color = ln is not None and ln.find(f"{{{a_ns}}}solidFill") is not None

        # Get xfrm
        xfrm = el.find(f".//{{{a_ns}}}xfrm")
        off = xfrm.find(f"{{{a_ns}}}off") if xfrm is not None else None
        ext = xfrm.find(f"{{{a_ns}}}ext") if xfrm is not None else None
        pos = f"({off.get('x')},{off.get('y')})" if off is not None else "?"
        size = f"({ext.get('cx')},{ext.get('cy')})" if ext is not None else "?"

        print(f"  {c.name}: {st} | {en} | arrow={has_arrow} color={has_color} | pos={pos} size={size}")

    if len(connectors) > 8:
        print(f"  ... and {len(connectors)-8} more")

print("\nDone.")
