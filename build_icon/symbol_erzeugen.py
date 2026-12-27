"""
DE: Erzeugt das Programmsymbol des Akku-Werkzeugs nach der gemeinsamen
    Gestaltungslinie (build_icon/gestaltung.py, Kopie aus
    ~/Softwareentwicklung/Gemeinsame-Grafik): Entwurf D1 = abgerundeter Rahmen
    wie das Favicon, Punktreihe, Telefonhoerer und als Kennzeichen eine rote
    Rundzelle mit Ladeblitz (akku_zeichen). Jede Groesse wird eigens gezeichnet.
    Ergebnis:
      - src/pyalc7t/icons/programmsymbol.png (1024 px, Fenster/Ueber/Mitteilungen)
      - build_icon/Programmsymbol.icns (macOS-Bundle, 16..1024)
      - build_icon/Programmsymbol.ico (Windows-exe, 16..256)
      - src/pyalc7t/Manual/gemeinsam/kopf.png (Kopf der Handbücher / manual header, ab 0.9.0)
      - optional: Entwurfstafel (256 px + 16/32 px vergroessert), Pfad als Argument
    Aufruf (braucht nur Pillow): python3 build_icon/symbol_erzeugen.py [entwurf.png]
EN: Builds the battery tool's program icon following the shared design line
    (build_icon/gestaltung.py, copy from ~/Softwareentwicklung/Gemeinsame-Grafik):
    draft D1 = rounded frame like the favicon, dot row, telephone handset and as
    badge a red round cell with a charging bolt (akku_zeichen). Every size is
    drawn separately. Output: see above; optional draft sheet path as argument.
    Run (needs only Pillow): python3 build_icon/symbol_erzeugen.py [draft.png]
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gestaltung import BLAUGRAU, akku_zeichen, kopfbild, rahmen_symbol, schrift  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

PROJEKT = Path(__file__).resolve().parent.parent
PNG = PROJEKT / "src" / "pyalc7t" / "icons" / "programmsymbol.png"
ICNS = PROJEKT / "build_icon" / "Programmsymbol.icns"
ICO = PROJEKT / "build_icon" / "Programmsymbol.ico"
KOPF = PROJEKT / "src" / "pyalc7t" / "Manual" / "gemeinsam" / "kopf.png"   # 0.9.0


def symbol(n: int) -> Image.Image:
    """DE: Symbol in n x n Pixeln (D1 mit Akku-Kennzeichen). EN: icon at n x n (D1, battery badge)."""
    return rahmen_symbol(n, kennzeichen=akku_zeichen, variante="D1")


def entwurfstafel(ziel: Path) -> None:
    """DE: Tafel: 256 px, daneben 32 und 16 px achtfach (NEAREST) vergroessert.
    EN: Sheet: 256 px, next to it 32 and 16 px enlarged 8x (NEAREST)."""
    teile = [("256 px", symbol(256)),
             ("32 px × 8", symbol(32).resize((256, 256), Image.NEAREST)),
             ("24 px × 8", symbol(24).resize((192, 192), Image.NEAREST)),
             ("16 px × 8", symbol(16).resize((128, 128), Image.NEAREST))]
    luft = 40
    breite = luft + sum(b.width + luft for _, b in teile)
    tafel = Image.new("RGB", (breite, 256 + 2 * luft + 40), (255, 255, 255))
    z = ImageDraw.Draw(tafel)
    f = schrift(22, fett=False)
    x = luft
    for text, b in teile:
        tafel.paste(b, (x, luft), b)
        z.text((x, luft + 256 + 10), text, font=f, fill=BLAUGRAU)
        x += b.width + luft
    ziel.parent.mkdir(parents=True, exist_ok=True)
    tafel.save(ziel)


def main() -> int:
    """Schreibt PNG, ICO, ICNS und Handbuch-Kopf; optional die Entwurfstafel.
       Writes PNG, ICO, ICNS and the manual header; optionally the design sheet."""
    PNG.parent.mkdir(parents=True, exist_ok=True)
    symbol(1024).save(PNG)
    ico_groessen = (16, 24, 32, 48, 64, 128, 256)
    bilder = [symbol(g) for g in ico_groessen]
    bilder[-1].save(ICO, sizes=[(g, g) for g in ico_groessen], append_images=bilder[:-1])
    kopfbild(symbol(512), hoehe=240).save(KOPF)
    if sys.platform == "darwin" and shutil.which("iconutil"):
        with tempfile.TemporaryDirectory() as tmp:
            satz = Path(tmp) / "Programmsymbol.iconset"
            satz.mkdir()
            for basis in (16, 32, 128, 256, 512):
                symbol(basis).save(satz / f"icon_{basis}x{basis}.png")
                symbol(basis * 2).save(satz / f"icon_{basis}x{basis}@2x.png")
            subprocess.run(["iconutil", "-c", "icns", "-o", str(ICNS), str(satz)], check=True)
    if len(sys.argv) > 1:
        entwurfstafel(Path(sys.argv[1]).expanduser())
    print("Geschrieben:", PNG, ICO, KOPF, ICNS if ICNS.exists() else "")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
