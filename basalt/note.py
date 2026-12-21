import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("GdkPixbuf", "2.0")

from gi.repository import Gdk, GdkPixbuf, GLib, Gtk

from .color import hex_to_rgba, rgba_to_hex


class NoteCard(Gtk.Box):
    def __init__(self, item_id, title, body, color=None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.item_id = item_id
        self.canvas = None
        self.window = None
        self.vx = 0.0
        self.vy = 0.0
        self.color = None
        self.color_rgba = None
        self.attachments = []
        self.pinned = False
        self.background_css = ""
        self.add_css_class("note-card")
        self.add_css_class(f"note-{item_id}")
        self.set_size_request(300, 240)

        self._css_provider = Gtk.CssProvider()
        display = Gdk.Display.get_default()
        if display is not None:
            Gtk.StyleContext.add_provider_for_display(
                display,
                self._css_provider,
                Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1,
            )

        self.header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.header.add_css_class("note-header")
        self.header.set_margin_start(12)
        self.header.set_margin_end(6)
        self.header.set_margin_top(8)
        self.header.append(Gtk.Label(label="⠿"))
        self.title_entry = Gtk.Entry()
        self.title_entry.set_text(title)
        self.title_entry.set_hexpand(True)
        self.title_entry.add_css_class("note-title")
        self.header.append(self.title_entry)
        self.selected_label = Gtk.Label(label="▶")
        self.selected_label.set_tooltip_text("Nota deschisă")
        self.selected_label.set_visible(False)
        self.header.append(self.selected_label)
        self.pin_label = Gtk.Label(label="📌")
        self.pin_label.set_tooltip_text("Nota fixată")
        self.pin_label.set_visible(False)
        self.header.append(self.pin_label)
        self.color_button = Gtk.Button(label="●")
        self.color_button.set_tooltip_text("Culoarea notei")
        self.color_button.add_css_class("flat")
        self.color_button.connect("clicked", self._on_color_clicked)
        self.header.append(self.color_button)
        self.delete_button = Gtk.Button(label="×")
        self.delete_button.set_tooltip_text("Șterge nota")
        self.delete_button.add_css_class("flat")
        self.delete_button.connect("clicked", self._on_delete_clicked)
        self.header.append(self.delete_button)
        self.append(self.header)

        if color:
            self.set_color(hex_to_rgba(color))

        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_vexpand(True)
        scroll.set_margin_start(12)
        scroll.set_margin_end(12)
        scroll.set_margin_bottom(12)
        self.text_view = Gtk.TextView()
        self.text_view.add_css_class("note-body")
        self.text_view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self.text_view.get_buffer().set_text(body)
        scroll.set_child(self.text_view)
        self.append(scroll)

        self.attachments_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.attachments_box.set_margin_start(12)
        self.attachments_box.set_margin_end(12)
        self.attachments_box.set_margin_bottom(12)
        self.attachments_box.set_visible(False)
        self.append(self.attachments_box)

        self._loading = False
        self._last_title = self.title_entry.get_text()
        self._last_body = self.get_body()
        self.title_entry.connect("changed", self._on_text_changed)
        self.text_view.get_buffer().connect("changed", self._on_text_changed)

    def _on_text_changed(self, *args):
        if self._loading or self.window is None:
            return
        before = {
            "id": self.item_id,
            "title": self._last_title,
            "body": self._last_body,
        }
        self._last_title = self.title_entry.get_text()
        self._last_body = self.get_body()
        record_undo = getattr(self.window, "record_undo", None)
        if record_undo is not None:
            record_undo(note_before=before)

    def set_attachments(self, attachments):
        self.attachments = list(attachments)
        child = self.attachments_box.get_first_child()
        while child is not None:
            next_child = child.get_next_sibling()
            self.attachments_box.remove(child)
            child = next_child
        for attachment in self.attachments:
            widget = self._attachment_widget(attachment)
            if widget is not None:
                self.attachments_box.append(widget)
        self.attachments_box.set_visible(bool(self.attachments))

    def add_attachment(self, attachment):
        self.set_attachments(self.attachments + [attachment])

    def _attachment_widget(self, attachment):
        if self.window is None or self.window.storage is None:
            return None
        path = self.window.storage.folder / "files" / attachment["file"]
        if attachment.get("kind") == "image":
            picture = self._load_image(path)
            if picture is not None:
                click = Gtk.GestureClick()
                click.set_button(Gdk.BUTTON_PRIMARY)
                click.connect("released", self._on_image_clicked, path)
                picture.add_controller(click)
                return picture
        name = attachment.get("name") or attachment["file"]
        button = Gtk.LinkButton.new_with_label(GLib.filename_to_uri(str(path)), name)
        button.set_tooltip_text(str(path))
        return button

    def _on_image_clicked(self, gesture, n_press, x, y, path):
        self._open_path(path)

    def _open_path(self, path):
        root = self.get_root()
        if root is not None:
            Gtk.show_uri(root, GLib.filename_to_uri(str(path)), Gdk.CURRENT_TIME)

    def _load_image(self, path):
        try:
            pixbuf = GdkPixbuf.Pixbuf.new_from_file(str(path))
            w = pixbuf.get_width()
            h = pixbuf.get_height()
            scale = min(260 / w, 180 / h, 1.0)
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
            return picture
        except GLib.Error:
            return None

    def set_selected(self, selected):
        self.selected_label.set_visible(selected)
        if selected:
            self.add_css_class("note-selected")
        else:
            self.remove_css_class("note-selected")
        self._apply_background()

    def set_pinned(self, pinned):
        self.pinned = pinned
        self.pin_label.set_visible(pinned)
        if pinned:
            self.add_css_class("note-pinned")
        else:
            self.remove_css_class("note-pinned")

    def _apply_background(self):
        if self.selected_label.get_visible():
            body = f"background-color: {self.color};" if self.color_rgba is not None else ""
            self.background_css = (
                f".note-{self.item_id} {{ border: 2px solid @accent_color; {body} }}\n"
                f".note-{self.item_id} .note-header {{ background-color: @accent_color; color: @accent_fg_color; }}\n"
                f".note-{self.item_id} .note-header entry.note-title, "
                f".note-{self.item_id} .note-header label {{ color: @accent_fg_color; }}\n"
            )
        elif self.color_rgba is not None:
            self.background_css = f".note-{self.item_id} {{ background-color: {self.color}; }}"
        else:
            self.background_css = ""
        self._css_provider.load_from_data(self.background_css.encode())

    def set_color(self, rgba):
        self.color_rgba = rgba
        self.color = rgba_to_hex(rgba)
        self._apply_background()

    def _on_delete_clicked(self, button):
        if self.window is not None:
            self.window.delete_note(self)

    def _on_color_clicked(self, button):
        dialog = Gtk.ColorChooserDialog.new("Culoarea notei", self.get_root())
        dialog.set_modal(True)
        if self.color_rgba is not None:
            dialog.set_property("rgba", self.color_rgba)
        self._color_dialog = dialog

        def on_response(d, response_id):
            if response_id in (Gtk.ResponseType.OK, Gtk.ResponseType.ACCEPT):
                if self.window is not None:
                    record_undo = getattr(self.window, "record_undo", None)
                    if record_undo is not None:
                        record_undo()
                self.set_color(d.get_rgba())
            d.destroy()
            self._color_dialog = None

        dialog.connect("response", on_response)
        dialog.present()

    def get_body(self):
        buf = self.text_view.get_buffer()
        return buf.get_text(buf.get_start_iter(), buf.get_end_iter(), True)
