"""Headless contract checks. GTK UI runtime testing is still required."""
import ast
import configparser
import io
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]
SRC=(ROOT/'app/main.py').read_text()
TREE=ast.parse(SRC)

def method(class_name, method_name):
    cls=next(n for n in TREE.body if isinstance(n,ast.ClassDef) and n.name==class_name)
    return next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name==method_name)

class IntegrationContracts(unittest.TestCase):
    def test_desktop_entry(self):
        parser=configparser.ConfigParser(interpolation=None)
        parser.optionxform=str
        parser.read(ROOT/'packaging/org.annotato.Editor.desktop')
        d=parser['Desktop Entry']
        self.assertEqual(d['Name'],'Annotato')
        self.assertEqual(d['Exec'],'annotato %F')
        self.assertEqual(d['Icon'],'org.annotato.Editor')
        self.assertTrue({'image/png','image/jpeg','image/webp','image/svg+xml','image/tiff'} <= set(d['MimeType'].split(';')))
        self.assertTrue({'Screenshot','Markup','Annotation','Clipboard'} <= set(d['Keywords'].split(';')))
        self.assertIn('HANDLES_OPEN',SRC)
        self.assertNotIn('mimeapps.list', (ROOT/'build.sh').read_text())

    def test_no_horizontal_scroller(self):
        self.assertNotIn('Gtk.ScrolledWindow',SRC)
        self.assertIn("Adw.BreakpointCondition.parse('max-width: 980sp')",SRC)
        self.assertIn('compact.set_visible(True)',SRC)
        self.assertIn('wide_edit.set_visible(False)',SRC)
        self.assertIn('self.build_tools(compact_tools,compact_pop)',SRC)
        self.assertIn('self.build_edit_controls(edit_grid,compact_pop)',SRC)

    def test_file_and_clipboard_launch_are_separate(self):
        events=[]
        class FakeWindow:
            def __init__(self,app): events.append(('window',app))
            def present(self): events.append(('present',))
            def load_file(self,file): events.append(('file',file))
            def arm_startup_clipboard(self): events.append(('arm',))
        scope={'Window':FakeWindow}
        for name in ['do_activate','do_open']:
            exec(compile(ast.Module(body=[method('App',name)],type_ignores=[]),'<launch-test>','exec'),scope)
        scope['do_open']('app',['first.png','second.jpg'],2,'')
        self.assertEqual(events,[('window','app'),('present',),('file','first.png'),('window','app'),('present',),('file','second.jpg')])
        events.clear(); scope['do_activate']('app')
        self.assertEqual(events,[('window','app'),('arm',),('present',)])

    def test_icon_assets(self):
        paths=list((ROOT/'app/icons/hicolor/scalable/actions').glob('*.svg'))
        self.assertEqual(len(paths),33)
        self.assertTrue(all(p.name.startswith('annotato-lucide-outline-') for p in paths))
        assets={p.stem.removeprefix('annotato-lucide-outline-').removesuffix('-symbolic') for p in paths}
        tools=next(n for n in TREE.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='TOOLS' for t in n.targets))
        self.assertTrue(set(ast.literal_eval(tools.value).values())<=assets)
        for node in ast.walk(TREE):
            if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute):
                if node.func.attr in ('image','menu','button'):
                    idx={'image':0,'menu':1,'button':2}[node.func.attr]
                    if len(node.args)>idx and isinstance(node.args[idx],ast.Constant) and isinstance(node.args[idx].value,str):
                        self.assertIn(node.args[idx].value,assets)
        for p in paths:
            with self.subTest(p=p.name):
                root=ET.parse(p).getroot()
                self.assertEqual(root.attrib['viewBox'],'0 0 24 24')
                self.assertGreater(len(root),0)
                for path in root:
                    self.assertEqual(path.tag, '{http://www.w3.org/2000/svg}path')
                    self.assertTrue(path.get('d'))
                    self.assertEqual(path.get('fill'), '#000000')
                    self.assertNotIn('stroke', path.attrib)
                    self.assertNotIn('style', path.attrib)
                self.assertNotIn('stroke', root.attrib)
                self.assertNotIn('fill', root.attrib)
                try:
                    import cairosvg
                    from PIL import Image
                except ImportError:
                    continue
                image=Image.open(io.BytesIO(cairosvg.svg2png(url=str(p))))
                self.assertIsNotNone(image.convert('RGBA').getchannel('A').getbbox())

    def test_symbolic_recolor_preserves_original_outline(self):
        try:
            import cairosvg
            from PIL import Image
        except ImportError:
            self.skipTest('CairoSVG and Pillow needed for developer visual tests')
        source=ROOT/'icons-source'
        dest=ROOT/'app/icons/hicolor/scalable/actions'
        def render(data):
            return Image.open(io.BytesIO(cairosvg.svg2png(bytestring=data,output_width=96,output_height=96))).convert('RGBA')
        for original in sorted(source.glob('*.svg')):
            with self.subTest(icon=original.stem):
                svg=ET.parse(dest/f'annotato-lucide-outline-{original.stem}-symbolic.svg').getroot()
                # Simulate GTK traditional symbolic coloring by overriding every
                # path's fill and discarding stroke paint. All open-line artwork
                # must remain visible and hollow shapes must remain hollow.
                for path in svg:
                    path.set('fill','#ffffff')
                    path.attrib.pop('stroke',None)
                a=render(original.read_bytes()).getchannel('A')
                b=render(ET.tostring(svg)).getchannel('A')
                ap=list(a.getdata()); bp=list(b.getdata())
                self.assertGreater(sum(bp),0)
                error=sum(abs(x-y) for x,y in zip(ap,bp))/sum(ap)
                self.assertLess(error,.065)
                if original.stem in ('circle','square'):
                    self.assertEqual(b.getpixel((48,48)),0)
        self.assertIn("return 'annotato-lucide-outline-'",SRC)

if __name__=='__main__': unittest.main()
