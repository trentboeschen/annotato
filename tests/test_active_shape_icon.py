"""Headless tests for the active shape in the split button and compact menu."""
import ast
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

import cairo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))
from model import draw
from shapes import NAMES

TREE = ast.parse((ROOT / 'app/main.py').read_text())
WINDOW = next(n for n in TREE.body if isinstance(n, ast.ClassDef) and n.name == 'Window')
METHODS = {n.name: n for n in WINDOW.body if isinstance(n, ast.FunctionDef)}

class Widget:
    def __init__(self, **kwargs):
        self.kwargs = kwargs
        self.draws = 0
        self.active = False
        self.target = True
    def queue_draw(self): self.draws += 1
    def set_active(self, value): self.active = value
    def set_visible_child_name(self, name): self.visible_child = name
    def set_from_icon_name(self, name): self.icon_name = name
    def set_halign(self, value): self.halign = value
    def set_valign(self, value): self.valign = value
    def set_can_target(self, value): self.target = value
    def set_draw_func(self, fn): self.draw_func = fn

class ActiveShapeIconTests(unittest.TestCase):
    def setUp(self):
        scope = {'draw': draw, 'Gtk': SimpleNamespace(DrawingArea=Widget, Align=SimpleNamespace(CENTER=0))}
        for node in TREE.body:
            if (isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'TOOLS' for t in node.targets)) or (isinstance(node, ast.FunctionDef) and node.name == 'icon_name'):
                exec(compile(ast.Module(body=[node], type_ignores=[]), '<shape-icon>', 'exec'), scope)
        names = ('make_shape_icon', 'draw_active_shape_icon', 'choose', 'set_shape')
        for name in names:
            exec(compile(ast.Module(body=[METHODS[name]], type_ignores=[]), '<shape-icon>', 'exec'), scope)
        self.w = w = type('FakeWindow', (), {n: scope[n] for n in names})()
        w.shape = 'Brain'  # Simulate the restored preference.
        w.tool = 'Pen'
        w.shape_icons = []
        w.tool_buttons = {n: [Widget(), Widget()] for n in ('Pen', 'Shape', 'Select')}
        w.shape_menus = [Widget(), Widget()]
        w.compact_display = Widget()
        w.compact_current = Widget()
        w.compact_button = Widget()
        w.syncing_tools = False
        w.area = Widget()
        w.set_selection = lambda index: setattr(w, 'selected', index)
        w.describe = lambda widget, label: setattr(widget, 'label', label)
        self.icons = [w.make_shape_icon(), w.make_shape_icon(18), w.make_shape_icon()]

    def render(self, shape, size, foreground):
        self.w.shape = shape
        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size)
        widget = SimpleNamespace(get_color=lambda: SimpleNamespace(red=foreground, green=foreground, blue=foreground, alpha=1))
        self.w.draw_active_shape_icon(widget, cairo.Context(surface), size, size)
        surface.flush()
        return bytes(surface.get_data())

    def test_all_shapes_render_as_distinct_outlines_at_toolbar_size(self):
        for size in (18, 20):
            with self.subTest(size=size):
                masks = {}
                for shape in NAMES:
                    dark = self.render(shape, size, 0)
                    light = self.render(shape, size, 1)
                    # ARGB32 alpha byte on the supported little-endian test host.
                    mask = dark[3::4]
                    self.assertGreater(sum(mask), 0, shape)
                    self.assertEqual(mask, light[3::4], shape)
                    self.assertNotEqual(dark, light, shape)
                    self.assertEqual(max(dark[0::4]), 0, shape)
                    self.assertGreater(max(light[0::4]), 0, shape)
                    masks[shape] = mask
                # Arbitrary new SVGs may intentionally share the same geometry.
                legacy = ('Heart','Brain','Star','Sparkle','Cloud','Lightning','Smile','Flower','Ghost','Speech','Crown','Flame','Lightbulb','Warning','Check','Cross','Question','Party')
                self.assertEqual(len({masks[n] for n in legacy}),len(legacy))
        heart = self.render('Heart', 20, 1)
        self.assertEqual(heart[(10*20+10)*4+3], 0)

    def test_icons_have_fixed_size_and_do_not_intercept_clicks(self):
        self.assertEqual([i.kwargs['content_width'] for i in self.icons], [20, 18, 20])
        self.assertTrue(all(not i.target for i in self.icons))
        self.assertTrue(all(i.draw_func == self.w.draw_active_shape_icon for i in self.icons))

    def test_restored_shape_is_visible_when_tool_is_selected(self):
        self.w.choose('Shape')
        self.assertEqual(self.w.shape, 'Brain')
        self.assertEqual(self.w.compact_display.visible_child, 'shape')
        self.assertIn('Brain', self.w.compact_button.label)

    def test_every_shape_selection_updates_all_three_previews_and_tooltips(self):
        for index, shape in enumerate(NAMES, 1):
            self.w.set_shape(shape)
            self.assertEqual(self.w.shape, shape)
            self.assertEqual(self.w.tool, 'Shape')
            self.assertEqual([i.draws for i in self.icons], [index]*3)
            self.assertTrue(all(b.active and b.label == 'Shape: '+shape for b in self.w.tool_buttons['Shape']))
            self.assertTrue(all(b.label == 'Choose shape: '+shape for b in self.w.shape_menus))
            self.assertEqual(self.w.compact_display.visible_child, 'shape')
            self.assertIn(shape, self.w.compact_button.label)

    def test_switching_away_keeps_last_shape_and_restores_normal_icon(self):
        self.w.set_shape('Flower')
        self.w.choose('Pen')
        self.assertEqual(self.w.compact_display.visible_child, 'tool')
        self.assertEqual(self.w.compact_current.icon_name, 'annotato-lucide-outline-pen-symbolic')
        self.assertEqual(self.w.shape, 'Flower')
        self.w.choose('Shape')
        self.assertEqual(self.w.compact_display.visible_child, 'shape')
        self.assertIn('Flower', self.w.compact_button.label)

    def test_both_toolbar_layouts_share_shape_button_builder(self):
        init = ast.unparse(METHODS['__init__'])
        tools = ast.unparse(METHODS['build_tools'])
        self.assertIn('self.build_tools(wide)', init)
        self.assertIn('self.build_tools(compact_tools, compact_pop)', init)
        self.assertIn('b.set_child(self.make_shape_icon())', tools)
        self.assertIn('widget.append(self.build_shape_picker(pop))', tools)
        self.assertIn("self.compact_display.add_named(self.make_shape_icon(18), 'shape')", init)

if __name__ == '__main__':
    unittest.main()
