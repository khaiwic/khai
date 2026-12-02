"""Scan photos/ for image files and write naturally sorted paths to photos.json."""
import json
import re
from pathlib import Path

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".avif"}


def natural_key(name: str):
    return [int(part) if part.isdigit() else part.lower() for part in re.split(r"(\d+)", name)]


def main():
    root = Path(__file__).resolve().parent
    photos_dir = root / "photos"
    photos_dir.mkdir(exist_ok=True)

    files = [
        p.name
        for p in photos_dir.iterdir()
        if p.is_file() and p.suffix.lower() in IMAGE_EXTS
    ]
    files.sort(key=natural_key)

    manifest = [f"./photos/{name}" for name in files]
    (root / "photos.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(f"Updated photos.json with {len(manifest)} photo(s).")


if __name__ == "__main__":
    main()
