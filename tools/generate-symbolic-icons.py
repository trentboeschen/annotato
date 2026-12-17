#!/usr/bin/env python3
"""Convert bundled Lucide/Feather strokes into GTK-compatible fill-only paths.

Run only when editing the source artwork; Inkscape is a development tool,
not a build or runtime dependency. GTK's legacy symbolic recoloring ignores
SVG stroke and fill paint, so every visible stroke must be explicit geometry.
"""
from pathlib import Path
import subprocess
import tempfile
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'icons-source'
DEST = ROOT / 'app/icons/hicolor/scalable/actions'
NS = 'http://www.w3.org/2000/svg'
ET.register_namespace('', NS)

def convert(src, dest):
    with tempfile.TemporaryDirectory() as temp:
        exported = Path(temp) / 'converted.svg'
        subprocess.run([
            'inkscape', str(src), '--batch-process',
            '--actions=select-all;object-stroke-to-path;export-type:svg;'
            f'export-filename:{exported};export-do',
        ], check=True, capture_output=True)
        converted = ET.parse(exported).getroot()
    result = ET.Element(f'{{{NS}}}svg', {
        'width': '24', 'height': '24', 'viewBox': '0 0 24 24',
    })
    def walk(element):
        for child in element:
            if child.tag in (f'{{{NS}}}defs',):
                continue
            if not child.tag.startswith(f'{{{NS}}}'):
                continue  # editor metadata
            if 'transform' in child.attrib:
                raise ValueError(f'{src}: unexpected transform; flatten it first')
            if child.tag == f'{{{NS}}}g':
                walk(child)
            elif child.tag == f'{{{NS}}}path':
                style = dict(x.split(':', 1) for x in child.get('style', '').split(';') if ':' in x)
                if style.get('fill', child.get('fill', '')) in ('', 'none'):
                    raise ValueError(f'{src}: stroke-to-path produced an unfilled path')
                if style.get('stroke', child.get('stroke', 'none')) != 'none':
                    raise ValueError(f'{src}: stroke still present')
                attrs = {'d': child.attrib['d'], 'fill': '#000000'}
                rule = style.get('fill-rule', child.get('fill-rule', 'nonzero'))
                if rule != 'nonzero':
                    attrs['fill-rule'] = rule
                ET.SubElement(result, f'{{{NS}}}path', attrs)
            else:
                raise ValueError(f'{src}: unexpected element {child.tag}')
    walk(converted)
    if not len(result):
        raise ValueError(f'{src}: empty icon')
    ET.indent(result, space='  ')
    dest.write_text(ET.tostring(result, encoding='unicode') + '\n')

if __name__ == '__main__':
    DEST.mkdir(parents=True, exist_ok=True)
    for src in sorted(SOURCE.glob('*.svg')):
        convert(src, DEST / f'annotato-lucide-outline-{src.stem}-symbolic.svg')
    print(f'Generated {len(list(SOURCE.glob("*.svg")))} outline symbolic icons.')
