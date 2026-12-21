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

        preview = self._load_preview(path) if kind == "image" else None
        if preview is not None:
            self.append(preview)
        else:
            self.append(self._icon_body(self._icon_name(file_name)))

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
            picture.set_can_target(True)
            picture.set_margin_start(12)
            picture.set_margin_end(12)
            picture.set_margin_bottom(12)
            click = Gtk.GestureClick()
            click.set_button(Gdk.BUTTON_PRIMARY)
            click.connect("pressed", self._on_preview_pressed)
            click.connect("released", self._on_preview_released, path)
            picture.add_controller(click)
            return picture
        except GLib.Error:
            return None

    def _on_preview_pressed(self, gesture, n_press, x, y):
        gesture.set_state(Gtk.EventSequenceState.CLAIMED)

    def _on_preview_released(self, gesture, n_press, x, y, path):
        self._open_path(path)

    def _open_path(self, path):
        root = self.get_root()
        if root is not None:
            Gtk.show_uri(root, GLib.filename_to_uri(str(path)), Gdk.CURRENT_TIME)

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
