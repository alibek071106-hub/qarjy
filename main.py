"""Start Qarjy with a personal or demonstration SQLite database."""
from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

from PySide6.QtCore import QLocale, QStandardPaths
from PySide6.QtWidgets import QApplication, QMessageBox

from qarjy import __version__
from qarjy.store import Store
from qarjy.window import MainWindow


def main(argv=None):
    parser = argparse.ArgumentParser(description='Qarjy — personal finance desktop tracker')
    parser.add_argument('--demo', action='store_true', help='use a separate database with fictional examples')
    parser.add_argument('--db', type=Path, help='use a specific SQLite database path')
    args = parser.parse_args(argv)
    app = QApplication([sys.argv[0]])
    app.setOrganizationName('Qarjy')
    app.setApplicationName('Qarjy')
    app.setApplicationVersion(__version__)
    QLocale.setDefault(QLocale('kk_KZ'))
    folder = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation))
    path = args.db or folder/('demo.sqlite3' if args.demo else 'qarjy.sqlite3')
    try:
        store = Store(path)
        if args.demo:
            store.seed_demo()
    except (OSError, ValueError, sqlite3.Error) as error:
        QMessageBox.critical(None,'Qarjy',f'Дерекқорды ашу қатесі.\n{error}')
        return 1
    try:
        window = MainWindow(store, data_path=path)
        window.show()
        return app.exec()
    finally:
        store.close()


if __name__ == '__main__':
    raise SystemExit(main())
