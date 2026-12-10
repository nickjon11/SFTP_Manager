import sys
from pathlib import Path
if not getattr(sys, "frozen", False):
    sys.path.insert(0, str(Path(__file__).resolve().parent / "app_source"))
from sftp_manager.app import main

if __name__ == "__main__":
    if "--packaging-smoke-test" in sys.argv:
        import paramiko
        from cryptography.hazmat.bindings import _rust
        from PySide6.QtWidgets import QApplication
        from PySide6.QtCore import QTimer
        from sftp_manager.app import Manager, ASSETS
        assert (ASSETS / "app.ico").is_file(), "Missing assets"
        app = QApplication([sys.argv[0]])
        app.setApplicationName("SFTP Manager Packaging Test")
        window = Manager()
        window.show()
        QTimer.singleShot(500, app.quit)
        sys.exit(app.exec())
    main()
