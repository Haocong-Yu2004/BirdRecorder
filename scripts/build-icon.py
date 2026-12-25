"""Encode the shared generated PNG as a Windows multi-resolution ICO."""
from pathlib import Path
from PIL import Image

root = Path(__file__).resolve().parent.parent
source = root / "bird_app/frontend/assets/fairy-pitta.png"
target = root / "resources/fairy-pitta.ico"
sizes = [(size, size) for size in (16, 24, 32, 48, 64, 128, 256)]
with Image.open(source) as master:
    master = master.convert("RGBA")
    frames = [master.resize(size, Image.Resampling.NEAREST) for size in sizes]
    frames[-1].save(target, format="ICO", sizes=sizes, append_images=frames[:-1])
print(target)
