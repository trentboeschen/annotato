"""End-to-end build-time SVG discovery and runtime rendering tests."""
import ast
import io
import json
import math
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import cairo
import cairosvg
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'app'), str(ROOT/'tools')]
import generate_shapes as gen
from shapes import SHAPES, NAMES, supports_fill, DEFAULT
from model import draw

SVG = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">{}</svg>'


def render(name, style='Outline', color=(1,0,0), opacity=1, side=96, width=8):
    surf=cairo.ImageSurface(cairo.FORMAT_ARGB32,side,side)
    draw(cairo.Context(surf),dict(tool='Shape',shape=name,x=0,y=0,w=side,h=side,width=width,color=color,opacity=opacity,style=style))
    buf=io.BytesIO(); surf.write_to_png(buf); buf.seek(0)
    return Image.open(buf).convert('RGBA')


class SvgShapeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.source=Path(self.tmp.name)

    def make(self, body, override=None, name='test-shape'):
        (self.source/f'{name}.svg').write_text(SVG.format(body))
        if override is not None: (self.source/f'{name}.fill.json').write_text(json.dumps(override))
        return name.replace('-',' ').title()

    def compile(self): return gen.discover(self.source)

    def test_existing_library_and_generation_determinism(self):
        names={'Heart','Brain','Star','Sparkle','Cloud','Lightning','Smile','Flower','Ghost','Speech','Crown','Flame','Lightbulb','Warning','Check','Cross','Question','Party'}
        self.assertTrue(names<=set(NAMES)); self.assertEqual(NAMES, sorted(NAMES,key=str.casefold))
        self.assertIn(DEFAULT,NAMES)
        registry,report=gen.discover(ROOT/'shapes-source')
        self.assertEqual(registry,SHAPES)
        gen.write_library(registry,self.source/'one.py'); gen.write_library(registry,self.source/'two.py')
        self.assertEqual((self.source/'one.py').read_bytes(),(self.source/'two.py').read_bytes())
        self.assertTrue(all(report[n]['subpaths']>0 for n in NAMES))
        self.assertTrue(all(not supports_fill(n) for n in ('Check','Cross','Question')))

    def test_discovery_names_and_alphabetical_order(self):
        self.make('<circle cx="12" cy="12" r="9"/>',name='zebra')
        self.make('<path d="M2 2 L22 2 L12 22 Z"/>',name='a-fun-shape')
        registry,reports=self.compile()
        self.assertEqual(list(registry),['A Fun Shape','Zebra']); self.assertEqual(reports['Zebra']['status'],'AUTO FILL')

    def test_closed_path_in_mixed_subpaths_never_fills_open_triangle(self):
        name=self.make('<path d="M2 2H10V10H2Z M14 2 L22 2 L18 10"/>')
        registry,report=self.compile(); self.assertEqual(report[name]['fill_indices'],[0])
        with patch.dict(SHAPES,registry):
            im=render(name,'Filled',width=2)
            self.assertEqual(im.getpixel((24,24))[3],255)
            self.assertEqual(im.getpixel((72,20))[3],0)

    def test_open_stroke_fallback_identical_all_styles(self):
        name=self.make('<polyline points="2 4 12 20 22 4"/><line x1="2" y1="2" x2="22" y2="2"/>')
        registry,report=self.compile(); self.assertEqual(report[name]['status'],'STROKE ONLY')
        with patch.dict(SHAPES,registry):
            self.assertFalse(supports_fill(name))
            a=render(name).tobytes()
            self.assertEqual(a,render(name,'Filled').tobytes()); self.assertEqual(a,render(name,'Translucent').tobytes())

    def test_exact_endpoint_closed_and_joined_reversed_cycle(self):
        name=self.make('<path d="M2 2 H22 V22 H2 L2 2"/>',name='returned')
        joined=self.make('<path d="M2 2 H22"/><path d="M22 22 V2"/><path d="M22 22 H2"/><path d="M2 2 V22"/>',name='joined')
        registry,report=self.compile()
        self.assertEqual(report[name]['fill_indices'],[0]); self.assertEqual(report[joined]['fill_indices'],[0,1,2,3])
        with patch.dict(SHAPES,registry): self.assertEqual(render(joined,'Filled').getpixel((48,48))[3],255)

    def test_gapped_and_branched_cycles_are_not_inferred(self):
        gap=self.make('<path d="M2 2H22V22H2V2.01"/>',name='gap')
        branch=self.make('<path d="M2 2H22"/><path d="M22 2V22"/><path d="M22 22H2"/><path d="M2 22V2"/><path d="M22 2 L12 12"/>',name='branch')
        registry,reports=self.compile(); self.assertFalse(registry[gap]['fill']); self.assertFalse(registry[branch]['fill']); self.assertIn('AMBIGUOUS',reports[branch]['status'])

    def test_nested_circle_default_detail_and_explicit_cutout(self):
        body='<circle cx="12" cy="12" r="10"/><circle cx="12" cy="12" r="4"/>'
        detail=self.make(body,name='detail')
        hole=self.make(body,{'fill':[0],'cutouts':[1]},name='hole')
        registry,reports=self.compile(); self.assertEqual(reports[detail]['detail_indices'],[1]); self.assertEqual(reports[hole]['cutout_indices'],[1]); self.assertTrue(reports[detail]['warnings'])
        with patch.dict(SHAPES,registry):
            d=render(detail,'Filled',width=2); h=render(hole,'Filled',width=2)
            self.assertEqual(d.getpixel((48,48)),(255,0,0,255)); self.assertEqual(h.getpixel((48,48))[3],0)
            self.assertEqual(h.getpixel((20,48))[3],255)
            self.assertLess(max(d.getpixel((64,48))[:3]),15,'interior stroke must contrast with red')
            self.assertGreater(min(render(detail,'Filled',color=(.5,0,0),width=2).getpixel((64,48))[:3]),240)
            self.assertLess(max(render(detail,'Filled',color=(1,1,1),width=2).getpixel((64,48))[:3]),15)

    def test_intersecting_and_self_intersecting_contours_warn(self):
        a=self.make('<circle cx="9" cy="12" r="7"/><circle cx="15" cy="12" r="7"/>',name='overlap')
        b=self.make('<path d="M2 2L22 22L22 2L2 22Z"/>',name='self-crossing')
        registry,reports=self.compile()
        for n in (a,b):
            self.assertFalse(registry[n]['fill']); self.assertIn('AMBIGUOUS',reports[n]['status']); self.assertTrue(reports[n]['warnings'])

    def test_custom_perimeter_not_stroked_and_exterior_details_clipped(self):
        name=self.make('<path d="M2 12H22"/>',{'fill_path':'M6 6H18V18H6Z','details':[0]})
        registry,_=self.compile()
        with patch.dict(SHAPES,registry):
            outline=render(name,width=2); fill=render(name,'Filled',width=2)
            self.assertEqual(outline.getpixel((24,24))[3],0)
            self.assertEqual(fill.getpixel((28,28)),(255,0,0,255))
            self.assertEqual(fill.getpixel((10,48)),(255,0,0,255))
            self.assertEqual(fill.getpixel((48,48)),(0,0,0,255))

    def test_disjoint_contours_and_single_composite_opacity(self):
        name=self.make('<rect x="2" y="2" width="8" height="8"/><rect x="14" y="14" width="8" height="8"/>')
        registry,_=self.compile()
        with patch.dict(SHAPES,registry):
            full=render(name,'Filled',opacity=.5,width=4); trans=render(name,'Translucent',opacity=.5,width=4)
            self.assertIn(full.getpixel((24,24))[3],(127,128)); self.assertIn(full.getpixel((72,72))[3],(127,128))
            self.assertLessEqual(max(full.getchannel('A').getdata()),128)
            self.assertIn(trans.getpixel((24,24))[3],(31,32)); self.assertEqual(trans.getpixel((48,48))[3],0)

    def test_unsupported_svg_and_invalid_overrides_fail_with_filename(self):
        samples=[('<image href="https://example.invalid/a.png"/>',None),('<path d="M2 2L"/>',None),('<path transform="scale(2)" d="M2 2H22"/>',None),('<path fill="red" d="M2 2H22"/>',None),('<path stroke="url(https://example.invalid/color)" d="M2 2H22"/>',None),('<path d="M2 2H22"/>',{'fill':[0]}),('<circle cx="12" cy="12" r="9"/>',{'fill':[1]}),('<circle cx="12" cy="12" r="9"/><circle cx="1" cy="1" r="1"/>',{'fill':[0],'cutouts':[1]}),('<circle cx="12" cy="12" r="9"/>',{'fill':[],'extra':True}),('<path d="M2 2H22"/>',{'fill_path':'M2 2H22'}),('<circle cx="12" cy="12" r="9"/>',{'fill':[0],'details':[0]})]
        for body,override in samples:
            with self.subTest(body=body,override=override):
                for f in self.source.iterdir(): f.unlink()
                self.make(body,override)
                with self.assertRaisesRegex(gen.GeometryError,'test-shape.svg:'): self.compile()

    def test_orphan_override_and_empty_source_fail(self):
        with self.assertRaises(gen.GeometryError): self.compile()
        self.make('<circle cx="12" cy="12" r="9"/>')
        (self.source/'orphan.fill.json').write_text('{}')
        with self.assertRaisesRegex(gen.GeometryError,'orphan'): self.compile()

    def test_path_commands_arc_flags_and_basic_primitives_match_svg(self):
        samples=[
            '<path d="M2 12 q5-10 10 0 t10 0 M2 4 c3 3 7 3 10 0 s7-3 10 0"/>',
            '<path d="m3 8 a5 6 35 0 1 12 5 A3 5 20 1 0 3 8z"/>',
            '<path d="M2 12A10 10 0 0112 2 A10 10 0 0 1 22 12"/>',
            '<g><rect x="3" y="4" width="18" height="16" rx="3" ry="5"/><ellipse cx="12" cy="12" rx="4" ry="2"/><line x1="5" y1="12" x2="9" y2="12"/></g>',
            '<polygon points="12,2 22,18 2,18"/><polyline points="2 22 12 20 22 22"/>',
            '<path d="M2 12 5 8 8 12m3 0 h10 v5 h-10 z"/>',
        ]
        for i,body in enumerate(samples): self.make(body,name=f'example-{i}')
        registry,_=self.compile()
        with patch.dict(SHAPES,registry):
            for i,body in enumerate(samples):
                expected=Image.open(io.BytesIO(cairosvg.svg2png(bytestring=SVG.format(body).encode(),output_width=96,output_height=96))).convert('RGBA').getchannel('A')
                actual=render(f'Example {i}').getchannel('A')
                # CairoSVG's compact arc flags support varies; separately check
                # those coordinates against an expanded, equivalent SVG path.
                if i==2:
                    expanded=body.replace('0 0112','0 0 1 12')
                    expected=Image.open(io.BytesIO(cairosvg.svg2png(bytestring=SVG.format(expanded).encode(),output_width=96,output_height=96))).convert('RGBA').getchannel('A')
                error=sum(abs(x-y) for x,y in zip(expected.getdata(),actual.getdata()))/sum(expected.getdata())
                self.assertLess(error,.04,(i,error))

    def test_actual_vendored_lucide_svg_assets_match_original_strokes(self):
        # Existing original stroked assets, not GTK's fill-only symbolic conversions.
        for file in sorted((ROOT/'icons-source').glob('*.svg')):
            (self.source/file.name).write_bytes(file.read_bytes())
        registry,_=self.compile()
        with patch.dict(SHAPES,registry):
            for file in self.source.glob('*.svg'):
                name=file.stem.replace('-',' ').title()
                a=Image.open(io.BytesIO(cairosvg.svg2png(url=str(file),output_width=96,output_height=96))).convert('RGBA').getchannel('A')
                b=render(name).getchannel('A')
                error=sum(abs(x-y) for x,y in zip(a.getdata(),b.getdata()))/sum(a.getdata())
                self.assertLess(error,.055,(file.name,error))


class FillContextTests(unittest.TestCase):
    def test_fill_controls_follow_selected_shape_without_losing_preference(self):
        tree=ast.parse((ROOT/'app/main.py').read_text())
        window=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='Window')
        scope={'supports_fill':supports_fill}
        methods=('fill_context','sync_fill_controls')
        for m in methods:
            node=next(n for n in window.body if isinstance(n,ast.FunctionDef) and n.name==m)
            exec(compile(ast.Module(body=[node],type_ignores=[]),'<fill-context>','exec'),scope)
        class Radio:
            def set_sensitive(self,value): self.sensitive=value
            def set_active(self,value): self.active=value
        w=type('Window',(),{m:scope[m] for m in methods})()
        w.selected=None; w.tool='Shape'; w.shape='Check'; w.style='Filled'; w.objects=[]
        w.fill_buttons={n:Radio() for n in ('Outline','Filled','Translucent')}; w.describe=lambda *a:None
        w.sync_fill_controls(); self.assertFalse(w.fill_buttons['Filled'].sensitive); self.assertTrue(w.fill_buttons['Outline'].active); self.assertEqual(w.style,'Filled')
        w.shape='Heart'; w.sync_fill_controls(); self.assertTrue(w.fill_buttons['Filled'].sensitive); self.assertTrue(w.fill_buttons['Filled'].active)
        w.selected=0; w.tool='Select'; w.objects=[{'tool':'Shape','shape':'Question','style':'Filled'}]
        w.sync_fill_controls(); self.assertFalse(w.fill_buttons['Filled'].sensitive)
        w.objects=[{'tool':'Rectangle','style':'Translucent'}]; w.sync_fill_controls(); self.assertTrue(w.fill_buttons['Translucent'].sensitive); self.assertTrue(w.fill_buttons['Translucent'].active)


if __name__=='__main__': unittest.main()
