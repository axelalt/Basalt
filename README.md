# Basalt

A fast, local-first infinite canvas for Linux GNOME — an independent, open
inspiration of visualOS. Draw, arrange notes and files visually on an infinite
canvas, connect them with lines; everything is real files in a folder you
own. No account, no cloud, no subscription.

## Features

- Infinite canvas: draw freehand by dragging on empty space; pan with the
  scroll wheel / touchpad or by middle-mouse drag
- Drop files straight onto the canvas from your file manager — no buttons or
  dialogs needed
- Editable text notes, movable on the canvas (drag the ⠿ handle / title bar)
- Attach any file type: images show a scaled preview, other files get an icon
  card; double-click a file card to open it with the default application
- Visual connections: enable the **Legătură** toggle, then drag from one card
  onto another to draw a line between them; drag again between the same pair
  to remove the connection
- No project folder chosen yet? A default one is created automatically
  (`~/Documents/Basalt`, or `~/Basalt` without an XDG documents dir) on first
  draw, drop or save
- Save to a local folder: each note becomes a real `.md` file, attached files
  are copied into the project, positions, connections and drawings in
  `layout.json`
- Open an existing project folder
- Choose the canvas background color from the color button in the header
- Each note has a color button in its header to change the note's background
  color; backgrounds and note colors are saved in `layout.json`
- Light/dark mode follows the GNOME system setting (libadwaita)

## Dependencies

- Python 3.10+
- PyGObject + pycairo, GTK 4.10+, libadwaita 1.x
- Fedora: `sudo dnf install python3-gobject python3-cairo gtk4 libadwaita`
- Ubuntu/Debian: `sudo apt install python3-gi python3-cairo python3-gi-cairo gir1.2-gtk-4.0 gir1.2-adw-1`

Desenarea pe canvas necesită integrarea pycairo (`gi._gi_cairo`). Dacă la
pornire vezi mesajul despre integrarea pycairo, instalează pachetul care
furnizează acel modul.

## Run

```bash
python3 -m basalt
```

## Flatpak

Manifestul Flatpak este `app.axelalt.Basalt.yml`, iar fișierul desktop este
`app.axelalt.Basalt.desktop`. Construiește și rulează local cu:

```bash
flatpak-builder --user --install --force-clean build-dir app.axelalt.Basalt.yml
flatpak run app.axelalt.Basalt
```

Manifestul folosește runtime GNOME 47 și include PyGObject și pycairo.
Permisiunea `--filesystem=host` este necesară pentru drag & drop și deschiderea
arbitrară a fișierelor locale; revizuiește permisiunile înainte de instalare.

## Project folder layout

```
MyProject/
├── layout.json      # positions, connections and freehand strokes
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

- No PDF rendering, to-do lists or version history yet
- Cards are fixed-size; no zoom; ink is a single color and width
- No autosave — use the Save button
