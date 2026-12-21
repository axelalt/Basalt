# Basalt

A fast, local-first infinite canvas for Linux GNOME — an independent, open
inspiration of visualOS. Arrange notes visually on an infinite canvas; notes
are real Markdown files in a folder you own. No account, no cloud, no
subscription.

## Features (MVP)

- Infinite canvas: drag on empty space to pan around
- Editable text notes, movable on the canvas (drag the ⠿ handle / title bar)
- Save to a local folder: each note becomes a real `.md` file, positions are
  stored in `layout.json`
- Open an existing project folder
- Light/dark mode follows the GNOME system setting (libadwaita)

## Dependencies

- Python 3.10+
- PyGObject, GTK 4.10+, libadwaita 1.x
- Fedora: `sudo dnf install python3-gobject gtk4 libadwaita`
- Ubuntu/Debian: `sudo apt install python3-gi gir1.2-gtk-4.0 gir1.2-adw-1`

## Run

```bash
python3 -m basalt
```

## Project folder layout

```
MyProject/
├── layout.json      # note positions on the canvas
└── notes/
    ├── note-1a2b3c4d.md
    └── ...
```

Each `.md` file starts with `# <title>`, followed by the note body, so notes
stay readable with any editor.

## Limitations of this MVP

- No images, PDF, drawing, to-do lists or version history yet
- Notes are fixed-size cards; no zoom
- No autosave — use the Save button
