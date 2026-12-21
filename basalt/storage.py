import json
import mimetypes
import shutil
import uuid
from pathlib import Path


class ProjectStorage:
    def __init__(self, folder):
        self.folder = Path(folder)

    def load(self):
        layout_file = self.folder / "layout.json"
        if not layout_file.exists():
            return {"notes": [], "files": [], "edges": [], "strokes": [], "background": None}
        data = json.loads(layout_file.read_text(encoding="utf-8"))
        notes = []
        for item in data.get("notes", []):
            note_file = self.folder / "notes" / item["file"]
            title, body = self._read_note(note_file)
            notes.append(
                {
                    "id": item["id"],
                    "x": item.get("x", 0),
                    "y": item.get("y", 0),
                    "title": title,
                    "body": body,
                    "color": item.get("color"),
                    "attachments": item.get("attachments", []),
                    "pinned": item.get("pinned", False),
                }
            )
        files = [
            {
                "id": item["id"],
                "file": item["file"],
                "kind": item.get("kind", "file"),
                "x": item.get("x", 0),
                "y": item.get("y", 0),
            }
            for item in data.get("files", [])
        ]
        edges = [
            {
                "id": item.get("id", "edge-" + uuid.uuid4().hex[:8]),
                "from": item["from"],
                "to": item["to"],
                "color": item.get("color"),
                "width": item.get("width"),
            }
            for item in data.get("edges", [])
        ]
        strokes = [
            {
                "id": item.get("id", "stroke-" + uuid.uuid4().hex[:8]),
                "points": item["points"],
                "color": item.get("color"),
                "width": item.get("width"),
            }
            for item in data.get("strokes", [])
        ]
        return {
            "notes": notes,
            "files": files,
            "edges": edges,
            "strokes": strokes,
            "background": data.get("background"),
            "stroke_color": data.get("stroke_color"),
            "edge_color": data.get("edge_color"),
            "stroke_width_index": data.get("stroke_width_index", 1),
            "edge_width_index": data.get("edge_width_index", 1),
        }

    def save(
        self,
        notes,
        files,
        edges,
        strokes,
        background,
        stroke_color=None,
        edge_color=None,
        stroke_width_index=1,
        edge_width_index=1,
    ):
        notes_dir = self.folder / "notes"
        notes_dir.mkdir(parents=True, exist_ok=True)
        layout = {
            "notes": [],
            "files": [],
            "edges": edges,
            "strokes": strokes,
            "background": background,
            "stroke_color": stroke_color,
            "edge_color": edge_color,
            "stroke_width_index": stroke_width_index,
            "edge_width_index": edge_width_index,
        }
        for note in notes:
            filename = note["id"] + ".md"
            content = f"# {note['title']}\n\n{note['body']}".rstrip() + "\n"
            (notes_dir / filename).write_text(content, encoding="utf-8")
            layout["notes"].append(
                {
                    "id": note["id"],
                    "file": filename,
                    "x": note["x"],
                    "y": note["y"],
                    "color": note.get("color"),
                    "attachments": note.get("attachments", []),
                    "pinned": note.get("pinned", False),
                }
            )
        layout["files"] = [
            {
                "id": item["id"],
                "file": item["file"],
                "kind": item["kind"],
                "x": item["x"],
                "y": item["y"],
            }
            for item in files
        ]
        layout["strokes"] = [
            {
                "id": stroke["id"],
                "points": [[round(x, 1), round(y, 1)] for x, y in stroke["points"]],
                "color": stroke.get("color"),
                "width": stroke.get("width"),
            }
            for stroke in strokes
        ]
        (self.folder / "layout.json").write_text(
            json.dumps(layout, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )

    def delete_project(self):
        layout_file = self.folder / "layout.json"
        if layout_file.exists():
            layout_file.unlink()
        for name in ("notes", "files"):
            directory = self.folder / name
            if directory.exists():
                shutil.rmtree(directory)
        try:
            self.folder.rmdir()
        except OSError:
            pass

    def delete_note(self, note_id):
        note_file = self.folder / "notes" / f"{note_id}.md"
        if note_file.exists():
            note_file.unlink()
        layout_file = self.folder / "layout.json"
        if layout_file.exists():
            data = json.loads(layout_file.read_text(encoding="utf-8"))
            data["notes"] = [
                item for item in data.get("notes", []) if item["id"] != note_id
            ]
            data["edges"] = [
                edge
                for edge in data.get("edges", [])
                if edge["from"] != note_id and edge["to"] != note_id
            ]
            layout_file.write_text(
                json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
            )

    def import_file(self, src):
        src = Path(src)
        file_id = "file-" + uuid.uuid4().hex[:8]
        mime, _ = mimetypes.guess_type(src.name)
        kind = "image" if mime and mime.startswith("image/") else "file"
        dest_name = f"{file_id}-{src.name}"
        files_dir = self.folder / "files"
        files_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, files_dir / dest_name)
        return {"id": file_id, "file": dest_name, "kind": kind}

    @staticmethod
    def _read_note(path):
        text = path.read_text(encoding="utf-8")
        lines = text.splitlines()
        if lines and lines[0].startswith("# "):
            return lines[0][2:].strip(), "\n".join(lines[1:]).lstrip("\n")
        return path.stem, text
