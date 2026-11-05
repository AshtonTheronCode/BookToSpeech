# PyInstaller build recipe for the BookToSpeech desktop app (a folder with the .exe inside).
#
#   1. cd frontend;  ng build                       (the Angular files are bundled from there)
#   2. cd backend;   pyinstaller booktospeech.spec --noconfirm
#
# Output: backend/dist/BookToSpeech/BookToSpeech.exe  (plus its _internal folder - keep them together)
from pathlib import Path

# SPECPATH is set by PyInstaller: the folder this .spec file is in (backend/)
FRONTEND_BUILD = Path(SPECPATH).parent / "frontend" / "dist" / "frontend" / "browser"
if not (FRONTEND_BUILD / "index.html").is_file():
    raise SystemExit("Build the Angular app first:  cd frontend;  ng build")

a = Analysis(
    ["desktop/launcher.py"],
    pathex=["."],  # so "import app..." works while analysing
    # (source, folder inside the bundle) - config.py looks for it in sys._MEIPASS/frontend
    datas=[(str(FRONTEND_BUILD), "frontend")],
    excludes=["pytest"],  # test tools aren't part of the app
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,  # "onedir": DLLs and data go next to the .exe, not inside it
    name="BookToSpeech",
    console=False,  # a window app: no black console window
    upx=False,
)

coll = COLLECT(exe, a.binaries, a.datas, name="BookToSpeech", upx=False)
