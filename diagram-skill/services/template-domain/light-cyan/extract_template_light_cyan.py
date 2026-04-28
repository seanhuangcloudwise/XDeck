import json
import posixpath
import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

PPTX_PATH = Path('/Volumes/work/Workspace/A-Deck/projects/bpmn-purple-demo/bpmn-cyan-demo-compact-10slides.pptx')
OUT_ROOT = Path('/Volumes/work/Workspace/XDeck/diagram-skill/services/template-domain/light-cyan')
OUT_MANIFEST = OUT_ROOT / 'manifest.json'
OUT_CATALOG = OUT_ROOT / 'catalog.json'

NS = {
    'a': 'http://schemas.openxmlformats.org/drawingml/2006/main',
    'p': 'http://schemas.openxmlformats.org/presentationml/2006/main',
}
REL_NS = 'http://schemas.openxmlformats.org/package/2006/relationships'
DOC_REL_NS = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'


def hex_from_color_node(node):
    if node is None:
        return None
    srgb = node.find('a:srgbClr', NS)
    if srgb is not None:
        return srgb.attrib.get('val', '').upper()
    sysc = node.find('a:sysClr', NS)
    if sysc is not None:
        return sysc.attrib.get('lastClr', '').upper()
    prst = node.find('a:prstClr', NS)
    if prst is not None:
        return prst.attrib.get('val', '').upper()
    return None


def part_rels_path(part_path):
    parent = posixpath.dirname(part_path)
    name = posixpath.basename(part_path)
    return posixpath.join(parent, '_rels', name + '.rels')


def resolve_target_path(base_part, target):
    if target.startswith('/'):
        return target.lstrip('/')
    base_dir = posixpath.dirname(base_part)
    return posixpath.normpath(posixpath.join(base_dir, target))


def read_relationship_targets(zf, rels_path):
    if rels_path not in zf.namelist():
        return {}
    rels_root = ET.fromstring(zf.read(rels_path))
    rels = {}
    for rel in rels_root.findall(f'{{{REL_NS}}}Relationship'):
        rid = rel.attrib.get('Id')
        target = rel.attrib.get('Target')
        if rid and target:
            rels[rid] = target
    return rels


def extract_placeholder_from_shape(shape, shape_type):
    ph = None
    cnvpr = None
    xfrm = None

    if shape_type == 'sp':
        ph = shape.find('./p:nvSpPr/p:nvPr/p:ph', NS)
        cnvpr = shape.find('./p:nvSpPr/p:cNvPr', NS)
        xfrm = shape.find('./p:spPr/a:xfrm', NS)
    elif shape_type == 'pic':
        ph = shape.find('./p:nvPicPr/p:nvPr/p:ph', NS)
        cnvpr = shape.find('./p:nvPicPr/p:cNvPr', NS)
        xfrm = shape.find('./p:spPr/a:xfrm', NS)
    elif shape_type == 'graphicFrame':
        ph = shape.find('./p:nvGraphicFramePr/p:nvPr/p:ph', NS)
        cnvpr = shape.find('./p:nvGraphicFramePr/p:cNvPr', NS)
        xfrm = shape.find('./p:xfrm', NS)
    elif shape_type == 'cxnSp':
        ph = shape.find('./p:nvCxnSpPr/p:nvPr/p:ph', NS)
        cnvpr = shape.find('./p:nvCxnSpPr/p:cNvPr', NS)
        xfrm = shape.find('./p:spPr/a:xfrm', NS)

    if ph is None:
        return None

    text_nodes = shape.findall('.//a:t', NS)
    sample_text = ''.join([n.text for n in text_nodes if n.text])

    out = {
        'shapeType': shape_type,
        'shapeId': cnvpr.attrib.get('id') if cnvpr is not None else None,
        'shapeName': cnvpr.attrib.get('name') if cnvpr is not None else None,
        'phType': ph.attrib.get('type', 'body'),
        'phIdx': ph.attrib.get('idx'),
        'phOrient': ph.attrib.get('orient'),
        'phSz': ph.attrib.get('sz'),
        'sampleText': sample_text if sample_text else None,
    }

    if xfrm is not None:
        off = xfrm.find('./a:off', NS)
        ext = xfrm.find('./a:ext', NS)
        if off is not None and ext is not None:
            out['x'] = int(off.attrib.get('x', '0'))
            out['y'] = int(off.attrib.get('y', '0'))
            out['cx'] = int(ext.attrib.get('cx', '0'))
            out['cy'] = int(ext.attrib.get('cy', '0'))

    return out


def extract_layout_info(zf, layout_part):
    layout_root = ET.fromstring(zf.read(layout_part))
    c_sld = layout_root.find('./p:cSld', NS)
    placeholders = []

    for tag in ['sp', 'pic', 'graphicFrame', 'cxnSp']:
        for shape in layout_root.findall(f'.//p:{tag}', NS):
            p = extract_placeholder_from_shape(shape, tag)
            if p is not None:
                placeholders.append(p)

    placeholders.sort(key=lambda x: (
        int(x['phIdx']) if x['phIdx'] and str(x['phIdx']).isdigit() else 9999,
        int(x['shapeId']) if x['shapeId'] and str(x['shapeId']).isdigit() else 9999,
    ))

    return {
        'file': layout_part,
        'type': layout_root.attrib.get('type'),
        'preserve': layout_root.attrib.get('preserve'),
        'matchingName': layout_root.attrib.get('matchingName'),
        'name': c_sld.attrib.get('name') if c_sld is not None else None,
        'placeholderCount': len(placeholders),
        'placeholders': placeholders,
    }


with zipfile.ZipFile(PPTX_PATH, 'r') as zf:
    theme_xml = zf.read('ppt/theme/theme1.xml')
    theme_root = ET.fromstring(theme_xml)
    clr_scheme = theme_root.find('.//a:clrScheme', NS)

    ordered = [
        'lt1', 'dk1', 'lt2', 'dk2',
        'accent1', 'accent2', 'accent3', 'accent4', 'accent5', 'accent6',
        'hlink', 'folHlink',
    ]
    colors = {}
    for key in ordered:
        node = clr_scheme.find(f'a:{key}', NS) if clr_scheme is not None else None
        colors[key] = hex_from_color_node(node)

    master_files = sorted([
        n for n in zf.namelist()
        if re.match(r'ppt/slideMasters/slideMaster\d+\.xml$', n)
    ])
    masters = []
    for mf in master_files:
        root = ET.fromstring(zf.read(mf))
        clr_map_node = root.find('.//p:clrMap', NS)
        clr_map = clr_map_node.attrib if clr_map_node is not None else {}

        rels = read_relationship_targets(zf, part_rels_path(mf))
        layout_refs = root.findall('.//p:sldLayoutIdLst/p:sldLayoutId', NS)
        layouts = []
        for lr in layout_refs:
            rid = lr.attrib.get(f'{{{DOC_REL_NS}}}id')
            if not rid or rid not in rels:
                continue
            layout_part = resolve_target_path(mf, rels[rid])
            if layout_part in zf.namelist():
                layouts.append(extract_layout_info(zf, layout_part))

        masters.append({
            'file': mf,
            'clrMap': clr_map,
            'layoutCount': len(layouts),
            'layouts': layouts,
        })

manifest = {
    'templateId': 'light-cyan',
    'templateName': 'light-cyan',
    'source': {
        'filePath': str(PPTX_PATH),
        'type': 'pptx',
    },
    'theme': {
        'colorScheme': colors,
        'semanticRoles': {
            'textLight': colors.get('lt1'),
            'textDark': colors.get('dk1'),
            'backgroundLight': colors.get('lt2'),
            'backgroundDark': colors.get('dk2'),
            'shape1': colors.get('accent1'),
            'shape2': colors.get('accent2'),
            'shape3': colors.get('accent3'),
            'shape4': colors.get('accent4'),
            'shape5': colors.get('accent5'),
            'shape6': colors.get('accent6'),
        },
    },
    'masters': masters,
    'constraints': {
        'noHardcodedThemeColors': True,
        'allowReservedSemanticColorsOnly': True,
    },
}

catalog = {
    'templateId': 'light-cyan',
    'manifest': 'services/template-domain/light-cyan/manifest.json',
    'sourcePptx': str(PPTX_PATH),
    'status': 'active',
}

OUT_MANIFEST.parent.mkdir(parents=True, exist_ok=True)
OUT_CATALOG.parent.mkdir(parents=True, exist_ok=True)
OUT_MANIFEST.write_text(json.dumps(manifest, ensure_ascii=True, indent=2) + '\n', encoding='utf-8')
OUT_CATALOG.write_text(json.dumps(catalog, ensure_ascii=True, indent=2) + '\n', encoding='utf-8')

print('WROTE', OUT_MANIFEST)
print('WROTE', OUT_CATALOG)
print('SEMANTIC_ROLES', json.dumps(manifest['theme']['semanticRoles'], ensure_ascii=True))
print('MASTER_COUNT', len(masters))
