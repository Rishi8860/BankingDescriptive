"""Convert the application logo PNG into the icon assets used by the app, exe, and installer.

Usage: python make_icon.py path\to\logo.png
Produces:
  rbi_descriptive_coach/assets/icon.png  (256x256, window/taskbar icon)
  rbi_descriptive_coach/assets/icon.ico  (multi-size ICO for exe + installer)
"""
from __future__ import annotations

import sys
from pathlib import Path

def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: python make_icon.py path\to\logo.png")
        return 1
    src = Path(sys.argv[1])
    if not src.exists():
        print(f"File not found: {src}")
        return 1
    try:
        from PIL import Image
    except ImportError:
        print("Pillow is required: .venv\Scripts\pip.exe install pillow")
        return 1

    img = Image.open(src).convert("RGBA")
    # square-crop center if needed
    w, h = img.size
    side = min(w, h)
    if w != h:
        left, top = (w - side) // 2, (h - side) // 2
        img = img.crop((left, top, left + side, top + side))

    assets = Path("rbi_descriptive_coach/assets")
    assets.mkdir(parents=True, exist_ok=True)

    png_path = assets / "icon.png"
    img.resize((256, 256), Image.LANCZOS).save(png_path, "PNG")

    ico_path = assets / "icon.ico"
    img.save(ico_path, format="ICO", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])

    print(f"Written {png_path} and {ico_path}")
    print("Rebuild the exe (PyInstaller) and installer (Inno) to embed the icon everywhere.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
