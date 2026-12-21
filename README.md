# Basalt

A fast, local-first infinite canvas for Linux GNOME — an independent, open
inspiration of visualOS. Arrange notes and files visually on an infinite
canvas, connect them with lines; everything is real files in a folder you
own. No account, no cloud, no subscription.

## Features

- Infinite canvas: drag on empty space to pan around
- Editable text notes, movable on the canvas (drag the ⠿ handle / title bar)
- Attach any file type: images show a scaled preview, other files get an icon
  card; double-click a file card to open it with the default application
- Visual connections: enable the **Legătură** toggle, then drag from one card
  onto another to draw a line between them; drag again between the same pair
  to remove the connection
- Save to a local folder: each note becomes a real `.md` file, attached files
  are copied into the project, positions and connections in `layout.json`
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
├── layout.json      # positions of notes/files and the connections between them
├── notes/
│   ├── note-1a2b3c4d.md
│   └── ...
└── files/
    ├── file-1a2b3c4d-image.png
    └── ...
```

Each `.md` file starts with `# <title>`, followed by the note body, so notes
stay readable with any editor. Attached files are plain copies, usable without
Basalt.

## Limitations of this MVP

- No PDF rendering, freehand drawing, to-do lists or version history yet
- Cards are fixed-size; no zoom
- No autosave — use the Save button
