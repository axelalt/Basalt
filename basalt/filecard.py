import mimetypes

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("GdkPixbuf", "2.0")
gi.require_version("Pango", "1.0")

from gi.repository import Gdk, GdkPixbuf, GLib, Gtk, Pango


class FileCard(Gtk.Box):
    def __init__(self, item_id, path, kind, file_name):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.item_id = item_id
        self.canvas = None
        self.vx = 0.0
        self.vy = 0.0
        self.path = path
        self.kind = kind
        self.file_name = file_name
        self._drag_start_vx = 0.0
        self._drag_start_vy = 0.0
        self._moving = False
        self._connecting = False
        self._last_click_time = 0
        self.add_css_class("note-card")
        self.set_size_request(300, 240)

        self.header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.header.set_margin_start(12)
        self.header.set_margin_end(12)
        self.header.set_margin_top(8)
        self.header.append(Gtk.Label(label="⠿"))
        name_label = Gtk.Label(label=file_name)
        name_label.set_xalign(0)
        name_label.set_hexpand(True)
        name_label.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
        self.header.append(name_label)
        self.append(self.header)

        header_drag = Gtk.GestureDrag()
        header_drag.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        header_drag.connect("drag-begin", self._on_header_drag_begin)
        header_drag.connect("drag-update", self._on_header_drag)
        header_drag.connect("drag-end", self._on_header_drag_end)
        self.header.add_controller(header_drag)

        self.card_drag = Gtk.GestureDrag()
        self.card_drag.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        self.card_drag.connect("drag-begin", self._on_card_drag_begin)
        self.card_drag.connect("drag-update", self._on_card_drag)
        self.card_drag.connect("drag-end", self._on_card_drag_end)
        self._card_drag_added = False

        preview = self._load_preview(path) if kind == "image" else None
        if preview is not None:
            self.append(preview)
        else:
            self.append(self._icon_body(self._icon_name(file_name)))

        click = Gtk.GestureClick()
        click.connect("pressed", self._on_pressed)
        self.add_controller(click)

    def _icon_name(self, file_name):
        mime, _ = mimetypes.guess_type(file_name)
        major = mime.split("/")[0] if mime else "application"
        if major in {"audio", "video", "text", "image"}:
            return major + "-x-generic"
        return "application-x-generic"

    def _load_preview(self, path):
        try:
            pixbuf = GdkPixbuf.Pixbuf.new_from_file(str(path))
            w = pixbuf.get_width()
            h = pixbuf.get_height()
            scale = min(300 / w, 240 / h, 1.0)
            if scale < 1.0:
                pixbuf = pixbuf.scale_simple(
                    max(int(w * scale), 1),
                    max(int(h * scale), 1),
                    GdkPixbuf.InterpType.BILINEAR,
                )
            picture = Gtk.Picture.new_for_paintable(Gdk.Texture.new_for_pixbuf(pixbuf))
            picture.set_content_fit(Gtk.ContentFit.CONTAIN)
            picture.set_can_shrink(True)
            picture.set_margin_start(12)
            picture.set_margin_end(12)
            picture.set_margin_bottom(12)
            return picture
        except GLib.Error:
            return None

    def _icon_body(self, icon_name):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        box.set_vexpand(True)
        box.set_margin_top(24)
        box.set_margin_bottom(24)
        image = Gtk.Image.new_from_icon_name(icon_name)
        image.set_pixel_size(64)
        image.set_halign(Gtk.Align.CENTER)
        box.append(image)
        return box

    def _on_pressed(self, gesture, n_press, x, y):
        if self.canvas is not None and self.canvas.connect_mode:
            return
        now = GLib.get_monotonic_time()
        if now - self._last_click_time < 400000:
            self._last_click_time = 0
            uri = GLib.filename_to_uri(str(self.path))
            Gtk.show_uri(self.get_root(), uri, Gdk.CURRENT_TIME)
        else:
            self._last_click_time = now

    def set_connect_mode(self, active):
        if active and not self._card_drag_added:
            self.add_controller(self.card_drag)
            self._card_drag_added = True
        elif not active and self._card_drag_added:
            self.remove_controller(self.card_drag)
            self._card_drag_added = False
            self._connecting = False

    def _on_header_drag_begin(self, gesture, x, y):
        if self.canvas is None or self.canvas.connect_mode or self._moving:
            return
        self._drag_start_vx = self.vx
        self._drag_start_vy = self.vy
        self._moving = True
        gesture.set_state(Gtk.EventSequenceState.CLAIMED)

    def _on_header_drag(self, gesture, dx, dy):
        if not self._moving or self.canvas is None:
            return
        self.vx = round(self._drag_start_vx + dx)
        self.vy = round(self._drag_start_vy + dy)
        self.canvas.move_item(self)

    def _on_header_drag_end(self, gesture, velocity_x, velocity_y):
        self._moving = False

    def _on_card_drag_begin(self, gesture, x, y):
        if self.canvas is None or not self.canvas.connect_mode or self._connecting:
            return
        self._connecting = True
        self.canvas.begin_connection(self, x, y)
        gesture.set_state(Gtk.EventSequenceState.CLAIMED)

    def _on_card_drag(self, gesture, dx, dy):
        if self._connecting and self.canvas is not None:
            self.canvas.update_connection(dx, dy)

    def _on_card_drag_end(self, gesture, velocity_x, velocity_y):
        if self._connecting and self.canvas is not None:
            self.canvas.end_connection()
        self._connecting = False
