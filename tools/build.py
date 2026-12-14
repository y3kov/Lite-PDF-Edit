"""Build from the repository root with Python 3.12 x64 on Windows."""
import os
import subprocess
import sys
from pathlib import Path
from importlib.metadata import distribution
from zipfile import ZipFile, ZIP_DEFLATED
import tkinterdnd2

root = Path(__file__).resolve().parents[1]
os.chdir(root)
if sys.platform != "win32" or sys.maxsize <= 2**32:
    raise SystemExit("Windows x64 is required.")
cmd = [sys.executable] + (["-S"] if sys.flags.no_site else [])
Path("dist").mkdir(exist_ok=True)
with ZipFile("dist/Licenses.zip", "w", ZIP_DEFLATED) as z:
    z.write("LICENSE")
    z.write("THIRD_PARTY.md")
    base = Path(sys.base_prefix)
    z.write(base / "LICENSE.txt", "Python.txt")
    z.write(base / "tcl/tk8.6/license.terms", "Tcl-Tk.txt")
    z.write(Path(tkinterdnd2.__file__).parent / "tkdnd/win-x64/tkdnd.tcl", "TkDND/tkdnd.tcl")
    for package in ("pillow", "tkinterdnd2", "pymupdf", "pyinstaller"):
        dist = distribution(package)
        for f in dist.files or ():
            if f.name.lower().startswith(("license", "copying", "notice")):
                z.write(dist.locate_file(f), package + "/" + f.name)
subprocess.run(cmd + [
    "-m", "PyInstaller", "--noconfirm", "--onefile", "--windowed",
    "--name", "Lite-PDF-Edit-Windows-x64", "--icon", "assets/LitePDF.ico",
    "--add-data", "assets/LitePDF.ico:assets", "--collect-all", "tkinterdnd2",
    "--add-data", "LICENSE:licenses", "--add-data", "THIRD_PARTY.md:licenses",
    "--collect-data", "PIL", "--copy-metadata", "Pillow", "--copy-metadata", "tkinterdnd2",
    "--copy-metadata", "PyMuPDF", "src/Lite_PDF_edit.py",
], check=True)
