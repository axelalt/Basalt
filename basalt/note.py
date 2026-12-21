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
        self._moving = False
        self._connecting = False
        self.add_css_class("note-card")
        self.set_size_request(300, 240)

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

    def get_body(self):
        buf = self.text_view.get_buffer()
        return buf.get_text(buf.get_start_iter(), buf.get_end_iter(), True)
