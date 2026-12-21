import sys
import uuid
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gdk, GLib, Gtk

from .canvas import Canvas
from .filecard import FileCard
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

DEFAULT_HINT = "Creează note sau adaugă fișiere, apoi salvează într-un folder local."
CONNECT_HINT = (
    "Mod legătură: trage de pe un card pe altul pentru a lega; "
    "trage din nou între aceeași pereche pentru a desface."
)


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

        add_note_button = Gtk.Button(label="Notă nouă")
        add_note_button.add_css_class("suggested-action")
        add_note_button.connect("clicked", lambda *_: self.add_note())
        add_file_button = Gtk.Button(label="Adaugă fișier…")
        add_file_button.connect("clicked", lambda *_: self.add_files())
        open_button = Gtk.Button(label="Deschide folder…")
        open_button.connect("clicked", lambda *_: self.choose_folder())
        save_button = Gtk.Button(label="Salvează")
        save_button.connect("clicked", lambda *_: self.save())
        self.connect_button = Gtk.ToggleButton(label="Legătură")
        self.connect_button.connect("toggled", self._on_connect_toggled)
        header.pack_end(self.connect_button)
        header.pack_end(save_button)
        header.pack_end(open_button)
        header.pack_end(add_file_button)
        header.pack_end(add_note_button)
        layout.append(header)

        self.canvas = Canvas()
        layout.append(self.canvas)

        bottom = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        bottom.add_css_class("status-bar")
        bottom.set_margin_start(12)
        bottom.set_margin_end(12)
        bottom.set_margin_top(6)
        bottom.set_margin_bottom(6)
        self.status_label = Gtk.Label(label=DEFAULT_HINT)
        self.status_label.set_xalign(0)
        bottom.append(self.status_label)
        layout.append(bottom)

        load_css()

    def _next_position(self):
        offset = (len(self.canvas.items) % 5) * 24
        return (
            self.canvas.origin_x + max((self.get_width() - 300) / 2, 0) + offset,
            self.canvas.origin_y + max((self.get_height() - 240) / 2, 0) + offset,
        )

    def add_note(self, item=None):
        if item is None:
            x, y = self._next_position()
            item = {
                "id": "note-" + uuid.uuid4().hex[:8],
                "x": x,
                "y": y,
                "title": "Notă nouă",
                "body": "",
            }
        note = NoteCard(item["id"], item["title"], item["body"])
        self.canvas.add_item(note, item["x"], item["y"])

    def add_files(self):
        if self.storage is None:
            self.choose_folder(after="files")
            return
        dialog = Gtk.FileDialog(title="Adaugă fișiere pe canvas")
        dialog.set_select_multiple(True)

        def done(fdialog, result):
            try:
                files = fdialog.open_multiple_finish(result)
            except GLib.Error:
                return
            if files is None:
                return
            for gfile in files:
                path = gfile.get_path()
                if path is not None:
                    self._add_file_card(self.storage.import_file(path))

        dialog.open_multiple(self, None, done)

    def _add_file_card(self, item):
        x, y = self._next_position()
        path = self.storage.folder / "files" / item["file"]
        card = FileCard(item["id"], path, item["kind"], item["file"])
        self.canvas.add_item(card, x, y)

    def _on_connect_toggled(self, button):
        active = button.get_active()
        self.canvas.set_connect_mode(active)
        self.status_label.set_label(CONNECT_HINT if active else DEFAULT_HINT)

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
                elif after == "files":
                    self.add_files()

        dialog.select_folder(self, None, done)

    def open_folder(self, path):
        self.storage = ProjectStorage(path)
        self.canvas.clear()
        data = self.storage.load()
        for item in data["notes"]:
            self.add_note(item)
        for item in data["files"]:
            self._add_file_card(item)
        self.canvas.edges = data["edges"]
        self.canvas.edges_area.queue_draw()
        self.subtitle.set_subtitle(str(path))
        self.status_label.set_label(
            f"Folder: {path} — {len(self.canvas.items)} elemente"
        )

    def save(self):
        if self.storage is None:
            self.choose_folder(after="save")
            return
        notes = []
        files = []
        for item in self.canvas.items.values():
            if isinstance(item, NoteCard):
                notes.append(
                    {
                        "id": item.item_id,
                        "x": item.vx,
                        "y": item.vy,
                        "title": item.title_entry.get_text().strip() or "Fără titlu",
                        "body": item.get_body(),
                    }
                )
            else:
                files.append(
                    {
                        "id": item.item_id,
                        "file": item.file_name,
                        "kind": item.kind,
                        "x": item.vx,
                        "y": item.vy,
                    }
                )
        self.storage.save(notes, files, self.canvas.edges)
        self.status_label.set_label(
            f"Salvat în {self.storage.folder} — {len(self.canvas.items)} elemente"
        )


class BasaltApp(Adw.Application):
    def __init__(self):
        super().__init__(application_id="app.axelalt.Basalt")

    def do_activate(self):
        BasaltWindow(application=self).present()


def main():
    return BasaltApp().run(sys.argv)
