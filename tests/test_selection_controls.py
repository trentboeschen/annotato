"""Headless checks for selection-dependent edit controls and shortcuts."""
import ast
import copy
from pathlib import Path
from types import SimpleNamespace
import unittest

SOURCE = (Path(__file__).resolve().parents[1] / 'app/main.py').read_text()
TREE = ast.parse(SOURCE)
WINDOW = next(n for n in TREE.body if isinstance(n, ast.ClassDef) and n.name == 'Window')
METHODS = {n.name: n for n in WINDOW.body if isinstance(n, ast.FunctionDef)}


class Widget:
    def __init__(self):
        self.visible = None
        self.active = False
        self.draws = 0
        self.closed = False

    def set_visible(self, visible):
        self.visible = bool(visible)

    def set_active(self, active):
        self.active = active

    def queue_draw(self):
        self.draws += 1

    def popdown(self):
        self.closed = True


class SelectionControlsTests(unittest.TestCase):
    def setUp(self):
        names = ('sync_edit_controls', 'set_selection', 'choose', 'begin',
                 'coords', 'checkpoint', 'undo', 'redo', 'delete')
        scope = {'copy': copy, 'bounds': lambda o: o['bounds']}
        for name in names:
            exec(compile(ast.Module(body=[METHODS[name]], type_ignores=[]),
                         '<selection-test>', 'exec'), scope)
        cls = type('FakeWindow', (), {name: scope[name] for name in names})
        self.w = w = cls()
        w.wide_edit = Widget()
        w.compact_edit = Widget()
        w.edit_text_buttons = [Widget(), Widget()]
        w.compact_layout = False
        w.selected = None
        w.objects = [dict(tool='Shape', bounds=(20, 20, 50, 50), width=5),
                     dict(tool='Text', bounds=(100, 100, 70, 20), width=5)]
        w.base = SimpleNamespace(get_width=lambda: 300, get_height=lambda: 300)
        w.undo_stack = []
        w.redo_stack = []
        w.refresh = lambda: None
        w.tool = 'Select'
        w.tool_buttons = {'Select': [Widget(), Widget()], 'Pen': [Widget(), Widget()]}
        w.syncing_tools = False
        w.scale = 1
        w.offset = (0, 0)
        w.area = Widget()
        w.sync_edit_controls()

    def assert_visibility(self, wide, compact, text=False):
        self.assertEqual(self.w.wide_edit.visible, wide)
        self.assertEqual(self.w.compact_edit.visible, compact)
        self.assertEqual([b.visible for b in self.w.edit_text_buttons], [text, text])

    def test_start_hidden_in_both_layouts(self):
        self.assert_visibility(False, False)
        self.w.compact_layout = True
        self.w.sync_edit_controls()
        self.assert_visibility(False, False)

    def test_select_shape_then_text_then_empty_canvas(self):
        self.w.begin(None, 35, 35)
        self.assertEqual(self.w.selected, 0)
        self.assert_visibility(True, False)
        self.w.begin(None, 120, 110)
        self.assertEqual(self.w.selected, 1)
        self.assert_visibility(True, False, True)
        self.w.begin(None, 250, 250)
        self.assertIsNone(self.w.selected)
        self.assert_visibility(False, False)

    def test_select_outside_image_deselects(self):
        self.w.begin(None, 35, 35)
        self.w.begin(None, -10, 35)
        self.assertIsNone(self.w.selected)
        self.assert_visibility(False, False)

    def test_actual_breakpoint_callbacks_preserve_selection_visibility(self):
        w = self.w
        wide, compact, compact_pop = Widget(), Widget(), Widget()
        scope = {'self': w, 'wide': wide, 'compact': compact, 'compact_pop': compact_pop}
        for node in ast.walk(METHODS['__init__']):
            if isinstance(node, ast.FunctionDef) and node.name in ('narrow', 'expanded'):
                exec(compile(ast.Module(body=[node], type_ignores=[]), '<breakpoint>', 'exec'), scope)
        w.set_selection(1)
        scope['narrow']()
        self.assert_visibility(False, True, True)
        self.assertTrue(compact.visible)
        w.set_selection(None)
        self.assert_visibility(False, False)
        scope['expanded']()
        self.assert_visibility(False, False)
        self.assertTrue(wide.visible)
        self.assertTrue(compact_pop.closed)
        w.set_selection(0)
        self.assert_visibility(True, False)

    def test_tool_change_clears_selection_but_same_tool_does_not(self):
        self.w.set_selection(0)
        self.w.choose('Select')
        self.assert_visibility(True, False)
        self.w.choose('Pen')
        self.assertIsNone(self.w.selected)
        self.assert_visibility(False, False)

    def test_delete_undo_redo_clear_selection(self):
        w = self.w
        w.set_selection(0)
        w.delete()
        self.assert_visibility(False, False)
        self.assertEqual(len(w.objects), 1)
        w.set_selection(0)
        w.undo()
        self.assert_visibility(False, False)
        self.assertEqual(len(w.objects), 2)
        w.set_selection(1)
        w.redo()
        self.assert_visibility(False, False)
        self.assertEqual(len(w.objects), 1)

    def test_invalid_index_never_shows_controls(self):
        self.w.set_selection(9)
        self.assert_visibility(False, False)

    def test_load_clears_selection(self):
        self.assertTrue(any(isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                            and n.func.attr == 'set_selection' and len(n.args) == 1
                            and isinstance(n.args[0], ast.Constant) and n.args[0].value is None
                            for n in ast.walk(METHODS['load_bytes'])))

    def test_undo_redo_are_keyboard_only(self):
        init = METHODS['__init__']
        for n in ast.walk(init):
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == 'button':
                self.assertFalse(any(isinstance(a, ast.Constant) and a.value in ('undo-2', 'redo-2') for a in n.args))
        self.assertIn("('undo',['<Control>z'],self.undo)", SOURCE)
        self.assertIn("('redo',['<Control><Shift>z','<Control>y'],self.redo)", SOURCE)


if __name__ == '__main__':
    unittest.main()
