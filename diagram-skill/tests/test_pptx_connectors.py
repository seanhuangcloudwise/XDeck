"""Test python-pptx connector API to understand the XML it generates."""
from pptx import Presentation
from pptx.util import Inches
from pptx.enum.shapes import MSO_CONNECTOR_TYPE
import lxml.etree as ET

prs = Presentation()
slide = prs.slides.add_slide(prs.slide_layouts[6])  # blank

# Add two rectangles
shp1 = slide.shapes.add_shape(1, Inches(1), Inches(1), Inches(2), Inches(1))
shp1.name = "Source"
shp2 = slide.shapes.add_shape(1, Inches(5), Inches(3), Inches(2), Inches(1))
shp2.name = "Target"

# --- Straight connector ---
conn = slide.shapes.add_connector(
    MSO_CONNECTOR_TYPE.STRAIGHT,
    Inches(2), Inches(1.5),
    Inches(5), Inches(3.5),
)
conn.begin_connect(shp1, 3)  # right
conn.end_connect(shp2, 1)    # left

print("=== STRAIGHT CONNECTOR XML ===")
print(ET.tostring(conn._element, pretty_print=True).decode())

# --- Elbow (bent) connector ---
conn2 = slide.shapes.add_connector(
    MSO_CONNECTOR_TYPE.ELBOW,
    Inches(2), Inches(1.5),
    Inches(5), Inches(3.5),
)
conn2.begin_connect(shp1, 2)  # bottom
conn2.end_connect(shp2, 0)    # top

print("=== ELBOW CONNECTOR XML ===")
print(ET.tostring(conn2._element, pretty_print=True).decode())

# --- Curved connector ---
conn3 = slide.shapes.add_connector(
    MSO_CONNECTOR_TYPE.CURVED,
    Inches(2), Inches(1.5),
    Inches(5), Inches(3.5),
)
conn3.begin_connect(shp1, 3)
conn3.end_connect(shp2, 1)

print("=== CURVED CONNECTOR XML ===")
print(ET.tostring(conn3._element, pretty_print=True).decode())

# Print shape IDs
print(f"Shape1 id={shp1.shape_id}, Shape2 id={shp2.shape_id}")

# Print connection point info
print("\n=== Connection point mapping for rect (0=top CCW) ===")
print("0=top, 1=left, 2=bottom, 3=right")

prs.save("/tmp/test_connectors.pptx")
print("\nSaved to /tmp/test_connectors.pptx")
