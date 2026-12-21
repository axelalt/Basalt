import json
import os
import re
import sys
import tempfile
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

from . import __version__
from .archive import create_archive, open_archive as open_archive_data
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
.sidebar {
  background-color: alpha(@card_bg_color, 0.45);
  border-right: 1px solid alpha(@card_fg_color, 0.12);
}
.sidebar-title {
  font-weight: 700;
}
.sidebar-row {
  border-radius: 8px;
}
.sidebar-row.sidebar-row-selected {
  background-color: alpha(@card_fg_color, 0.12);
}
.note-card.note-selected {
  border: 2px solid @accent_color;
  box-shadow: 0 0 0 2px @accent_color;
}
"""

WIDTH_LABELS = ["Subțire", "Medie", "Groasă"]

DEFAULT_HINT = (
    "Desenează trăgând pe spațiul gol · mută canvasul cu butonul Mută, scroll sau "
    "butonul din mijloc · lasă fișiere direct pe canvas."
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
        self.set_title(f"Basalt {__version__}")
        default_width, default_height = 1100, 720
        display = Gdk.Display.get_default()
        if display is not None:
            monitors = display.get_monitors()
            monitor = monitors.get_item(0) if monitors.get_n_items() > 0 else None
            if monitor is not None:
                geometry = monitor.get_geometry()
                if geometry.width > 0 and geometry.height > 0:
                    default_width = min(default_width, geometry.width)
                    default_height = min(default_height, geometry.height)
        self.set_default_size(default_width, default_height)
        self.set_resizable(True)
        self.storage = None
        self.current_archive = None
        self.working_folder = None
        self.file_browser_visible = False
        self.current_note_id = None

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
        self.pan_button = Gtk.ToggleButton(label="Mută")
        self.pan_button.set_tooltip_text("Trage canvasul cu mouse-ul pentru a-l muta")
        self.pan_button.connect("toggled", self._on_pan_toggled)
        self.home_button = Gtk.Button(label="Acasă")
        self.home_button.set_tooltip_text("Deschide folderul principal Basalt")
        self.home_button.connect("clicked", lambda *_: self.show_canvas_files())
        self.background_button = Gtk.Button(label="Fundal")
        self.background_button.set_tooltip_text("Fundal canvas")
        self.background_button.connect("clicked", self._on_background_clicked)
        header.pack_end(self.background_button)
        header.pack_end(self.connect_button)
        header.pack_end(self.pan_button)
        header.pack_end(save_button)
        header.pack_end(open_button)
        header.pack_end(self.home_button)
        header.pack_end(add_file_button)
        header.pack_end(add_note_button)
        header.pack_end(new_canvas_button)
        layout.append(header)

        content = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        content.set_hexpand(True)
        content.set_vexpand(True)
        self.content = content
        self.sidebar = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.sidebar.set_size_request(240, -1)
        self.sidebar.set_hexpand(False)
        self.sidebar.set_vexpand(True)
        self.sidebar.add_css_class("sidebar")
        sidebar_title = Gtk.Label(label="Canvasuri")
        sidebar_title.set_xalign(0)
        sidebar_title.set_margin_start(12)
        sidebar_title.set_margin_top(8)
        sidebar_title.add_css_class("sidebar-title")
        self.sidebar.append(sidebar_title)
        self.sidebar_list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        self.sidebar_list.set_margin_start(6)
        self.sidebar_list.set_margin_end(6)
        self.sidebar_list.set_margin_bottom(6)
        self.sidebar_scroll = Gtk.ScrolledWindow()
        self.sidebar_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.sidebar_scroll.set_vexpand(True)
        self.sidebar_scroll.set_min_content_width(240)
        self.sidebar_scroll.set_max_content_width(240)
        self.sidebar_scroll.set_min_content_height(0)
        self.sidebar_scroll.set_max_content_height(600)
        self.sidebar_scroll.set_child(self.sidebar_list)
        self.sidebar.append(self.sidebar_scroll)
        content.append(self.sidebar)
        self.canvas = Canvas()
        self.canvas.on_select = self._on_canvas_note_selected
        self.canvas.on_note_pinned = self._on_note_pinned
        self.canvas_scroll = Gtk.ScrolledWindow()
        self.canvas_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.NEVER)
        self.canvas_scroll.set_propagate_natural_width(False)
        self.canvas_scroll.set_propagate_natural_height(False)
        self.canvas_scroll.set_min_content_width(0)
        self.canvas_scroll.set_min_content_height(0)
        self.canvas_scroll.set_max_content_width(1100)
        self.canvas_scroll.set_max_content_height(600)
        self.canvas_scroll.set_hexpand(True)
        self.canvas_scroll.set_vexpand(True)
        self.canvas_scroll.set_child(self.canvas)
        self.main_stack = Gtk.Stack()
        self.main_stack.set_hexpand(True)
        self.main_stack.set_vexpand(True)
        self.main_stack.add_named(self.canvas_scroll, "canvas")
        self.files_page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.files_page.set_hexpand(True)
        self.files_page.set_vexpand(True)
        files_title = Gtk.Label(label="Canvasuri salvate")
        files_title.set_xalign(0)
        files_title.set_margin_start(12)
        files_title.set_margin_top(8)
        files_title.add_css_class("sidebar-title")
        self.files_page.append(files_title)
        self.files_list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.files_list.set_margin_start(12)
        self.files_list.set_margin_end(12)
        self.files_list.set_margin_bottom(12)
        files_scroll = Gtk.ScrolledWindow()
        files_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        files_scroll.set_vexpand(True)
        files_scroll.set_child(self.files_list)
        self.files_page.append(files_scroll)
        self.main_stack.add_named(self.files_page, "files")
        content.append(self.main_stack)
        layout.append(content)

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
        self.stroke_color_button = Gtk.Button(label="Desen ●")
        self.stroke_color_button.set_tooltip_text("Culoarea desenului")
        self.stroke_color_button.add_css_class("flat")
        self.stroke_color_button.connect("clicked", self._on_stroke_color_clicked)
        bottom.append(self.stroke_color_button)
        self.edge_color_button = Gtk.Button(label="Legătură ●")
        self.edge_color_button.set_tooltip_text("Culoarea legăturilor")
        self.edge_color_button.add_css_class("flat")
        self.edge_color_button.connect("clicked", self._on_edge_color_clicked)
        bottom.append(self.edge_color_button)
        self.stroke_width_button = Gtk.Button(label="Desen: Medie")
        self.stroke_width_button.set_tooltip_text(
            "Ciclează grosimea desenului: Subțire, Medie, Groasă"
        )
        self.stroke_width_button.add_css_class("flat")
        self.stroke_width_button.connect("clicked", self._on_stroke_width_clicked)
        bottom.append(self.stroke_width_button)
        self.edge_width_button = Gtk.Button(label="Legătură: Medie")
        self.edge_width_button.set_tooltip_text(
            "Ciclează grosimea legăturilor: Subțire, Medie, Groasă"
        )
        self.edge_width_button.add_css_class("flat")
        self.edge_width_button.connect("clicked", self._on_edge_width_clicked)
        bottom.append(self.edge_width_button)
        layout.append(bottom)

        load_css()
        self.refresh_sidebar()

    def register_canvas(self, path):
        base = default_project_folder()
        registry = base / "canvases.json"
        paths = []
        if registry.exists():
            try:
                paths = json.loads(registry.read_text(encoding="utf-8"))
            except (ValueError, OSError):
                paths = []
        if str(path) not in paths:
            paths.append(str(path))
            registry.write_text(
                json.dumps(paths, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
            )

    def known_canvas_folders(self):
        base = default_project_folder()
        folders = []
        registry = base / "canvases.json"
        if registry.exists():
            try:
                folders.extend(Path(item) for item in json.loads(registry.read_text(encoding="utf-8")))
            except (ValueError, OSError):
                pass
        if (base / "layout.json").exists():
            folders.append(base)
        if base.exists():
            for child in base.iterdir():
                if child.is_dir() and (child / "layout.json").exists():
                    folders.append(child)
        if self.storage is not None:
            folders.append(Path(self.storage.folder))
        seen = set()
        result = []
        for folder in folders:
            folder = Path(folder)
            if folder.exists() and str(folder) not in seen:
                seen.add(str(folder))
                result.append(folder)
        current = Path(self.storage.folder) if self.storage is not None else None
        result.sort(key=lambda item: (item != current, item.name.lower()))
        return result

    def refresh_sidebar(self):
        child = self.sidebar_list.get_first_child()
        while child is not None:
            next_child = child.get_next_sibling()
            self.sidebar_list.remove(child)
            child = next_child
        base = default_project_folder()
        button = self._sidebar_button("folder", "Basalt", str(base))
        button.connect("clicked", lambda *_: self.show_canvas_files())
        if self.file_browser_visible:
            button.add_css_class("sidebar-row-selected")
        self.sidebar_list.append(button)

    def show_canvas_files(self):
        self.file_browser_visible = True
        self.refresh_file_browser()
        self.main_stack.set_visible_child_name("files")
        self.refresh_sidebar()
        base = default_project_folder()
        self.subtitle.set_subtitle(str(base))
        self.status_label.set_label(f"Folder: {base}")

    def refresh_file_browser(self):
        base = default_project_folder()
        if (base / "layout.json").exists():
            main_archive = base / "main.basalt"
            if not main_archive.exists():
                create_archive(main_archive, base)
        if base.exists():
            for child in base.iterdir():
                if child.is_dir() and (child / "layout.json").exists():
                    archive = base / f"{child.name}.basalt"
                    if not archive.exists():
                        create_archive(archive, child)
        child = self.files_list.get_first_child()
        while child is not None:
            next_child = child.get_next_sibling()
            self.files_list.remove(child)
            child = next_child
        archives = sorted(base.glob("*.basalt"), key=lambda path: path.name.lower())
        if not archives:
            label = Gtk.Label(label="Niciun canvas salvat")
            label.set_xalign(0)
            self.files_list.append(label)
            return
        for archive in archives:
            self._add_file_row(archive)

    def _add_file_row(self, archive):
        button = self._sidebar_button("text-x-generic", archive.name, str(archive))
        button.connect("clicked", lambda *_, p=archive: self.open_archive_file(p))
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
        row.append(button)
        delete = Gtk.Button(label="×")
        delete.set_tooltip_text(f"Șterge canvasul {archive.name}")
        delete.add_css_class("flat")
        delete.connect("clicked", lambda *_, p=archive: self.confirm_delete_archive(p))
        row.append(delete)
        self.files_list.append(row)

    def _sidebar_button(self, icon_name, title, tooltip):
        button = Gtk.Button()
        button.add_css_class("flat")
        button.add_css_class("sidebar-row")
        button.set_tooltip_text(tooltip)
        button.set_hexpand(True)
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        row.set_hexpand(True)
        icon = Gtk.Image.new_from_icon_name(icon_name)
        icon.set_pixel_size(16)
        row.append(icon)
        label = Gtk.Label(label=title)
        label.set_xalign(0)
        label.set_hexpand(True)
        label.set_ellipsize(Pango.EllipsizeMode.END)
        label.set_max_width_chars(18)
        row.append(label)
        button.set_child(row)
        return button

    def _add_sidebar_canvas(self, folder):
        try:
            data = ProjectStorage(folder).load()
        except (ValueError, OSError):
            data = {"notes": []}
        current = self.storage is not None and Path(self.storage.folder) == folder
        notes = data.get("notes", [])
        canvas_title = folder.name or str(folder)
        canvas_button = self._sidebar_button(
            "folder", canvas_title, f"{folder} — {len(notes)} note"
        )
        if current:
            canvas_button.add_css_class("sidebar-row-selected")
        canvas_button.connect("clicked", lambda *_, p=folder: self.open_folder(p))
        canvas_button.set_hexpand(True)
        canvas_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
        canvas_row.append(canvas_button)
        canvas_delete = Gtk.Button(label="×")
        canvas_delete.set_tooltip_text(f"Șterge canvasul {folder.name}")
        canvas_delete.add_css_class("flat")
        canvas_delete.connect("clicked", lambda *_, p=folder: self.confirm_delete_canvas(p))
        canvas_row.append(canvas_delete)
        self.sidebar_list.append(canvas_row)
        if not current:
            self.sidebar_list.append(Gtk.Separator())
            return
        for note in notes:
            title = note.get("title") or "Fără titlu"
            current_note = current and note["id"] == self.current_note_id
            note_button = self._sidebar_button(
                "accessories-text-editor", title, f"Deschide nota „{title}”"
            )
            if current_note:
                note_button.add_css_class("sidebar-row-selected")
            note_button.connect(
                "clicked", lambda *_, p=folder, nid=note["id"]: self.open_folder(p, nid)
            )
            note_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
            note_row.set_margin_start(24)
            note_row.append(note_button)
            note_delete = Gtk.Button(label="×")
            note_delete.set_tooltip_text(f"Șterge nota {title}")
            note_delete.add_css_class("flat")
            note_delete.connect(
                "clicked", lambda *_, p=folder, nid=note["id"]: self.delete_note_from_folder(p, nid)
            )
            note_row.append(note_delete)
            self.sidebar_list.append(note_row)
        self.sidebar_list.append(Gtk.Separator())

    def unregister_canvas(self, path):
        registry = default_project_folder() / "canvases.json"
        if not registry.exists():
            return
        try:
            paths = json.loads(registry.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            return
        paths = [item for item in paths if Path(item) != Path(path)]
        registry.write_text(
            json.dumps(paths, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )

    def confirm_delete_canvas(self, folder):
        dialog = Gtk.AlertDialog()
        dialog.set_message(f"Ștergi canvasul „{folder.name}”?")
        dialog.set_detail(
            "Se șterg layout.json, notele și fișierele canvasului. Acțiunea nu poate fi anulată."
        )
        dialog.set_buttons(["Anulează", "Șterge"])
        dialog.set_default_button(0)
        dialog.set_cancel_button(0)
        self._delete_dialog = dialog
        dialog.choose(self, None, self._on_delete_canvas_confirmed, folder)

    def _on_delete_canvas_confirmed(self, dialog, result, folder):
        try:
            choice = dialog.choose_finish(result)
        except GLib.Error:
            choice = 0
        self._delete_dialog = None
        if choice == 1:
            self.delete_canvas(folder)

    def delete_canvas(self, folder):
        folder = Path(folder)
        current = self.storage is not None and Path(self.storage.folder) == folder
        if current:
            self.canvas.clear()
            self.storage = None
            self.current_note_id = None
        ProjectStorage(folder).delete_project()
        self.unregister_canvas(folder)
        if current:
            if folder == default_project_folder():
                self.new_canvas()
            else:
                self.open_folder(default_project_folder())
        self.refresh_sidebar()
        self.status_label.set_label(f"Canvas șters: {folder}")

    def confirm_delete_archive(self, archive):
        dialog = Gtk.AlertDialog()
        dialog.set_message(f"Ștergi canvasul „{archive.name}”?")
        dialog.set_detail("Se șterge fișierul .basalt care include toate notele și desenele.")
        dialog.set_buttons(["Anulează", "Șterge"])
        dialog.set_default_button(0)
        dialog.set_cancel_button(0)
        self._delete_dialog = dialog
        dialog.choose(self, None, self._on_delete_archive_confirmed, archive)

    def _on_delete_archive_confirmed(self, dialog, result, archive):
        try:
            choice = dialog.choose_finish(result)
        except GLib.Error:
            choice = 0
        self._delete_dialog = None
        if choice == 1:
            self.delete_archive(archive)

    def delete_archive(self, archive):
        archive = Path(archive)
        current = self.current_archive == archive or (
            self.current_archive is None
            and self.storage is not None
            and Path(self.storage.folder) == archive
        )
        if current:
            self.canvas.clear()
            self.storage = None
            self.current_archive = None
            self.current_note_id = None
        if archive.suffix == ".basalt":
            if archive.exists():
                archive.unlink()
        else:
            ProjectStorage(archive).delete_project()
        self.unregister_canvas(archive)
        if current:
            main_archive = default_project_folder() / "main.basalt"
            if main_archive.exists() and main_archive != archive:
                self.open_archive_file(main_archive)
            else:
                self.new_canvas()
        self.refresh_sidebar()
        if self.file_browser_visible:
            self.refresh_file_browser()
        self.status_label.set_label(f"Canvas șters: {archive}")

    def delete_note_from_folder(self, folder, note_id):
        folder = Path(folder)
        if self.storage is not None and Path(self.storage.folder) == folder:
            item = self.canvas.items.get(note_id)
            if item is not None:
                self.delete_note(item)
                return
        ProjectStorage(folder).delete_note(note_id)
        self.refresh_sidebar()
        self.status_label.set_label("Notă ștearsă")

    def ensure_storage(self):
        if self.storage is None:
            base = default_project_folder()
            has_content = self.canvas.items or self.canvas.strokes or self.canvas.edges
            main_archive = base / "main.basalt"
            if not has_content and main_archive.exists():
                self.open_archive_file(main_archive)
            else:
                work = Path(tempfile.mkdtemp(prefix="basalt-"))
                self.working_folder = work
                self.current_archive = (
                    main_archive
                    if not has_content
                    else base / f"canvas-{uuid.uuid4().hex[:8]}.basalt"
                )
                self.storage = ProjectStorage(work)
                self.subtitle.set_subtitle(str(self.current_archive))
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
        note.set_pinned(item.get("pinned", False))
        self.canvas.add_item(note, item["x"], item["y"])

    def new_canvas(self, base_folder=None):
        if self.canvas.items or self.canvas.strokes or self.canvas.edges:
            if self.storage is None:
                self.ensure_storage()
            self.save()
        base = Path(base_folder) if base_folder is not None else default_project_folder()
        base.mkdir(parents=True, exist_ok=True)
        archive = base / f"canvas-{uuid.uuid4().hex[:8]}.basalt"
        work = Path(tempfile.mkdtemp(prefix="basalt-"))
        self.working_folder = work
        self.current_archive = archive
        self.storage = ProjectStorage(work)
        self.current_note_id = None
        self.file_browser_visible = False
        self.canvas.clear()
        self._load_data(self.storage.load())
        self.main_stack.set_visible_child_name("canvas")
        self.subtitle.set_subtitle(str(archive))
        self.status_label.set_label(f"Canvas nou: {archive}")
        self.refresh_sidebar()

    def _on_canvas_note_selected(self, item):
        if isinstance(item, NoteCard):
            self.current_note_id = item.item_id
            self.refresh_sidebar()

    def _on_note_pinned(self, item):
        state = "fixată" if item.pinned else "defixată"
        self.status_label.set_label(f"Nota {state} — apasă Salvează pentru a păstra.")

    def delete_note(self, note):
        self.canvas.delete_item(note)
        if note.item_id == self.current_note_id:
            self.current_note_id = None
        if self.storage is not None:
            self.storage.delete_note(note.item_id)
        self.status_label.set_label("Notă ștearsă")
        self.refresh_sidebar()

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
            f"Desen: {WIDTH_LABELS[self.canvas.stroke_width_index]}"
        )
        self.edge_width_button.set_label(
            f"Legătură: {WIDTH_LABELS[self.canvas.edge_width_index]}"
        )

    def _on_pan_toggled(self, button):
        active = button.get_active()
        self.canvas.set_pan_mode(active)
        self.status_label.set_label(
            "Mod mutare canvas: trage pe spațiul gol pentru a muta canvasul."
            if active
            else DEFAULT_HINT
        )

    def _on_connect_toggled(self, button):
        active = button.get_active()
        self.canvas.set_connect_mode(active)
        self.status_label.set_label(CONNECT_HINT if active else DEFAULT_HINT)

    def choose_folder(self):
        dialog = Gtk.FileDialog(title="Deschide canvas Basalt")
        dialog.set_modal(True)
        file_filter = Gtk.FileFilter()
        file_filter.set_name("Canvas Basalt")
        file_filter.add_pattern("*.basalt")
        dialog.set_filter(file_filter)

        def done(fdialog, result):
            try:
                file = fdialog.open_finish(result)
            except GLib.Error as error:
                self.status_label.set_label(
                    f"Eroare la deschiderea dialogului: {error.message}"
                )
                return
            if file is not None and file.get_path() is not None:
                self.open_archive_file(Path(file.get_path()))

        dialog.open(self, None, done)

    def _load_data(self, data):
        self.canvas.clear()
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

    def _current_location(self):
        if self.current_archive is not None:
            return self.current_archive
        if self.storage is not None:
            return Path(self.storage.folder)
        return None

    def _has_content(self):
        return bool(self.canvas.items or self.canvas.strokes or self.canvas.edges)

    def _open_loaded(self, path, note_id):
        self.file_browser_visible = False
        self._load_data(self.storage.load())
        self.main_stack.set_visible_child_name("canvas")
        self.subtitle.set_subtitle(str(path))
        self.status_label.set_label(
            f"Canvas: {path} — {len(self.canvas.items)} elemente"
        )
        if note_id is not None:
            item = self.canvas.items.get(note_id)
            if item is not None:
                self.canvas.open_item(item)
                title = item.title_entry.get_text() if hasattr(item, "title_entry") else item.item_id
                self.status_label.set_label(f"Deschis: {title} — {path}")
        self.refresh_sidebar()

    def open_folder(self, path, note_id=None):
        path = Path(path)
        if self._current_location() != path and self._has_content():
            if self.storage is None:
                self.ensure_storage()
            self.save()
        self.current_archive = None
        self.working_folder = path
        self.storage = ProjectStorage(path)
        self.current_note_id = note_id
        self._open_loaded(path, note_id)

    def open_archive_file(self, path, note_id=None):
        path = Path(path)
        if self._current_location() != path and self._has_content():
            if self.storage is None:
                self.ensure_storage()
            self.save()
        work, storage = open_archive_data(path)
        self.working_folder = work
        self.current_archive = path
        self.storage = storage
        self.current_note_id = note_id
        self._open_loaded(path, note_id)

    def save(self):
        self.ensure_storage()
        auto_counter = 0
        for item in self.canvas.items.values():
            if isinstance(item, NoteCard):
                match = re.fullmatch(
                    r"Notă nouă (\d+)", item.title_entry.get_text().strip(), flags=re.IGNORECASE
                )
                if match:
                    auto_counter = max(auto_counter, int(match.group(1)))
        notes = []
        files = []
        for item in self.canvas.items.values():
            if isinstance(item, NoteCard):
                title = item.title_entry.get_text().strip()
                if re.fullmatch(r"Notă nouă", title, flags=re.IGNORECASE):
                    auto_counter += 1
                    title = f"Notă nouă {auto_counter}"
                    item.title_entry.set_text(title)
                elif not title:
                    title = "Fără titlu"
                notes.append(
                    {
                        "id": item.item_id,
                        "x": getattr(item, "_normal_vx", item.vx),
                        "y": getattr(item, "_normal_vy", item.vy),
                        "title": title,
                        "body": item.get_body(),
                        "color": item.color,
                        "attachments": item.attachments,
                        "pinned": item.pinned,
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
        if self.current_archive is not None:
            create_archive(self.current_archive, self.storage.folder)
        target = self.current_archive or self.storage.folder
        self.status_label.set_label(
            f"Salvat în {target} — {len(self.canvas.items)} elemente"
        )
        self.refresh_sidebar()
        if self.file_browser_visible:
            self.refresh_file_browser()


class BasaltApp(Adw.Application):
    def __init__(self):
        super().__init__(application_id="app.axelalt.Basalt")

    def do_activate(self):
        BasaltWindow(application=self).present()


def main():
    return BasaltApp().run(sys.argv)
