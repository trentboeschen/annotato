"""Headless regression checks for live annotation colors in both shape pickers."""
import ast
import io
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

import cairo
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))
from model import draw
from shapes import NAMES, supports_fill

WINDOW = next(n for n in ast.parse((ROOT/'app/main.py').read_text()).body
              if isinstance(n, ast.ClassDef) and n.name == 'Window')
METHODS = {n.name: n for n in WINDOW.body if isinstance(n, ast.FunctionDef)}


class Widget:
    def __init__(self, **kwargs):
        self.children = []
        self.parent = None
        self.signals = {}
        self.draws = 0
    def append(self, child):
        child.parent = self
        self.children.append(child)
    def attach(self, child, *args): self.append(child)
    def remove(self, child):
        self.children.remove(child)
        child.parent = None
    def set_child(self, child):
        self.children = []
        self.append(child)
    def get_child(self): return self.children[0]
    def get_first_child(self): return self.children[0] if self.children else None
    def get_next_sibling(self):
        siblings = self.parent.children
        i = siblings.index(self)+1
        return siblings[i] if i<len(siblings) else None
    def connect(self, signal, callback): self.signals[signal] = callback
    def set_icon_name(self, name): pass
    def set_popover(self, popover): self.popover = popover
    def set_visible(self, visible): self.visible = visible
    def set_sensitive(self, sensitive): self.sensitive = sensitive
    def set_text(self, text): self.text = text
    def set_draw_func(self, callback): self.draw_func = callback
    def queue_draw(self): self.draws += 1


class PickerColorTests(unittest.TestCase):
    def make_window(self, names=NAMES):
        gtk = SimpleNamespace(**{n: Widget for n in ('MenuButton','Popover','Box','Grid','Button','DrawingArea','Label')},
                              Orientation=SimpleNamespace(VERTICAL=0), Align=SimpleNamespace(CENTER=0))
        scope = {'Gtk': gtk, 'NAMES': names, 'supports_fill': supports_fill, 'draw': draw}
        methods = ('build_shape_picker','draw_shape_picker_preview','refresh_shape_picker_colors','change','change_color')
        for name in methods:
            exec(compile(ast.Module(body=[METHODS[name]],type_ignores=[]),'<picker-color>','exec'),scope)
        w = type('Window',(),{name:scope[name] for name in methods})()
        w.color = (1,0,0)
        w.shape = names[0]
        w.selected = None
        w.shape_menus = []
        w.shape_picker_grids = []
        w.describe = lambda *a: None
        w.margins = lambda *a: None
        w.palette_updates = 0
        def update_palette_icon(): w.palette_updates += 1
        w.update_palette_icon = update_palette_icon
        return w

    def render(self, preview):
        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32,34,34)
        preview.draw_func(preview,cairo.Context(surface),34,34)
        data = io.BytesIO()
        surface.write_to_png(data); data.seek(0)
        return Image.open(data).convert('RGBA')

    def assert_color(self, preview, rgb):
        pixels = list(self.render(preview).getdata())
        opaque = [p[:3] for p in pixels if p[3]==255]
        self.assertTrue(opaque)
        self.assertEqual(set(opaque),{rgb})

    def test_all_shapes_use_restored_active_color(self):
        w = self.make_window()
        # Simulate a color restored from saved preferences before building.
        w.color = (0,1,0)
        menu = w.build_shape_picker()
        pages = (len(NAMES)+24)//25
        following = menu.popover.get_child().children[1].children[2]
        for page in range(pages):
            for button in w.shape_picker_grids[0].children:
                self.assert_color(button.get_child(),(0,255,0))
            if page+1<pages: following.signals['clicked'](following)

    def test_color_changes_redraw_both_picker_layouts(self):
        w = self.make_window()
        w.build_shape_picker(); w.build_shape_picker(Widget())
        for color, rgb in [((1,0,0),(255,0,0)),((0,0,1),(0,0,255)),((1,1,1),(255,255,255)),((0,0,0),(0,0,0))]:
            rgba = SimpleNamespace(red=color[0],green=color[1],blue=color[2])
            w.change_color(SimpleNamespace(get_rgba=lambda:rgba))
            for grid in w.shape_picker_grids:
                for button in grid.children:
                    self.assertEqual(button.get_child().draws,w.palette_updates)
                    self.assert_color(button.get_child(),rgb)
        w.change('width',15)
        self.assertTrue(all(b.get_child().draws==4 for g in w.shape_picker_grids for b in g.children))

    def test_pagination_reads_current_color_and_drops_old_widgets(self):
        # Repeated valid names simulate a library larger than a single page.
        w = self.make_window(list(NAMES)*30)
        menu = w.build_shape_picker()
        grid = w.shape_picker_grids[0]
        old = [b.get_child() for b in grid.children]
        w.change('color',(0,0,1))
        nav = menu.popover.get_child().children[1]
        following = nav.children[2]
        following.signals['clicked'](following)
        self.assertEqual(nav.children[1].text.split(' / ')[0],'2')
        w.change('color',(0,1,0))
        for button in grid.children:
            self.assert_color(button.get_child(),(0,255,0))
            self.assertEqual(button.get_child().draws,1)
        self.assertTrue(all(p.draws==1 for p in old))

if __name__=='__main__': unittest.main()
