import tempfile
import zipfile
from pathlib import Path

from .storage import ProjectStorage


def create_archive(archive_path, folder):
    archive_path = Path(archive_path)
    folder = Path(folder)
    archive_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive_path, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in ("layout.json", "notes", "files"):
            path = folder / name
            if path.is_file():
                archive.write(path, name)
            elif path.is_dir():
                for file in sorted(path.rglob("*")):
                    if file.is_file():
                        archive.write(file, file.relative_to(folder).as_posix())


def extract_archive(archive_path, destination):
    destination = Path(destination).resolve()
    with zipfile.ZipFile(archive_path) as archive:
        for member in archive.infolist():
            target = (destination / member.filename).resolve()
            if destination not in target.parents and target != destination:
                raise ValueError(f"Cale nesigură în arhivă: {member.filename}")
        archive.extractall(destination)


def open_archive(archive_path):
    destination = Path(tempfile.mkdtemp(prefix="basalt-"))
    extract_archive(archive_path, destination)
    return destination, ProjectStorage(destination)
