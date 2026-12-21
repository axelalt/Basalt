import json
from pathlib import Path


class ProjectStorage:
    def __init__(self, folder):
        self.folder = Path(folder)

    def load(self):
        layout_file = self.folder / "layout.json"
        if not layout_file.exists():
            return []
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
                }
            )
        return notes

    def save(self, notes):
        notes_dir = self.folder / "notes"
        notes_dir.mkdir(parents=True, exist_ok=True)
        layout = {"notes": []}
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
                }
            )
        (self.folder / "layout.json").write_text(
            json.dumps(layout, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )

    @staticmethod
    def _read_note(path):
        text = path.read_text(encoding="utf-8")
        lines = text.splitlines()
        if lines and lines[0].startswith("# "):
            return lines[0][2:].strip(), "\n".join(lines[1:]).lstrip("\n")
        return path.stem, text
