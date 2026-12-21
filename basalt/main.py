import os
import sys
import uuid
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Gdk", "4.0")
gi.require_version("Pango", "1.0")

from gi.repository import Adw, Gdk, Gio, GLib, GObject, Gtk, Pango

try:
    import cairo  # noqa: F401

    gi.require_foreign("cairo")
except ImportError:
    print(
        "Basalt: integrarea pycairo lipseste (de ex. pachetul python3-gi-cairo); "
        "desenele si legaturile nu vor functiona."
    )

from .canvas import Canvas
from .color import hex_to_rgba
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
entry.note-title,
entry.note-title:focus {
  background-color: transparent;
  border: none;
  box-shadow: none;
  font-weight: 700;
}
textview.note-body,
textview.note-body text {
  background-color: transparent;
}
.status-bar label {
  color: alpha(@window_fg_color, 0.6);
}
"""

WIDTH_LABELS = ["Subțire", "Medie", "Groasă"]

DEFAULT_HINT = (
    "Desenează trăgând pe spațiul gol · navighează cu scroll sau butonul din mijloc "
    "· lasă fișiere direct pe canvas."
)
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


def default_project_folder():
    docs = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DOCUMENTS)
    base = Path(docs) if docs else Path.home()
    folder = base / "Basalt"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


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
        add_file_button = Gtk.Button(label="Fișier…")
        add_file_button.connect("clicked", lambda *_: self.add_files())
        open_button = Gtk.Button(label="Deschide…")
        open_button.connect("clicked", lambda *_: self.choose_folder())
        new_canvas_button = Gtk.Button(label="Nou canvas")
        new_canvas_button.set_tooltip_text(
            "Salvează canvasul curent și deschide unul gol într-un folder nou"
        )
        new_canvas_button.connect("clicked", lambda *_: self.new_canvas())
        save_button = Gtk.Button(label="Salvează")
        save_button.connect("clicked", lambda *_: self.save())
        self.connect_button = Gtk.ToggleButton(label="Legătură")
        self.connect_button.connect("toggled", self._on_connect_toggled)
        self.background_button = Gtk.Button(label="Fundal")
        self.background_button.set_tooltip_text("Fundal canvas")
        self.background_button.connect("clicked", self._on_background_clicked)
        header.pack_end(self.background_button)
        header.pack_end(self.connect_button)
        header.pack_end(save_button)
        header.pack_end(open_button)
        header.pack_end(add_file_button)
        header.pack_end(add_note_button)
        header.pack_end(new_canvas_button)
        layout.append(header)

        self.canvas = Canvas()
        layout.append(self.canvas)

        drop = Gtk.DropTarget.new(
            Gdk.FileList.__gtype__, Gdk.DragAction.COPY | Gdk.DragAction.MOVE
        )
        drop.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        drop.connect("drop", self._on_drop_files)
        self.canvas.add_controller(drop)

        uri_drop = Gtk.DropTarget.new(str, Gdk.DragAction.COPY | Gdk.DragAction.MOVE)
        uri_drop.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        uri_drop.connect("drop", self._on_drop_files)
        self.canvas.add_controller(uri_drop)

        bottom = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        bottom.add_css_class("status-bar")
        bottom.set_margin_start(12)
        bottom.set_margin_end(12)
        bottom.set_margin_top(6)
        bottom.set_margin_bottom(6)
        self.status_label = Gtk.Label(label=DEFAULT_HINT)
        self.status_label.set_xalign(0)
        self.status_label.set_hexpand(True)
        self.status_label.set_ellipsize(Pango.EllipsizeMode.END)
        self.status_label.set_max_width_chars(60)
        bottom.append(self.status_label)
        self.stroke_color_button = Gtk.Button(label="Culoare desen")
        self.stroke_color_button.set_tooltip_text("Culoarea desenului")
        self.stroke_color_button.add_css_class("flat")
        self.stroke_color_button.connect("clicked", self._on_stroke_color_clicked)
        bottom.append(self.stroke_color_button)
        self.edge_color_button = Gtk.Button(label="Culoare legătură")
        self.edge_color_button.set_tooltip_text("Culoarea legăturilor")
        self.edge_color_button.add_css_class("flat")
        self.edge_color_button.connect("clicked", self._on_edge_color_clicked)
        bottom.append(self.edge_color_button)
        self.stroke_width_button = Gtk.Button(label="Grosime desen: Medie")
        self.stroke_width_button.set_tooltip_text(
            "Ciclează grosimea desenului: Subțire, Medie, Groasă"
        )
        self.stroke_width_button.add_css_class("flat")
        self.stroke_width_button.connect("clicked", self._on_stroke_width_clicked)
        bottom.append(self.stroke_width_button)
        self.edge_width_button = Gtk.Button(label="Grosime legătură: Medie")
        self.edge_width_button.set_tooltip_text(
            "Ciclează grosimea legăturilor: Subțire, Medie, Groasă"
        )
        self.edge_width_button.add_css_class("flat")
        self.edge_width_button.connect("clicked", self._on_edge_width_clicked)
        bottom.append(self.edge_width_button)
        layout.append(bottom)

        load_css()

    def ensure_storage(self):
        if self.storage is None:
            if not self.canvas.items and not self.canvas.strokes:
                self.open_folder(default_project_folder())
            else:
                folder = default_project_folder()
                self.storage = ProjectStorage(folder)
                self.subtitle.set_subtitle(str(folder))
        return self.storage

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
        note = NoteCard(item["id"], item["title"], item["body"], item.get("color"))
        note.window = self
        note.set_attachments(item.get("attachments", []))
        self.canvas.add_item(note, item["x"], item["y"])

    def new_canvas(self, base_folder=None):
        if self.canvas.items or self.canvas.strokes or self.canvas.edges:
            self.save()
        base = Path(base_folder) if base_folder is not None else default_project_folder()
        base.mkdir(parents=True, exist_ok=True)
        folder = base / ("canvas-" + uuid.uuid4().hex[:8])
        folder.mkdir(parents=True, exist_ok=False)
        self.open_folder(folder)
        self.status_label.set_label(f"Canvas nou: {folder}")

    def delete_note(self, note):
        self.canvas.delete_item(note)
        if self.storage is not None:
            self.storage.delete_note(note.item_id)
        self.status_label.set_label("Notă ștearsă")

    def add_files(self):
        self.ensure_storage()
        dialog = Gtk.FileDialog(title="Adaugă fișiere pe canvas")

        def done(fdialog, result):
            try:
                files = fdialog.open_multiple_finish(result)
            except GLib.Error as error:
                self.status_label.set_label(
                    f"Eroare la deschiderea dialogului: {error.message}"
                )
                return
            if files is None:
                return
            x, y = self._next_position()
            count = 0
            for gfile in files:
                path = gfile.get_path()
                if path is not None:
                    self._add_file_card(self.storage.import_file(path), x, y)
                    x += 24
                    y += 24
                    count += 1
            self.status_label.set_label(f"Adăugate {count} fișiere pe canvas")

        dialog.open_multiple(self, None, done)

    def _add_file_card(self, item, x=None, y=None):
        if x is None or y is None:
            x, y = self._next_position()
        path = self.storage.folder / "files" / item["file"]
        card = FileCard(item["id"], path, item["kind"], item["file"])
        self.canvas.add_item(card, x, y)

    def _on_drop_files(self, target, value, x, y):
        if isinstance(value, GObject.Value):
            value = value.get_value()
        paths = []
        if isinstance(value, Gdk.FileList):
            model = value.get_files()
            for i in range(model.get_n_items()):
                path = model.get_item(i).get_path()
                if path:
                    paths.append(path)
        elif isinstance(value, str):
            for line in value.splitlines():
                line = line.strip()
                if not line or line.startswith("#") or line in ("copy", "cut", "link"):
                    continue
                if line.startswith("file://"):
                    path = Gio.File.new_for_uri(line).get_path()
                elif os.path.isabs(line):
                    path = line
                else:
                    path = Gio.File.new_for_uri(line).get_path()
                if path:
                    paths.append(path)
        else:
            try:
                for gfile in value:
                    path = gfile.get_path()
                    if path:
                        paths.append(path)
            except TypeError:
                pass
        if not paths:
            print("Basalt drop unsupported value:", type(value), repr(value)[:200])
            self.status_label.set_label("Drop nesuportat: nu am găsit fișiere locale.")
            return False
        self.ensure_storage()
        target = self.canvas.get_item_at(x, y)
        if isinstance(target, NoteCard):
            for path in paths:
                item = self.storage.import_file(path)
                target.add_attachment(
                    {
                        "id": item["id"],
                        "file": item["file"],
                        "kind": item["kind"],
                        "name": Path(path).name,
                    }
                )
            self.status_label.set_label(f"Adăugate {len(paths)} fișiere în notă")
            return True
        base_x = x + self.canvas.origin_x - 150
        base_y = y + self.canvas.origin_y - 120
        for i, path in enumerate(paths):
            item = self.storage.import_file(path)
            self.add_note(
                {
                    "id": "note-" + uuid.uuid4().hex[:8],
                    "x": base_x + (i % 5) * 24,
                    "y": base_y + (i % 5) * 24,
                    "title": "Notă nouă",
                    "body": "",
                    "attachments": [
                        {
                            "id": item["id"],
                            "file": item["file"],
                            "kind": item["kind"],
                            "name": Path(path).name,
                        }
                    ],
                }
            )
        self.status_label.set_label(f"Adăugate {len(paths)} note pe canvas")
        return True

    def _on_background_clicked(self, button):
        dialog = Gtk.ColorChooserDialog.new("Fundal canvas", self)
        dialog.set_modal(True)
        if self.canvas.background_rgba is not None:
            dialog.set_property("rgba", self.canvas.background_rgba)
        self._color_dialog = dialog

        def on_response(d, response_id):
            if response_id in (Gtk.ResponseType.OK, Gtk.ResponseType.ACCEPT):
                self.canvas.set_background(d.get_rgba())
                self.status_label.set_label(
                    "Fundal schimbat — apasă Salvează pentru a păstra."
                )
            d.destroy()
            self._color_dialog = None

        dialog.connect("response", on_response)
        dialog.present()

    def _on_stroke_color_clicked(self, button):
        self._open_ink_color_dialog(
            "Culoare desen",
            self.canvas.stroke_rgba,
            self.canvas.set_stroke_color,
            "Culoarea desenului schimbată",
        )

    def _on_edge_color_clicked(self, button):
        self._open_ink_color_dialog(
            "Culoare legătură",
            self.canvas.edge_rgba,
            self.canvas.set_edge_color,
            "Culoarea legăturilor schimbată",
        )

    def _open_ink_color_dialog(self, title, current, setter, message):
        dialog = Gtk.ColorChooserDialog.new(title, self)
        dialog.set_modal(True)
        if current is not None:
            dialog.set_property("rgba", current)
        self._ink_color_dialog = dialog

        def on_response(d, response_id):
            if response_id in (Gtk.ResponseType.OK, Gtk.ResponseType.ACCEPT):
                setter(d.get_rgba())
                self.status_label.set_label(message + " — apasă Salvează pentru a păstra.")
            d.destroy()
            self._ink_color_dialog = None

        dialog.connect("response", on_response)
        dialog.present()

    def _on_stroke_width_clicked(self, button):
        index = (self.canvas.stroke_width_index + 1) % len(WIDTH_LABELS)
        self.canvas.set_stroke_width_index(index)
        self._update_width_buttons()
        self.status_label.set_label(f"Grosimea desenului: {WIDTH_LABELS[index]}")

    def _on_edge_width_clicked(self, button):
        index = (self.canvas.edge_width_index + 1) % len(WIDTH_LABELS)
        self.canvas.set_edge_width_index(index)
        self._update_width_buttons()
        self.status_label.set_label(f"Grosimea legăturilor: {WIDTH_LABELS[index]}")

    def _update_width_buttons(self):
        self.stroke_width_button.set_label(
            f"Grosime desen: {WIDTH_LABELS[self.canvas.stroke_width_index]}"
        )
        self.edge_width_button.set_label(
            f"Grosime legătură: {WIDTH_LABELS[self.canvas.edge_width_index]}"
        )

    def _on_connect_toggled(self, button):
        active = button.get_active()
        self.canvas.set_connect_mode(active)
        self.status_label.set_label(CONNECT_HINT if active else DEFAULT_HINT)

    def choose_folder(self):
        dialog = Gtk.FileDialog(title="Alege folderul de proiect")
        dialog.set_modal(True)

        def done(fdialog, result):
            try:
                folder = fdialog.select_folder_finish(result)
            except GLib.Error as error:
                self.status_label.set_label(
                    f"Eroare la deschiderea dialogului: {error.message}"
                )
                return
            if folder is not None and folder.get_path() is not None:
                self.open_folder(Path(folder.get_path()))

        dialog.select_folder(self, None, done)

    def open_folder(self, path):
        self.storage = ProjectStorage(path)
        self.canvas.clear()
        data = self.storage.load()
        for item in data["notes"]:
            self.add_note(item)
        for item in data["files"]:
            self._add_file_card(item, item["x"], item["y"])
        self.canvas.edges = data["edges"]
        self.canvas.strokes = data["strokes"]
        background = data["background"]
        if background:
            self.canvas.set_background(hex_to_rgba(background))
        else:
            self.canvas.set_background(None)
        stroke_color = data.get("stroke_color")
        self.canvas.set_stroke_color(hex_to_rgba(stroke_color) if stroke_color else None)
        edge_color = data.get("edge_color")
        self.canvas.set_edge_color(hex_to_rgba(edge_color) if edge_color else None)
        self.canvas.set_stroke_width_index(data.get("stroke_width_index", 1))
        self.canvas.set_edge_width_index(data.get("edge_width_index", 1))
        self._update_width_buttons()
        self.canvas.edges_area.queue_draw()
        self.subtitle.set_subtitle(str(path))
        self.status_label.set_label(
            f"Folder: {path} — {len(self.canvas.items)} elemente"
        )

    def save(self):
        self.ensure_storage()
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
                        "color": item.color,
                        "attachments": item.attachments,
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
        self.storage.save(
            notes,
            files,
            self.canvas.edges,
            self.canvas.strokes,
            self.canvas.background_hex,
            self.canvas.stroke_hex,
            self.canvas.edge_hex,
            self.canvas.stroke_width_index,
            self.canvas.edge_width_index,
        )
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
