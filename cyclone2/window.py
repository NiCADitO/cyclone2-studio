"""The desktop window: a GTK window showing the interface in a web view."""

from __future__ import annotations

import os
import signal

# Some graphics drivers (NVIDIA in particular) show a blank page with
# WebKit's default renderer; this switch avoids that and costs nothing here.
os.environ.setdefault("WEBKIT_DISABLE_DMABUF_RENDERER", "1")

import gi  # noqa: E402

gi.require_version("Gtk", "3.0")
gi.require_version("WebKit2", "4.1")
from gi.repository import Gio, GLib, Gtk, WebKit2  # noqa: E402

APP_ID = "io.github.cyclone2_studio"
TITLE = "Cyclone 2 Studio"
ICON = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ui", "icon.svg")
SAVE_WITHIN_MS = 3000  # how long a closing window waits for its last change to be stored


class _App(Gtk.Application):
    """One window per login session: starting the app again raises the open one."""

    def __init__(self, start_backend):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.FLAGS_NONE)
        self._start_backend = start_backend
        self._stop_backend = None
        self._url = ""
        self._window = None
        self._closing = False
        self.failure = ""

    def do_startup(self):
        Gtk.Application.do_startup(self)
        try:
            self._url, self._stop_backend = self._start_backend()
        except OSError as error:
            self.failure = f"cannot start the local service: {error}"
            self.quit()

    def do_activate(self):
        if self.failure:
            return
        if self._window is None:
            self._window = self._build_window()
        self._closing = False  # started again while the window was closing: keep it after all
        self._window.present()

    def do_shutdown(self):
        if self._stop_backend is not None:
            self._stop_backend()
        Gtk.Application.do_shutdown(self)

    def _build_window(self):
        window = Gtk.ApplicationWindow(application=self, title=TITLE)
        window.set_default_size(1240, 820)
        window.set_wmclass("cyclone2-studio", "cyclone2-studio")
        if os.path.exists(ICON):
            try:
                window.set_icon_from_file(ICON)
            except GLib.Error:
                pass

        debug = bool(os.environ.get("CYCLONE2_DEBUG"))
        view = WebKit2.WebView()
        # Below 1050 px the pages fall back to one column, and the Buttons page has no room for its tiles beside the picture.
        # Set on the page, not on the window: on Wayland the window's size includes its title bar and shadow.
        view.set_size_request(1060, 600)
        settings = view.get_settings()
        settings.set_enable_developer_extras(debug)
        settings.set_enable_back_forward_navigation_gestures(False)
        # the page is an app, not a document: no right-click "Back / Reload" menu
        view.connect("context-menu", lambda *_args: not debug)
        view.connect("decide-policy", self._keep_to_app)
        view.load_uri(self._url)

        snapshot = os.environ.get("CYCLONE2_SNAPSHOT")
        if snapshot:  # self-test: save a picture of the page, then quit
            GLib.timeout_add(3500, self._save_snapshot, view, snapshot)

        window.connect("delete-event", self._save_first, view)
        window.add(view)
        window.show_all()
        return window

    def _save_first(self, window, _event, view):
        """The window is closed: hide it at once, and end the app when the page has sent its last change."""
        self._closing = True
        window.hide()

        def finish(*_args):
            if self._closing:
                self._closing = False
                window.destroy()
            return False

        GLib.timeout_add(SAVE_WITHIN_MS, finish)
        view.call_async_javascript_function("await window.cyclone2SaveNow()", -1, None, None, None, None, finish)
        return True

    def end(self):
        """Asked to stop from outside (`kill`, logging out, a closed terminal): end as if the window was closed."""
        if self._window is not None:
            self._window.close()
        else:
            self.quit()
        return False

    def _keep_to_app(self, _view, decision, kind):
        """Only the app's own pages load in the window."""
        if kind == WebKit2.PolicyDecisionType.NAVIGATION_ACTION:
            uri = decision.get_navigation_action().get_request().get_uri() or ""
            if not uri.startswith(self._url):
                decision.ignore()
                return True
        return False

    def _save_snapshot(self, view, path):
        def finished(source, result):
            try:
                source.get_snapshot_finish(result).write_to_png(path)
            finally:
                self.quit()

        view.get_snapshot(WebKit2.SnapshotRegion.VISIBLE, WebKit2.SnapshotOptions.NONE, None, finished)
        return False


def run_window(start_backend) -> str:
    """Run the app until its window closes. `start_backend()` returns (url, stop).

    Returns an error message, or '' if all went well.
    """
    GLib.set_prgname("cyclone2-studio")
    GLib.set_application_name(TITLE)
    app = _App(start_backend)
    for number in (signal.SIGTERM, signal.SIGHUP):
        if signal.getsignal(number) != signal.SIG_IGN:  # as nohup leaves the second one
            GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, number, app.end)
    app.run([])
    return app.failure
