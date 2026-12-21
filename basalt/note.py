import gi

gi.require_version("Gtk", "4.0")

from gi.repository import Gtk


class NoteCard(Gtk.Box):
    def __init__(self, item_id, title, body):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.item_id = item_id
        self.canvas = None
        self.vx = 0.0
        self.vy = 0.0
        self._drag_start_vx = 0.0
        self._drag_start_vy = 0.0
        self.add_css_class("note-card")
        self.set_size_request(300, 240)

        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        header.set_margin_start(12)
        header.set_margin_end(6)
        header.set_margin_top(8)
        header.append(Gtk.Label(label="⠿"))
        self.title_entry = Gtk.Entry()
        self.title_entry.set_text(title)
        self.title_entry.set_hexpand(True)
        self.title_entry.add_css_class("note-title")
        header.append(self.title_entry)
        self.append(header)

        drag = Gtk.GestureDrag()
        drag.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        drag.connect("drag-begin", self._on_drag_begin)
        drag.connect("drag-update", self._on_drag)
        header.add_controller(drag)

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

    def _on_drag_begin(self, gesture, x, y):
        if self.canvas is not None and self.canvas.connect_mode:
            return
        self._drag_start_vx = self.vx
        self._drag_start_vy = self.vy
        gesture.set_state(Gtk.EventSequenceState.CLAIMED)

    def _on_drag(self, gesture, dx, dy):
        if self.canvas is not None and self.canvas.connect_mode:
            return
        self.vx = self._drag_start_vx + dx
        self.vy = self._drag_start_vy + dy
        if self.canvas is not None:
            self.canvas.move_item(self)

    def get_body(self):
        buf = self.text_view.get_buffer()
        return buf.get_text(buf.get_start_iter(), buf.get_end_iter(), True)
