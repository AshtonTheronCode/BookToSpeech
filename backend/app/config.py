"""Where BookToSpeech keeps its data on this computer."""
import os
from pathlib import Path

# %LOCALAPPDATA% is usually C:\Users\<you>\AppData\Local
DATA_DIR: Path = Path(os.environ["LOCALAPPDATA"]) / "BookToSpeech"
LIBRARY_DIR: Path = DATA_DIR / "library"
DATABASE_PATH: Path = DATA_DIR / "booktospeech.db"
# Uploads are saved here first, then moved into LIBRARY_DIR
UPLOAD_TEMP_DIR: Path = DATA_DIR / "tmp"
