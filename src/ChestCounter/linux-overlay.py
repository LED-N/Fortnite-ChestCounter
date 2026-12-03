"""GTK 3 desktop window for the Linux build. Reads display state from stdin."""
import json
import os
import sys

try:
    import cairo
    import gi

    layer_shell = None
    if os.environ.get("WAYLAND_DISPLAY") and os.environ.get("GDK_BACKEND") != "x11":
        try:
            gi.require_version("GtkLayerShell", "0.1")
            from gi.repository import GtkLayerShell as layer_shell
        except (ImportError, ValueError):
            print("Install GTK Layer Shell for an overlay above fullscreen Wayland windows.", file=sys.stderr)

    os.environ["GDK_BACKEND"] = "wayland" if layer_shell else "x11"
    gi.require_version("Gtk", "3.0")
    gi.require_version("Gdk", "3.0")
    gi.require_version("PangoCairo", "1.0")
    gi.require_foreign("cairo")
    from gi.repository import Gdk, GdkPixbuf, GLib, Gtk, Pango, PangoCairo
except (ImportError, ValueError) as error:
    print(f"Install GTK 3, PyGObject and Pycairo ({error}).", flush=True)
    sys.exit(1)


class Overlay(Gtk.Window):
    def __init__(self, layer_shell):
        super().__init__(title="ChestCounter Overlay")
        self.layer_shell = layer_shell
        self.state = {}
        self.drag_origin = None
        self.layouts = []
        self.chest = None
        self.canvas = Gtk.DrawingArea()
        self.add(self.canvas)
        self.canvas.show()
        self.set_decorated(False)
        self.set_resizable(False)
        self.set_accept_focus(False)
        self.set_focus_on_map(False)
        if not layer_shell:
            self.set_keep_above(True)
            self.set_skip_taskbar_hint(True)
            self.set_skip_pager_hint(True)
            self.set_type_hint(Gdk.WindowTypeHint.UTILITY)
        self.set_app_paintable(True)
        screen = self.get_screen()
        visual = screen.get_rgba_visual()
        if visual:
            self.set_visual(visual)

        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK | Gdk.EventMask.POINTER_MOTION_MASK)
        self.canvas.connect("draw", self.draw_overlay)
        self.connect("button-press-event", self.start_drag)
        self.connect("button-release-event", self.end_drag)
        self.connect("motion-notify-event", self.drag)
        self.connect("delete-event", Gtk.main_quit)
        x, y = map(int, sys.argv[1:])
        display = self.get_display()
        monitor = display.get_monitor_at_point(x, y)
        area = monitor.get_geometry() if layer_shell else monitor.get_workarea()
        if not (area.x <= x < area.x + area.width and area.y <= y < area.y + area.height):
            monitor = display.get_primary_monitor() or display.get_monitor(0)
            area = monitor.get_geometry() if layer_shell else monitor.get_workarea()
            x, y = area.x + max(0, area.width - 300), area.y + 95

        self.monitor_area = area
        if layer_shell:
            layer_shell.init_for_window(self)
            layer_shell.set_namespace(self, "chestcounter-overlay")
            layer_shell.set_layer(self, layer_shell.Layer.OVERLAY)
            layer_shell.set_exclusive_zone(self, -1)
            layer_shell.set_keyboard_mode(self, layer_shell.KeyboardMode.NONE)
            layer_shell.set_monitor(self, monitor)
            layer_shell.set_anchor(self, layer_shell.Edge.TOP, True)
            layer_shell.set_anchor(self, layer_shell.Edge.LEFT, True)

        self.place(x, y)
        self.realize()

    def place(self, x, y):
        if not self.layer_shell:
            self.move(x, y)
            return

        area = self.monitor_area
        width, height = self.canvas.get_size_request()
        left = min(max(0, x - area.x), max(0, area.width - max(1, width)))
        top = min(max(0, y - area.y), max(0, area.height - max(1, height)))
        self.layer_shell.set_margin(self, self.layer_shell.Edge.LEFT, left)
        self.layer_shell.set_margin(self, self.layer_shell.Edge.TOP, top)
        self.position = (area.x + left, area.y + top)

    def apply(self, state):
        self.state = state
        if state["view"] is not None:
            self.layout_overlay()
            if self.layer_shell:
                self.place(*self.position)
        # GDK's Python binding requires a region even when restoring input.
        if state["locked"]:
            region = cairo.Region()
        else:
            width, height = self.canvas.get_size_request()
            region = cairo.Region(cairo.RectangleInt(0, 0, max(1, width), max(1, height)))
        self.input_shape_combine_region(region)
        self.set_visible(state["visible"] and state["view"] is not None)
        self.canvas.queue_draw()

    def start_drag(self, _, event):
        if event.button == 1 and not self.state["locked"]:
            if self.layer_shell:
                self.drag_origin = (event.x, event.y)
            else:
                x, y = self.get_position()
                self.drag_origin = (x - event.x_root, y - event.y_root)
            return True
        return False

    def drag(self, _, event):
        if self.drag_origin is not None and event.state & Gdk.ModifierType.BUTTON1_MASK:
            x, y = self.drag_origin
            if self.layer_shell:
                left, top = self.position
                self.place(round(left + event.x - x), round(top + event.y - y))
            else:
                self.place(round(x + event.x_root), round(y + event.y_root))

    def end_drag(self, _, event):
        if event.button == 1 and self.drag_origin is not None:
            x, y = self.drag_origin
            self.drag_origin = None
            if self.layer_shell:
                x, y = self.position
            else:
                x, y = round(x + event.x_root), round(y + event.y_root)
                self.place(x, y)
            print(f"moved {x} {y}", flush=True)

    def layout_overlay(self):
        state = self.state
        view = state["view"]
        scale = state["size"] / 100
        self.layouts = []
        hud = state["style"] == "hud"
        gold = (1, 0.82, 0.25)
        white = (1, 1, 1)

        def text(value, size, color, font="Sans Bold", outline=2.7):
            layout = self.canvas.create_pango_layout(value)
            desc = Pango.FontDescription.from_string(font)
            desc.set_absolute_size(size * Pango.SCALE)
            layout.set_font_description(desc)
            width, height = layout.get_pixel_size()
            return (layout, width, height, color, outline)

        if state["style"] == "classic":
            rows = [(f'{state["header"]}  {view["Total"]}', 33, gold)]
            if view["CurrentLive"]:
                rows.append((f'{view["CurrentCaption"]}   {view["Current"]}', 17, (1, 0.33, 0.29)))
            for row in view["Rows"]:
                detail = f'   ·   {row["Detail"]}' if row["Detail"] else ""
                rows.append((f'{row["Label"]}   {row["Value"]}{detail}', 17, gold if row["Treasure"] else white))
            self.layouts = [[text(value, size, color)] for value, size, color in rows]
        else:
            if self.chest is None:
                loader = GdkPixbuf.PixbufLoader.new_with_type("svg")
                loader.write(state["chestSvg"].encode("utf-8"))
                loader.close()
                self.chest = loader.get_pixbuf()
            font = "Sans Condensed Bold Italic"
            live = view["CurrentLive"] and view["Current"] not in (None, "…")
            self.layouts.append([text(view["Total"], 40, gold if live else white, font, 5)])
            labels = [(state["lastLabel"], view["Last"] or "—"), (state["sessionLabel"], view["Session"])]
            if view["Squad"] is not None:
                labels.append((state["squadLabel"], view["Squad"]))
            for label, value in labels:
                self.layouts.append([
                    text(f"{label}  •  ", 18, (1, 0.91, 0.65), font, 3),
                    text(value, 18, white, font, 3),
                ])
            self.layouts.append([text(f'★  {view["Treasures"]}', 18, (214 / 255, 190 / 255, 1), font, 3)])

        self.width = max(125, max(sum(item[1] for item in row) for row in self.layouts)) + 24
        if hud:
            header_width = self.layouts[0][0][1] + 38 + (18 if view["CurrentLive"] else 0)
            self.width = max(self.width, header_width + 24)
        self.height = sum(max(item[2] for item in row) for row in self.layouts) + 16
        self.canvas.set_size_request(round(self.width * scale), round(self.height * scale))

    def draw_overlay(self, _, cr):
        state = self.state
        cr.set_operator(cairo.OPERATOR_CLEAR)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        if not self.layouts:
            return True

        scale = state["size"] / 100
        cr.scale(scale, scale)
        cr.push_group()
        if state["style"] == "classic" or not state["locked"]:
            cr.set_source_rgba(0.05, 0.06, 0.09, 0.85)
            cr.rectangle(0, 0, self.width, self.height)
            cr.fill()

        y = 8
        for index, row in enumerate(self.layouts):
            line_height = max(item[2] for item in row)
            x = 12 if state["style"] == "classic" else self.width - 12 - sum(item[1] for item in row)
            if index == 0 and state["style"] == "hud":
                chest_x = x - 38
                Gdk.cairo_set_source_pixbuf(cr, self.chest, chest_x, y + (line_height - 26) / 2)
                cr.paint()
                if state["view"]["CurrentLive"]:
                    cr.arc(chest_x - 9, y + line_height / 2, 5, 0, 6.28319)
                    cr.set_source_rgb(1, 0.23, 0.19)
                    cr.fill_preserve()
                    cr.set_source_rgb(0.04, 0.06, 0.09)
                    cr.set_line_width(2)
                    cr.stroke()
            for layout, width, _, color, outline in row:
                cr.move_to(x, y)
                PangoCairo.layout_path(cr, layout)
                cr.set_source_rgb(0.04, 0.06, 0.09)
                cr.set_line_width(outline)
                cr.set_line_join(cairo.LINE_JOIN_ROUND)
                cr.stroke_preserve()
                cr.set_source_rgb(*color)
                cr.fill()
                x += width
            y += line_height
        cr.pop_group_to_source()
        cr.paint_with_alpha(state["opacity"] / 100)
        return True


def main():
    initialized = Gtk.init_check()[0]
    if layer_shell and (not initialized or not layer_shell.is_supported()):
        print("Wayland layer shell is unavailable. Trying the X11 overlay.", file=sys.stderr)
        os.environ["GDK_BACKEND"] = "x11"
        os.execv(sys.executable, [sys.executable, *sys.argv])

    if not initialized:
        print("Cannot open an overlay display. Start ChestCounter in a graphical desktop session.", flush=True)
        return 1

    initial = sys.stdin.readline()
    if not initial:
        return 0

    window = Overlay(layer_shell)
    window.apply(json.loads(initial))
    print("Using the Wayland overlay layer." if layer_shell else "Using the X11 overlay.", file=sys.stderr)
    print("ready", flush=True)

    # Read every complete message in the pipe. A buffered readline() could
    # hold a second message after GLib has stopped seeing the pipe as readable.
    pending = b""

    def read_state(_source, _condition):
        nonlocal pending
        chunk = os.read(sys.stdin.fileno(), 65536)
        if not chunk:
            Gtk.main_quit()
            return False
        messages = (pending + chunk).split(b"\n")
        pending = messages.pop()
        if messages:
            window.apply(json.loads(messages[-1]))
        return True

    GLib.io_add_watch(sys.stdin, GLib.PRIORITY_DEFAULT, GLib.IO_IN | GLib.IO_HUP, read_state)
    Gtk.main()
    return 0


if __name__ == "__main__":
    sys.exit(main())
