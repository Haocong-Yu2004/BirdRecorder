"""Check the packaged EXE icon frames and bundled logo match the master assets."""
import hashlib
import json
import struct
from pathlib import Path

import win32api
from PIL import Image
from PyInstaller.archive.readers import CArchiveReader

root = Path(__file__).resolve().parent.parent
executable = root / "dist/BirdRecorderWeb.exe"
ico = (root / "resources/fairy-pitta.ico").read_bytes()
reserved, kind, count = struct.unpack_from("<HHH", ico)
assert (reserved, kind) == (0, 1)
frames = []
for index in range(count):
    *_, length, offset = struct.unpack_from("<BBBBHHII", ico, 6 + 16 * index)
    frames.append(ico[offset:offset + length])
handle = win32api.LoadLibraryEx(str(executable), 0, 2)
try:
    resource_frames = [win32api.LoadResource(handle, 3, name)
                       for name in win32api.EnumResourceNames(handle, 3)]
    assert sorted(frames) == sorted(resource_frames), "EXE icons differ from shared ICO"
finally:
    win32api.FreeLibrary(handle)

archive = CArchiveReader(str(executable))
for relative in ("resources/fairy-pitta.ico", "bird_app/frontend/assets/fairy-pitta.png"):
    key = next(key for key in archive.toc if key.replace("\\", "/") == relative)
    assert archive.extract(key) == (root / relative).read_bytes(), f"Bundled asset differs: {relative}"

with Image.open(root / "resources/fairy-pitta.ico") as image:
    sizes = sorted(image.ico.sizes())
    assert sizes == [(size, size) for size in (16, 24, 32, 48, 64, 128, 256)]
with Image.open(root / "bird_app/frontend/assets/fairy-pitta.png") as master:
    assert master.mode == "RGBA" and master.getpixel((0, 0))[3] == 0
    master_size = master.size
report = {"ok": True, "exeResourceFrameCount": count, "icoSizes": sizes,
          "transparentMasterSize": master_size,
          "masterSha256": hashlib.sha256((root / "bird_app/frontend/assets/fairy-pitta.png").read_bytes()).hexdigest(),
          "executableSha256": hashlib.sha256(executable.read_bytes()).hexdigest()}
(root / "docs/WEB-ICON-VERIFICATION.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
print(json.dumps(report))
