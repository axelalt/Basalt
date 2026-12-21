import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")

from gi.repository import Gdk, Gtk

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
        self.header.set_margin_start(12)
        self.header.set_margin_end(6)
        self.header.set_margin_top(8)
        self.header.append(Gtk.Label(label="⠿"))
        self.title_entry = Gtk.Entry()
        self.title_entry.set_text(title)
        self.title_entry.set_hexpand(True)
        self.title_entry.add_css_class("note-title")
        self.header.append(self.title_entry)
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

    def set_color(self, rgba):
        self.color_rgba = rgba
        self.color = rgba_to_hex(rgba)
        css = f".note-{self.item_id} {{ background-color: {self.color}; }}"
        self._css_provider.load_from_data(css.encode())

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
                self.set_color(d.get_rgba())
            d.destroy()
            self._color_dialog = None

        dialog.connect("response", on_response)
        dialog.present()

    def get_body(self):
        buf = self.text_view.get_buffer()
        return buf.get_text(buf.get_start_iter(), buf.get_end_iter(), True)
