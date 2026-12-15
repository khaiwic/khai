"""Scan photos/, generate optimized WebP full/thumb variants, and write photos.json."""
from __future__ import annotations

from collections import Counter
import hashlib
import json
from pathlib import Path
import re

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".avif"}
FULL_MAX_DIM = 1280
FULL_QUALITY = 84
THUMB_MAX_DIM = 512
THUMB_QUALITY = 80


def natural_key(name: str):
    return [int(part) if part.isdigit() else part.lower() for part in re.split(r"(\d+)", name)]


def sha256_short(path: Path, length: int = 10) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:length]


def load_existing_captions(manifest_path: Path) -> dict[str, str]:
    if not manifest_path.is_file():
        return {}
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(data, dict) or not isinstance(data.get("photos"), list):
        return {}

    captions: dict[str, str] = {}
    for item in data["photos"]:
        if not isinstance(item, dict):
            continue
        caption = item.get("caption", "")
        if not isinstance(caption, str) or not caption:
            continue
        for key_field in ("name", "original", "url"):
            raw = item.get(key_field)
            if isinstance(raw, str) and raw:
                base = Path(raw.split("?")[0]).name
                if base and base not in captions:
                    captions[base] = caption
    return captions


def unique_webp_names(files: list[Path]) -> dict[str, str]:
    stem_counts = Counter(p.stem.lower() for p in files)
    mapping: dict[str, str] = {}
    for p in files:
        if stem_counts[p.stem.lower()] > 1:
            ext_no_dot = p.suffix.lstrip(".").lower()
            mapping[p.name] = f"{p.stem}_{ext_no_dot}.webp"
        else:
            mapping[p.name] = f"{p.stem}.webp"
    return mapping


def optimize_image(src: Path, full_dst: Path, thumb_dst: Path, image_mod, ops_mod) -> tuple[int, int]:
    with image_mod.open(src) as opened:
        img = ops_mod.exif_transpose(opened)
        has_alpha = img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info)
        img = img.convert("RGBA" if has_alpha else "RGB")

        full_img = img.copy()
        full_img.thumbnail((FULL_MAX_DIM, FULL_MAX_DIM), image_mod.Resampling.LANCZOS)
        full_w, full_h = full_img.size
        full_img.save(full_dst, format="WEBP", quality=FULL_QUALITY, method=6)

        thumb_img = full_img.copy()
        thumb_img.thumbnail((THUMB_MAX_DIM, THUMB_MAX_DIM), image_mod.Resampling.LANCZOS)
        thumb_img.save(thumb_dst, format="WEBP", quality=THUMB_QUALITY, method=6)

    return full_w, full_h


def cleanup_stale_files(directory: Path, keep_names: set[str]) -> None:
    if not directory.is_dir():
        return
    for item in directory.iterdir():
        if item.is_file() and item.name not in keep_names:
            item.unlink()


def main() -> None:
    root = Path(__file__).resolve().parent
    photos_dir = root / "photos"
    photos_dir.mkdir(exist_ok=True)
    manifest_path = root / "photos.json"

    try:
        from PIL import Image, ImageOps
        has_pillow = True
    except ImportError:
        Image = None
        ImageOps = None
        has_pillow = False
        print("Warning: Pillow is not installed; skipping WebP optimization and using original photos.")

    files = [
        p for p in photos_dir.iterdir()
        if p.is_file() and p.suffix.lower() in IMAGE_EXTS
    ]
    files.sort(key=lambda p: natural_key(p.name))

    captions = load_existing_captions(manifest_path)
    webp_names = unique_webp_names(files)

    full_dir = root / "photos_optimized" / "full"
    thumb_dir = root / "photos_optimized" / "thumb"
    if has_pillow:
        full_dir.mkdir(parents=True, exist_ok=True)
        thumb_dir.mkdir(parents=True, exist_ok=True)

    entries = []
    expected_outputs: set[str] = set()
    total_orig_bytes = 0
    total_full_bytes = 0
    total_thumb_bytes = 0

    for src in files:
        total_orig_bytes += src.stat().st_size
        file_hash = sha256_short(src)
        caption = captions.get(src.name, "")
        original_rel = f"./photos/{src.name}"

        if has_pillow:
            out_name = webp_names[src.name]
            expected_outputs.add(out_name)
            full_dst = full_dir / out_name
            thumb_dst = thumb_dir / out_name
            width, height = optimize_image(src, full_dst, thumb_dst, Image, ImageOps)
            total_full_bytes += full_dst.stat().st_size
            total_thumb_bytes += thumb_dst.stat().st_size
            url_rel = f"./photos_optimized/full/{out_name}"
            thumb_rel = f"./photos_optimized/thumb/{out_name}"
        else:
            width, height = None, None
            url_rel = original_rel
            thumb_rel = original_rel

        entries.append({
            "name": src.name,
            "url": url_rel,
            "thumb": thumb_rel,
            "original": original_rel,
            "width": width,
            "height": height,
            "hash": file_hash,
            "caption": caption,
        })

    if has_pillow:
        cleanup_stale_files(full_dir, expected_outputs)
        cleanup_stale_files(thumb_dir, expected_outputs)

    version_seed = "".join(f"{item['name']}:{item['hash']}\n" for item in entries).encode("utf-8")
    manifest_version = hashlib.sha256(version_seed).hexdigest()[:10]

    manifest = {
        "version": manifest_version,
        "photos": entries,
    }
    manifest_path.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    if has_pillow:
        print(
            f"Updated photos.json ({len(entries)} photo(s), version={manifest_version}): "
            f"original={total_orig_bytes / 1024:.1f} KB, "
            f"full={total_full_bytes / 1024:.1f} KB, "
            f"thumb={total_thumb_bytes / 1024:.1f} KB"
        )
    else:
        print(f"Updated photos.json with {len(entries)} photo(s) (version={manifest_version}).")


if __name__ == "__main__":
    main()
