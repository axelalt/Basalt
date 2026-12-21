import sys
import uuid
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gdk, GLib, Gtk

from .canvas import Canvas
from .note import NoteCard
from .storage import ProjectStorage

STYLE = b"""
.note-card {
  background-color: @card_bg_color;
  border: 1px solid alpha(@card_fg_color, 0.18);
  border-radius: 12px;
  box-shadow: 0 1px 4px alpha(@card_fg_color, 0.12);
}
.note-title.entry,
.note-title.entry:focus {
  background-color: transparent;
  border: none;
  box-shadow: none;
  font-weight: 700;
}
.note-body.textview,
.note-body.textview text {
  background-color: transparent;
}
.status-bar label {
  color: alpha(@window_fg_color, 0.6);
}
"""


def load_css():
    provider = Gtk.CssProvider()
    provider.load_from_data(STYLE)
    Gtk.StyleContext.add_provider_for_display(
        Gdk.Display.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
    )


class BasaltWindow(Adw.ApplicationWindow):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.set_title("Basalt")
        self.set_default_size(1100, 720)
        self.storage = None

        layout = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.set_content(layout)

        header = Adw.HeaderBar()
        title = Adw.WindowTitle(title="Basalt", subtitle="Niciun folder deschis")
        header.set_title_widget(title)
        self.subtitle = title

        add_button = Gtk.Button(label="Notă nouă")
        add_button.add_css_class("suggested-action")
        add_button.connect("clicked", lambda *_: self.add_note())
        open_button = Gtk.Button(label="Deschide folder…")
        open_button.connect("clicked", lambda *_: self.choose_folder())
        save_button = Gtk.Button(label="Salvează")
        save_button.connect("clicked", lambda *_: self.save())
        header.pack_end(save_button)
        header.pack_end(open_button)
        header.pack_end(add_button)
        layout.append(header)

        self.canvas = Canvas()
        layout.append(self.canvas)

        bottom = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        bottom.add_css_class("status-bar")
        bottom.set_margin_start(12)
        bottom.set_margin_end(12)
        bottom.set_margin_top(6)
        bottom.set_margin_bottom(6)
        self.status_label = Gtk.Label(
            label="Creează note pe canvas și salvează-le într-un folder local."
        )
        self.status_label.set_xalign(0)
        bottom.append(self.status_label)
        layout.append(bottom)

        load_css()

    def add_note(self, item=None):
        if item is None:
            item = {
                "id": "note-" + uuid.uuid4().hex[:8],
                "x": self.canvas.origin_x + max((self.get_width() - 300) / 2, 0),
                "y": self.canvas.origin_y + max((self.get_height() - 240) / 2, 0),
                "title": "Notă nouă",
                "body": "",
            }
        note = NoteCard(item["id"], item["title"], item["body"])
        self.canvas.add_note(note, item["x"], item["y"])

    def choose_folder(self, after=None):
        dialog = Gtk.FileDialog(title="Alege folderul de proiect")
        dialog.set_modal(True)

        def done(fdialog, result):
            try:
                folder = fdialog.select_folder_finish(result)
            except GLib.Error:
                return
            if folder is not None and folder.get_path() is not None:
                self.open_folder(Path(folder.get_path()))
                if after == "save":
                    self.save()

        dialog.select_folder(self, None, done)

    def open_folder(self, path):
        self.storage = ProjectStorage(path)
        self.canvas.clear()
        for item in self.storage.load():
            self.add_note(item)
        self.subtitle.set_subtitle(str(path))
        self.status_label.set_label(
            f"Folder: {path} — {len(self.canvas.notes)} note"
        )

    def save(self):
        if self.storage is None:
            self.choose_folder(after="save")
            return
        notes = []
        for note in self.canvas.notes:
            notes.append(
                {
                    "id": note.note_id,
                    "x": note.vx,
                    "y": note.vy,
                    "title": note.title_entry.get_text().strip() or "Fără titlu",
                    "body": note.get_body(),
                }
            )
        self.storage.save(notes)
        self.status_label.set_label(
            f"Salvat în {self.storage.folder} — {len(notes)} note"
        )


class BasaltApp(Adw.Application):
    def __init__(self):
        super().__init__(application_id="app.axelalt.Basalt")

    def do_activate(self):
        BasaltWindow(application=self).present()


def main():
    return BasaltApp().run(sys.argv)
