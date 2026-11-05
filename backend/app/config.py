"""Where BookToSpeech keeps its data on this computer, and where its own files are."""
import os
import sys
from pathlib import Path

# %LOCALAPPDATA% is usually C:\Users\<you>\AppData\Local
DATA_DIR: Path = Path(os.environ["LOCALAPPDATA"]) / "BookToSpeech"
LIBRARY_DIR: Path = DATA_DIR / "library"
DATABASE_PATH: Path = DATA_DIR / "booktospeech.db"
# Uploads are saved here first, then moved into LIBRARY_DIR
UPLOAD_TEMP_DIR: Path = DATA_DIR / "tmp"
# Whisper models, downloaded once on first use (about 150 MB for "base")
MODELS_DIR: Path = DATA_DIR / "models"
# The desktop app writes its output here (a windowed .exe has no console)
LOG_DIR: Path = DATA_DIR / "logs"
# The desktop window's browser storage, so settings like "Follow audio" survive a restart
WEBVIEW_STORAGE_DIR: Path = DATA_DIR / "webview"

# From the README "Supported formats" table (.jpeg is the same format as .jpg)
BOOK_EXTENSIONS = {".pdf"}
AUDIO_EXTENSIONS = {".mp3", ".m4a", ".m4b", ".aac", ".ogg", ".wav", ".flac"}
COVER_EXTENSIONS = {".jpg", ".jpeg", ".png"}

# True inside the PyInstaller .exe, which sets sys.frozen
IS_PACKAGED: bool = getattr(sys, "frozen", False)

# The built Angular app (ng build). PyInstaller unpacks bundled files into sys._MEIPASS.
if IS_PACKAGED:
    FRONTEND_DIR: Path = Path(getattr(sys, "_MEIPASS")) / "frontend"
else:
    FRONTEND_DIR = Path(__file__).resolve().parents[2] / "frontend" / "dist" / "frontend" / "browser"
