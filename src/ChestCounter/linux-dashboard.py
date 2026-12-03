"""Desktop host for the existing loopback dashboard."""
import json
import sys
from urllib.parse import urlsplit

try:
    import gi

    gi.require_version("Gtk", "3.0")
    gi.require_version("WebKit2", "4.1")
    from gi.repository import Gio, GLib, Gtk, WebKit2
except (ImportError, ValueError) as error:
    print(f"Install the WebKitGTK 4.1 bindings to open the dashboard ({error}).", flush=True)
    sys.exit(1)


def main():
    if not Gtk.init_check()[0]:
        print("Cannot open a graphical display for the dashboard.", flush=True)
        return 1

    request = sys.stdin.readline()
    if not request:
        return 0

    config = json.loads(request)
    origin = urlsplit(config["url"]).netloc
    window = Gtk.Window(title=config["title"])
    window.set_default_size(1180, 860)
    window.set_icon_name("applications-games")
    context = WebKit2.WebContext.new_ephemeral()
    view = WebKit2.WebView.new_with_context(context)
    window.add(view)

    def navigation(_view, decision, kind):
        if kind not in (WebKit2.PolicyDecisionType.NAVIGATION_ACTION,
                        WebKit2.PolicyDecisionType.NEW_WINDOW_ACTION):
            return False
        uri = decision.get_navigation_action().get_request().get_uri()
        destination = urlsplit(uri)
        if kind == WebKit2.PolicyDecisionType.NAVIGATION_ACTION:
            if destination.scheme == "http" and destination.netloc == origin:
                return False
            if uri == "about:blank":
                return False
        decision.ignore()
        if destination.scheme in ("http", "https"):
            try:
                Gio.AppInfo.launch_default_for_uri(uri, None)
            except GLib.Error:
                print("No application could open the link.", file=sys.stderr)
        return True

    def confirm_close(*_):
        dialog = Gtk.MessageDialog(
            transient_for=window, modal=True, message_type=Gtk.MessageType.QUESTION,
            buttons=Gtk.ButtonsType.YES_NO, text=config["closeQuestion"],
        )
        accepted = dialog.run() == Gtk.ResponseType.YES
        dialog.destroy()
        return not accepted

    def parent_closed(_source, _condition):
        Gtk.main_quit()
        return False

    view.connect("decide-policy", navigation)
    window.connect("delete-event", confirm_close)
    window.connect("destroy", lambda *_: Gtk.main_quit())
    GLib.io_add_watch(sys.stdin, GLib.PRIORITY_DEFAULT, GLib.IO_HUP | GLib.IO_ERR, parent_closed)
    view.load_uri(config["url"])
    window.show_all()
    print("ready", flush=True)
    Gtk.main()
    return 0


if __name__ == "__main__":
    sys.exit(main())
