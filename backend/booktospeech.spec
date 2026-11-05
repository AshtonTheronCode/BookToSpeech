# PyInstaller build recipe for the BookToSpeech desktop app (a folder with the .exe inside).
#
#   1. cd frontend;  ng build                       (the Angular files are bundled from there)
#   2. cd backend;   pyinstaller booktospeech.spec --noconfirm
#
# Output: backend/dist/BookToSpeech/BookToSpeech.exe  (plus its _internal folder - keep them together)
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

# SPECPATH is set by PyInstaller: the folder this .spec file is in (backend/)
FRONTEND_BUILD = Path(SPECPATH).parent / "frontend" / "dist" / "frontend" / "browser"
if not (FRONTEND_BUILD / "index.html").is_file():
    raise SystemExit("Build the Angular app first:  cd frontend;  ng build")

a = Analysis(
    ["desktop/launcher.py"],
    pathex=["."],  # so "import app..." works while analysing
    # (source, folder inside the bundle) - config.py looks for it in sys._MEIPASS/frontend.
    # faster-whisper's data is its voice-detection model (assets/silero_vad_v6.onnx).
    datas=[(str(FRONTEND_BUILD), "frontend")] + collect_data_files("faster_whisper"),
    # Whisper's engine is a DLL that Python code loads at runtime, so PyInstaller can't see it
    binaries=collect_dynamic_libs("ctranslate2"),
    # Imported inside the background job (not at the top of a file), so list them explicitly
    hiddenimports=["app.services.transcription", "faster_whisper", "ctranslate2"],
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
    icon="desktop/icon.ico",  # drawn by desktop/make_icon.py; also used for the window
    upx=False,
)

coll = COLLECT(exe, a.binaries, a.datas, name="BookToSpeech", upx=False)
