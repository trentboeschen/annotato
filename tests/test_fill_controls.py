"""Headless checks for inline shape-fill selection; GTK runtime is separate."""
import ast
from pathlib import Path
from types import SimpleNamespace
import unittest

SOURCE = Path(__file__).resolve().parents[1] / 'app/main.py'
TREE = ast.parse(SOURCE.read_text())
WINDOW = next(n for n in TREE.body if isinstance(n, ast.ClassDef) and n.name == 'Window')
METHOD = next(n for n in WINDOW.body if isinstance(n, ast.FunctionDef) and n.name == 'build_fill_controls')


class FakeBox:
    def __init__(self, **kwargs):
        self.children = []

    def append(self, widget):
        self.children.append(widget)


class FakeCheckButton:
    def __init__(self, label):
        self.label = label
        self.active = False
        self.group = [self]
        self.callbacks = []

    def set_group(self, other):
        self.group = other.group
        self.group.append(self)

    def get_active(self):
        return self.active

    def connect(self, signal, callback):
        assert signal == 'toggled'
        self.callbacks.append(callback)

    def set_active(self, active):
        if active == self.active:
            return
        if active:
            for other in self.group:
                if other is not self:
                    other.set_active(False)
        self.active = active
        for callback in self.callbacks:
            callback(self)


class FillControlsTests(unittest.TestCase):
    def build(self, saved):
        gtk = SimpleNamespace(
            Label=lambda **kwargs: kwargs,
            Align=SimpleNamespace(START=0),
            Orientation=SimpleNamespace(VERTICAL=1),
            Box=FakeBox,
            CheckButton=FakeCheckButton,
        )
        scope = {'Gtk': gtk}
        exec(compile(ast.Module(body=[METHOD], type_ignores=[]), '<fill-controls>', 'exec'), scope)
        changes = []
        window = SimpleNamespace(style=saved, describe=lambda *_: None,
                                 change=lambda *args: changes.append(args))
        attached = []
        grid = SimpleNamespace(attach=lambda widget, *pos: attached.append((widget, pos)))
        scope['build_fill_controls'](window, grid)
        return {b.label: b for b in attached[1][0].children}, changes

    def test_restores_saved_style_without_change(self):
        for saved in ('Outline', 'Filled', 'Translucent'):
            with self.subTest(saved=saved):
                buttons, changes = self.build(saved)
                self.assertEqual([k for k, b in buttons.items() if b.get_active()], [saved])
                self.assertEqual(changes, [])

    def test_only_active_choice_changes_model(self):
        buttons, changes = self.build('Outline')
        for style in ('Filled', 'Translucent', 'Outline'):
            buttons[style].set_active(True)
            self.assertEqual([k for k, b in buttons.items() if b.get_active()], [style])
        buttons['Outline'].set_active(True)
        self.assertEqual(changes, [('style', 'Filled'), ('style', 'Translucent'), ('style', 'Outline')])

    def test_settings_use_inline_choices_not_dropdown(self):
        init = next(n for n in WINDOW.body if isinstance(n, ast.FunctionDef) and n.name == '__init__')
        self.assertTrue(any(isinstance(n, ast.Attribute) and n.attr == 'build_fill_controls' for n in ast.walk(init)))
        for node in ast.walk(METHOD):
            if isinstance(node, ast.Attribute):
                self.assertNotIn(node.attr, ('DropDown', 'Popover', 'MenuButton'))


if __name__ == '__main__':
    unittest.main()
