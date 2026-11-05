"""BookToSpeech as a desktop app: FastAPI in a background thread, shown in a native window.

Run from backend/ after `ng build`:  python -m desktop.launcher
"""
import logging
import socket
import sys
import threading
import time

import uvicorn
import webview

from app.config import IS_PACKAGED, LOG_DIR, WEBVIEW_STORAGE_DIR
from app.main import app

logger = logging.getLogger(__name__)

SAVE_WAIT_SECONDS = 0.5  # time for the page's last save requests to reach the server


def send_output_to_log_file() -> None:
    """A windowed .exe has no console: sys.stdout and sys.stderr are None,
    and the first message printed would crash the app. Write them to a file instead."""
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    # "w": each start replaces the old log, so it never grows forever.
    # buffering=1: write every line straight away, so the log is complete even after a crash
    log_file = open(LOG_DIR / "booktospeech.log", "w", encoding="utf-8", buffering=1)
    sys.stdout = sys.stderr = log_file


def free_port() -> int:
    """Ask Windows for any free port, so we never clash with another program (or the dev server)."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))  # port 0 = "you choose"
        return sock.getsockname()[1]


def start_server(port: int) -> tuple[uvicorn.Server, threading.Thread]:
    # The app object itself (not "app.main:app") and plain asyncio + h11: PyInstaller can
    # then see every import, instead of missing uvicorn's optional extras loaded at runtime
    config = uvicorn.Config(app, host="127.0.0.1", port=port, loop="asyncio", http="h11", ws="none")
    server = uvicorn.Server(config)
    # daemon=True: this thread never keeps the program alive on its own
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:  # wait until startup (folders, database) has finished
        if not thread.is_alive():
            raise SystemExit("The server didn't start - see the log for details")
        time.sleep(0.05)
    return server, thread


class SaveBeforeClose:
    """Closing the window doesn't reliably give the page its 'pagehide' signal, so the last
    position or note edit could be lost. The 'closing' handler runs on the window's own thread,
    where waiting for JavaScript would freeze the app. So: cancel the first close, let a helper
    thread ask the page to save, wait a moment, then close for real."""

    def __init__(self, window: webview.Window) -> None:
        self.window = window
        self.saved = False

    def on_closing(self) -> bool:
        if self.saved:
            return True  # second time round: let the window close
        threading.Thread(target=self.save_then_close, daemon=True).start()
        return False  # cancel this close

    def save_then_close(self) -> None:
        try:
            # The reader and the note listen for 'pagehide' and send their last saves
            self.window.evaluate_js("window.dispatchEvent(new Event('pagehide'))")
            time.sleep(SAVE_WAIT_SECONDS)
        except Exception:
            logger.exception("Could not ask the page to save before closing")
        self.saved = True
        self.window.destroy()


def main() -> None:
    if IS_PACKAGED:
        send_output_to_log_file()

    port = free_port()
    server, server_thread = start_server(port)

    window = webview.create_window(
        "BookToSpeech",
        f"http://127.0.0.1:{port}/",
        width=1280,
        height=860,
        min_size=(800, 600),
        background_color="#502D55",  # no white flash while the page loads
    )
    window.events.closing += SaveBeforeClose(window).on_closing

    # private_mode=False + storage_path: keep the page's localStorage (Follow audio,
    # note panel open) between launches. pywebview starts in private mode by default.
    WEBVIEW_STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    webview.start(private_mode=False, storage_path=str(WEBVIEW_STORAGE_DIR))

    # The window has closed: stop the server cleanly, finishing any request in progress
    server.should_exit = True
    server_thread.join(timeout=5)


if __name__ == "__main__":
    main()
