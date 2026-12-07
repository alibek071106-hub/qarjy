"""Exercise every navigation button and export observed screen transitions."""
from __future__ import annotations

import argparse
import csv
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtCore import QCoreApplication, QEvent, QLocale, QPoint, QRect, QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QPushButton

from qarjy.routes import LABELS, SECONDARY, TRANSITIONS
from qarjy.store import Store
from qarjy.window import MainWindow

PROJECT = Path(__file__).resolve().parents[1]
CSV_COLUMNS = ('id', 'subject', 'origin', 'action', 'destination', 'result', 'evidence')
WINDOW_SIZE = (960, 650)
PASSED = 'Өтті'
FAILED = 'Өтпеді'


class NavigationFailure(AssertionError):
    """The window did not expose or render an expected user route."""


def require(condition, message):
    if not condition:
        raise NavigationFailure(message)


def check_page(window, expected):
    page = window.scroll.widget()
    viewport = window.scroll.viewport()
    target = f'page_{expected}'
    require(window.current_page == expected, f'Күйі: {window.current_page}, күтілгені: {expected}.')
    require(page is not None and page.objectName() == target and page.isVisible(),
            f'{target} беті көрінбеді.')
    heading = page.findChild(QLabel, 'pageTitle')
    require(heading is not None and heading.isVisible() and heading.text() == LABELS[expected],
            f'«{LABELS[expected]}» тақырыбы көрінбеді.')
    require(page.width() == viewport.width(),
            f'{target} ені {page.width()} px, көрініс ені {viewport.width()} px.')

    visible = {button.objectName() for button in window.sidebar.findChildren(QPushButton)
               if button.isVisible()}
    expected_buttons = {f'go_{route}' for route in TRANSITIONS[expected]}
    require(visible == expected_buttons,
            f'{target} навигациясы сәйкес емес: {sorted(visible ^ expected_buttons)}.')


def click_route(app, window, destination):
    button_name = f'go_{destination}'
    buttons = [button for button in window.sidebar.findChildren(QPushButton, button_name)
               if button.isVisible()]
    require(len(buttons) == 1, f'{button_name} түймесі бір рет көрінуі керек.')
    button = buttons[0]
    expected_label = TRANSITIONS[window.current_page][destination]
    require(button.text() == expected_label, f'{button_name} түймесінің мәтіні сәйкес емес.')
    bounds = QRect(button.mapTo(window, QPoint()), button.size())
    require(button.isEnabled() and window.rect().contains(bounds),
            f'{button_name} түймесі басуға қолжетімді емес.')
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)
    app.processEvents()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def path_from_dashboard(origin):
    if origin == 'dashboard':
        return ()
    if origin in SECONDARY:
        parent, _ = SECONDARY[origin]
        return (origin,) if parent == 'dashboard' else (parent, origin)
    return (origin,)


def observe_route(app, store, settings, origin, destination):
    window = MainWindow(store, settings=settings)
    try:
        window.resize(*WINDOW_SIZE)
        window.show()
        app.processEvents()
        require(window.size().toTuple() == WINDOW_SIZE,
                f'Терезе өлшемі {WINDOW_SIZE[0]}×{WINDOW_SIZE[1]} px болуы керек.')
        for via in path_from_dashboard(origin):
            click_route(app, window, via)
        check_page(window, origin)
        click_route(app, window, destination)
        check_page(window, destination)
        render = window.grab()
        require(not render.isNull() and render.deviceIndependentSize().toSize() == window.size(),
                f'page_{destination} көрінісін түсіру сәтсіз болды.')
    finally:
        window.close()
        window.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        app.processEvents()


def collect_evidence():
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    app = QApplication.instance() or QApplication(['qarjy-navigation'])
    QLocale.setDefault(QLocale('kk_KZ'))
    rows = []
    with TemporaryDirectory(prefix='qarjy-navigation-') as folder:
        directory = Path(folder)
        settings = QSettings(str(directory / 'settings.ini'), QSettings.Format.IniFormat)
        store = Store(directory / 'navigation.sqlite3')
        try:
            store.seed_demo()
            for origin, routes in TRANSITIONS.items():
                for destination, action in routes.items():
                    result = PASSED
                    evidence = f'go_{destination} → page_{destination} · {WINDOW_SIZE[0]}×{WINDOW_SIZE[1]}'
                    try:
                        observe_route(app, store, settings, origin, destination)
                    except NavigationFailure as error:
                        result = FAILED
                        evidence = str(error)
                    rows.append({'id': len(rows) + 1, 'subject': 'Қолданушы',
                                 'origin': LABELS[origin], 'action': f'«{action}» түймесін басу',
                                 'destination': LABELS[destination], 'result': result,
                                 'evidence': evidence})
        finally:
            store.close()
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=PROJECT / 'docs' / 'transitions.csv')
    args = parser.parse_args(argv)
    rows = collect_evidence()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('w', encoding='utf-8-sig', newline='') as output:
        writer = csv.DictWriter(output, fieldnames=CSV_COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    failure = [row for row in rows if row['result'] != PASSED]
    print(f'{len(rows)-len(failure)}/{len(rows)} navigation transitions passed: {args.output}')
    for row in failure:
        print(f'{row["id"]} {row["origin"]} → {row["destination"]}: {row["evidence"]}')
    return int(bool(failure) or len(rows) != 48)


if __name__ == '__main__':
    raise SystemExit(main())
