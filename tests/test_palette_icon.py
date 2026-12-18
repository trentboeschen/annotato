"""Headless checks for the active-color symbolic palette icon."""
import ast
from pathlib import Path
from types import SimpleNamespace
import unittest

SOURCE = (Path(__file__).resolve().parents[1] / 'app/main.py').read_text()
WINDOW = next(n for n in ast.parse(SOURCE).body
              if isinstance(n, ast.ClassDef) and n.name == 'Window')
METHODS = {n.name: n for n in WINDOW.body if isinstance(n, ast.FunctionDef)}


class PaletteIconTests(unittest.TestCase):
    def make_window(self, color=(.9, .12, .19), name='annotato-palette-abc'):
        names = ('update_palette_icon', 'change_color', 'change', 'refresh_shape_picker_colors')
        scope = {}
        for method in names:
            exec(compile(ast.Module(body=[METHODS[method]], type_ignores=[]),
                         '<palette-test>', 'exec'), scope)
        cls = type('FakeWindow', (), {method: scope[method] for method in names})
        w = cls()
        w.color = color
        w.selected = None
        w.shape_picker_grids = []
        w.palette_icon = SimpleNamespace(get_name=lambda: name)
        w.palette_button = object()
        w.css = []
        w.palette_css = SimpleNamespace(load_from_string=w.css.append)
        w.labels = []
        w.describe = lambda widget, label: w.labels.append((widget, label))
        return w

    def test_initial_preference_sets_outline_color_and_tooltip(self):
        w = self.make_window((1, 0, .5))
        w.update_palette_icon()
        self.assertIn('image#annotato-palette-abc { color: #ff0080;', w.css[-1])
        self.assertEqual(w.labels[-1], (w.palette_button, 'Annotation color: #FF0080'))

    def test_preset_or_custom_color_updates_same_icon(self):
        w = self.make_window()
        for color, hex_color in [((1, 0, 0), '#ff0000'), ((.2, .4, .6), '#336699')]:
            button = SimpleNamespace(get_rgba=lambda: SimpleNamespace(
                red=color[0], green=color[1], blue=color[2]))
            w.change_color(button)
            self.assertEqual(w.color, color)
            self.assertIn('color: '+hex_color+';', w.css[-1])
        self.assertEqual(len(w.css), 2)

    def test_black_and_white_keep_exact_color_with_contrast_shadow(self):
        for value, hex_color, shadow in [(0, '#000000', 'rgba(255,255,255,0.85)'),
                                         (1, '#ffffff', 'rgba(0,0,0,0.85)')]:
            with self.subTest(color=hex_color):
                w = self.make_window((value,)*3)
                w.update_palette_icon()
                self.assertIn('color: '+hex_color+';', w.css[-1])
                self.assertIn('-gtk-icon-shadow: 0 0 1px '+shadow+';', w.css[-1])

    def test_selected_annotation_color_still_updates_and_checkpoints(self):
        w = self.make_window()
        w.selected = 0
        w.objects = [{'color': w.color}]
        before = []
        draws = []
        w.checkpoint = lambda: before.append(w.objects[0]['color'])
        w.area = SimpleNamespace(queue_draw=lambda: draws.append(True))
        w.change('color', (0, .5, 1))
        self.assertEqual(before, [(.9, .12, .19)])
        self.assertEqual(w.objects[0]['color'], (0, .5, 1))
        self.assertEqual(draws, [True])
        self.assertIn('color: #0080ff;', w.css[-1])
        w.change('width', 10)
        self.assertEqual(len(w.css), 1)

    def test_styles_are_scoped_to_individual_windows(self):
        a = self.make_window((1, 0, 0), 'annotato-palette-abc')
        b = self.make_window((0, 0, 1), 'annotato-palette-def')
        a.update_palette_icon(); b.update_palette_icon()
        self.assertNotIn('palette-def', a.css[-1])
        self.assertNotIn('palette-abc', b.css[-1])
        self.assertIn('color: #ff0000;', a.css[-1])
        self.assertIn('color: #0000ff;', b.css[-1])

    def test_single_icon_no_separate_dot_and_provider_cleanup(self):
        self.assertNotIn('color_preview', SOURCE)
        self.assertNotIn('palette_content', SOURCE)
        self.assertIn('palette.set_child(self.palette_icon)', SOURCE)
        self.assertIn('self.update_palette_icon()', SOURCE)
        close = ast.unparse(METHODS['on_close'])
        self.assertIn('Gtk.StyleContext.remove_provider_for_display(self.get_display(), self.palette_css)', close)


if __name__ == '__main__':
    unittest.main()
