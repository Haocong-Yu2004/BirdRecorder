import os
import subprocess
import sys
from typing import Optional


def _exiftool_path():
    if getattr(sys, 'frozen', False):
        base = sys._MEIPASS
    else:
        base = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "resources")
    return os.path.join(base, "exiftool.exe")


def _read_with_exifread(filepath: str) -> dict:
    result = {}
    try:
        import exifread
        with open(filepath, "rb") as f:
            tags = exifread.process_file(f, details=False)
        for k in ("EXIF DateTimeOriginal", "Image Make", "Image Model", "EXIF LensModel"):
            if k in tags:
                result[k] = str(tags[k])
    except Exception:
        pass
    return result


def _read_with_exiftool(filepath: str, tag: str) -> Optional[str]:
    try:
        exe = _exiftool_path()
        if not os.path.isfile(exe):
            return None
        result = subprocess.run(
            [exe, f"-{tag}", "-s3", filepath],
            capture_output=True, text=True, timeout=10
        )
        val = result.stdout.strip()
        return val if val else None
    except Exception:
        return None


def read_date_from_exif(filepath: str) -> Optional[str]:
    exif = _read_with_exifread(filepath)
    val = exif.get("EXIF DateTimeOriginal")
    if val:
        parts = val.split()
        if parts:
            return parts[0].replace(":", "-")
    val = _read_with_exiftool(filepath, "DateTimeOriginal")
    if val:
        return val[:10].replace(":", "-")
    return None


def read_equipment_from_exif(filepath: str) -> Optional[str]:
    exif = _read_with_exifread(filepath)
    make = exif.get("Image Make", "")
    model = exif.get("Image Model", "")
    lens = exif.get("EXIF LensModel", "")

    if not make:
        make = _read_with_exiftool(filepath, "Make") or ""
    if not model:
        model = _read_with_exiftool(filepath, "Model") or ""
    if not lens:
        lens = _read_with_exiftool(filepath, "Lens") or ""

    parts = [p for p in [make.strip(), model.strip(), lens.strip()] if p]
    return " · ".join(parts) if parts else None
