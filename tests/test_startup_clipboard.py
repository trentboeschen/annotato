"""Execute the actual startup and paste methods against simulated GTK events.

These tests check event ordering and cancellation, not real compositor behavior.
"""
import ast
from pathlib import Path
from types import SimpleNamespace
import unittest

TREE = ast.parse((Path(__file__).resolve().parents[1] / 'app/main.py').read_text())
WINDOW = next(n for n in TREE.body if isinstance(n, ast.ClassDef) and n.name == 'Window')
NAMES = {'arm_startup_clipboard', 'startup_focus_changed', 'try_startup_clipboard',
         'cancel_startup_clipboard', 'paste', 'load_file', 'open_file', 'on_close'}
METHODS = [n for n in WINDOW.body if isinstance(n, ast.FunctionDef) and n.name in NAMES]
CONSTANTS = [n for n in TREE.body if isinstance(n, ast.Assign) and any(
    isinstance(t, ast.Name) and t.id.startswith('STARTUP_CLIPBOARD_') for t in n.targets)]

class Cancellable:
    def __init__(self): self.cancelled = False
    def cancel(self): self.cancelled = True

class FakeGLib:
    SOURCE_REMOVE = False
    class Error(Exception): pass
    def __init__(self): self.sources = {}; self.next = 0
    def idle_add(self, fn): return self.timeout_add(0, fn)
    def timeout_add(self, delay, fn):
        self.next += 1
        self.sources[self.next] = (delay, fn)
        return self.next
    def source_remove(self, source): del self.sources[source]
    def step(self):
        source = next(iter(self.sources))
        _, fn = self.sources.pop(source)
        assert fn() is False

class FakeClip:
    def __init__(self): self.requests = []
    def read_texture_async(self, cancellable, callback):
        self.requests.append((cancellable, callback))
    def read_texture_finish(self, result):
        if isinstance(result, Exception): raise result
        if result is None: return None
        return SimpleNamespace(save_to_png_bytes=lambda: SimpleNamespace(get_data=lambda: result))
    def deliver(self, result, request=-1):
        # Simulate even a callback that arrives after cancellation.
        self.requests[request][1](self, result)

class FakeFile:
    def load_contents(self, cancellable): return True, b'file', None

class StartupClipboardTests(unittest.TestCase):
    def setUp(self):
        self.glib = FakeGLib()
        self.removed_providers = []
        gtk = SimpleNamespace(StyleContext=SimpleNamespace(
            remove_provider_for_display=lambda display, provider: self.removed_providers.append((display, provider))))
        scope = {'GLib': self.glib, 'Gio': SimpleNamespace(Cancellable=Cancellable), 'Gtk': gtk}
        exec(compile(ast.Module(body=CONSTANTS + METHODS, type_ignores=[]), '<clipboard>', 'exec'), scope)
        class FakeWindow:
            def __init__(self):
                self.active = False
                self.base = None
                self.clip = FakeClip()
                self.load_serial = 0
                self.startup_clipboard_pending = False
                self.startup_clipboard_attempts = 0
                self.startup_clipboard_source = 0
                self.startup_clipboard_handler = 0
                self.startup_clipboard_cancellable = None
                self.handlers = {}
                self.next_handler = 0
                self.notifications = []
                self.loaded = []
                self.display = object()
                self.palette_css = object()
            def get_display(self): return self.display
            def connect(self, signal, handler):
                assert signal == 'notify::is-active'
                self.next_handler += 1
                self.handlers[self.next_handler] = handler
                return self.next_handler
            def disconnect(self, handler): del self.handlers[handler]
            def is_active(self): return self.active
            def focus(self, active=True):
                self.active = active
                for h in list(self.handlers.values()): h(self, None)
            def load_bytes(self, data): self.loaded.append(data); self.base = data
            def notify(self, text): self.notifications.append(text)
        for name in NAMES: setattr(FakeWindow, name, scope[name])
        self.w = FakeWindow()
    def start_focused(self):
        self.w.arm_startup_clipboard()
        self.w.focus()
        self.glib.step()
    def assert_stopped(self):
        self.assertFalse(self.w.startup_clipboard_pending)
        self.assertFalse(self.w.handlers)
        self.assertFalse(self.glib.sources)
    def test_wait_for_focus_then_import(self):
        self.w.arm_startup_clipboard()
        self.assertFalse(self.w.clip.requests)
        self.assertFalse(self.glib.sources)
        self.w.focus()
        self.assertFalse(self.w.clip.requests)
        self.glib.step()
        self.w.clip.deliver(b'screenshot')
        self.assertEqual(self.w.loaded, [b'screenshot'])
        self.assert_stopped()
        self.w.focus(False); self.w.focus()
        self.assertFalse(self.glib.sources)
        self.assertEqual(len(self.w.clip.requests), 1)
    def test_already_active_when_armed(self):
        self.w.focus()
        self.w.arm_startup_clipboard()
        self.glib.step()
        self.w.clip.deliver(b'first')
        self.assertEqual(self.w.loaded, [b'first'])
        self.assert_stopped()
    def test_offer_arrives_late(self):
        self.start_focused()
        self.w.clip.deliver(self.glib.Error('clipboard not ready'))
        self.assertEqual(next(iter(self.glib.sources.values()))[0], 200)
        self.glib.step()
        self.w.clip.deliver(None)
        self.glib.step()
        self.w.clip.deliver(b'late screenshot')
        self.assertEqual(self.w.loaded, [b'late screenshot'])
        self.assertFalse(self.w.notifications)
        self.assert_stopped()
    def test_text_or_empty_clipboard_stops_after_six_attempts(self):
        self.start_focused()
        for i in range(6):
            self.w.clip.deliver(None)
            if i < 5: self.glib.step()
        self.assertEqual(len(self.w.clip.requests), 6)
        self.assertFalse(self.w.loaded)
        self.assertFalse(self.w.notifications)
        self.assert_stopped()
    def test_manual_paste_wins_over_pending_read(self):
        self.start_focused()
        cancelled = self.w.clip.requests[0][0]
        self.w.paste()
        self.assertTrue(cancelled.cancelled)
        self.w.clip.deliver(b'new', 1)
        self.w.clip.deliver(b'old', 0)
        self.assertEqual(self.w.loaded, [b'new'])
        self.assert_stopped()
    def test_manual_paste_cancels_scheduled_retry(self):
        self.start_focused()
        self.w.clip.deliver(None)
        self.w.paste()
        self.w.clip.deliver(b'manual')
        self.assertEqual(self.w.loaded, [b'manual'])
        self.assert_stopped()
    def test_file_open_wins(self):
        self.start_focused()
        self.assertTrue(self.w.load_file(FakeFile()))
        self.w.clip.deliver(b'old')
        self.assertEqual(self.w.loaded, [b'file'])
        self.assert_stopped()
    def test_focus_loss_cancels_pending_read(self):
        self.start_focused()
        self.w.focus(False)
        self.w.clip.deliver(b'old')
        self.w.focus()
        self.assertFalse(self.w.loaded)
        self.assert_stopped()
    def test_focus_loss_cancels_retry(self):
        self.start_focused()
        self.w.clip.deliver(None)
        self.w.focus(False)
        self.w.focus()
        self.assertFalse(self.w.loaded)
        self.assert_stopped()
    def test_close_cancels_pending_read(self):
        # Isolate the close method's startup cancellation from preference I/O.
        self.start_focused()
        class BadConfig:
            @property
            def parent(self): raise OSError()
        self.w.config = BadConfig()
        self.assertFalse(self.w.on_close())
        self.assertEqual(self.removed_providers, [(self.w.display, self.w.palette_css)])
        self.w.clip.deliver(b'old')
        self.assertFalse(self.w.loaded)
        self.assert_stopped()
    def test_manual_paste_failure_still_notifies(self):
        self.w.paste()
        self.w.clip.deliver(None)
        self.assertEqual(self.w.notifications, ['No readable image in clipboard'])
        self.assert_stopped()

if __name__ == '__main__': unittest.main()
