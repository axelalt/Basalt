import gi

gi.require_version("Gtk", "4.0")

from gi.repository import Gtk


class Canvas(Gtk.Fixed):
    def __init__(self):
        super().__init__()
        self.set_hexpand(True)
        self.set_vexpand(True)
        self.origin_x = 0.0
        self.origin_y = 0.0
        self.notes = []
        pan = Gtk.GestureDrag()
        pan.connect("drag-update", self._on_pan)
        self.add_controller(pan)

    def add_note(self, note, vx, vy):
        note.canvas = self
        note.vx = vx
        note.vy = vy
        self.notes.append(note)
        self.put(note, vx - self.origin_x, vy - self.origin_y)

    def clear(self):
        for note in list(self.notes):
            self.remove(note)
        self.notes.clear()
        self.origin_x = 0.0
        self.origin_y = 0.0

    def move_note(self, note):
        self.move(note, note.vx - self.origin_x, note.vy - self.origin_y)

    def _on_pan(self, gesture, dx, dy):
        self.origin_x -= dx
        self.origin_y -= dy
        for note in self.notes:
            self.move_note(note)
