import sys
import os
import io
from pathlib import Path

# Ensure safe std streams when running in PyInstaller console=False (windowed) mode
class _NullStream(io.StringIO):
    def write(self, s: str) -> int:
        return len(s) if s else 0
    def flush(self) -> None:
        pass
    def isatty(self) -> bool:
        return False

if sys.stdout is None:
    sys.stdout = _NullStream()
if sys.stderr is None:
    sys.stderr = _NullStream()

# Add project root to sys.path
if getattr(sys, 'frozen', False):
    BASE_DIR = Path(sys.executable).resolve().parent
else:
    BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
from src.database.connection import init_db, has_admin_user
from src.ui.theme import DARK_STYLESHEET
from src.ui.dialogs.initial_setup_dialog import InitialSetupDialog
from src.ui.dialogs.login_dialog import LoginDialog
from src.ui.main_window import MainWindow


def main():
    # Enable high-DPI scaling
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)

    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(DARK_STYLESHEET)

    # 1. Initialize SQLite Database & Tables
    init_db()

    # 1.1. Start Local Sync Server (FastAPI + Uvicorn daemon) on port 8090
    try:
        from src.sync.local_api_server import (
            start_local_sync_server, stop_local_sync_server, get_server_info
        )
        start_local_sync_server(host="0.0.0.0", port=8090)
        app.aboutToQuit.connect(stop_local_sync_server)
        info = get_server_info()
        print(f"[*] Servidor de Sincronização Local ativo em {info['server_url']}")
    except Exception as e:
        import traceback
        try:
            from src.config import BASE_DIR
            err_file = BASE_DIR / "data" / "startup_error.log"
            err_file.parent.mkdir(parents=True, exist_ok=True)
            with open(err_file, "a", encoding="utf-8") as f:
                f.write(f"Startup error: {e}\n{traceback.format_exc()}\n")
        except Exception:
            pass
        print(f"Warning: Could not start local sync server: {e}")

    # 2. Check if an administrator account exists
    # If no administrator exists, the initial configuration is MANDATORY!
    if not has_admin_user():
        setup_dialog = InitialSetupDialog()
        result = setup_dialog.exec()
        if result != InitialSetupDialog.Accepted:
            # User aborted the initial configuration: exit without opening the system
            try:
                from src.sync.local_api_server import stop_local_sync_server
                stop_local_sync_server()
            except Exception:
                pass
            sys.exit(0)
        # Successfully created: proceed to login screen to authenticate

    # 3. Always open the Login Dialog
    login_dialog = LoginDialog()
    if login_dialog.exec() == LoginDialog.Accepted:
        # 4. Access granted: Launch Main Window with Dashboard
        window = MainWindow()
        window.showMaximized()
        exit_code = app.exec()
        try:
            from src.sync.local_api_server import stop_local_sync_server
            stop_local_sync_server()
        except Exception:
            pass
        sys.exit(exit_code)
    else:
        # Closed via X or Cancel on login screen: clean termination
        try:
            from src.sync.local_api_server import stop_local_sync_server
            stop_local_sync_server()
        except Exception:
            pass
        sys.exit(0)


if __name__ == "__main__":
    main()
