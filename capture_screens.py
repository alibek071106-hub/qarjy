"""Export reproducible report views using a temporary demo database."""
from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtCore import QLocale, QSettings
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QApplication, QLineEdit, QPushButton

from qarjy.forms import RecordDialog
from qarjy.store import Store
from qarjy.window import MainWindow


def main():
    folder = Path(__file__).resolve().parents[1] / 'docs' / 'assets'
    folder.mkdir(parents=True, exist_ok=True)
    app = QApplication.instance() or QApplication([])
    QLocale.setDefault(QLocale('kk_KZ'))
    with TemporaryDirectory(prefix='qarjy-report-') as temporary:
        working = Path(temporary)
        settings = QSettings(str(working/'qt.ini'),QSettings.Format.IniFormat)
        store = Store(working/'demo.sqlite3')
        try:
            store.seed_demo()
            window = MainWindow(store,settings=settings)
            window.show()
            app.processEvents()
            assert window.grab().save(str(folder/'screen-dashboard.png'))
            category = next(c for c in store.list_categories('expense') if c['name']=='Азық-түлік')
            account = store.list_accounts()[0]
            dialog = RecordDialog(window,'transaction',store,defaults={
                'kind':'expense','category_id':category['id'],'account_id':account['id'],
                'amount_cents':350_000,'note':'Дүкеннен азық-түлік алу',
            })
            dialog.show()
            app.processEvents()
            backdrop = window.grab()
            overlay = dialog.grab()
            painter = QPainter(backdrop)
            painter.fillRect(backdrop.rect(),QColor(14,40,31,118))
            painter.drawPixmap((backdrop.width()-overlay.width())//2,(backdrop.height()-overlay.height())//2,overlay)
            painter.end()
            assert backdrop.save(str(folder/'screen-expense.png'))
            store.save_transaction(dialog.payload())
            dialog.close()
            assert window.navigate('budgets')
            app.processEvents()
            assert window.grab().save(str(folder/'screen-budget.png'))
            assert window.navigate('assistant')
            app.processEvents()
            window.findChild(QLineEdit,'assistantQuestion').setText('Азық-түлік бюджетінде қанша қалды?')
            window.findChild(QPushButton,'action_assistant_send').click()
            app.processEvents()
            assert window.grab().save(str(folder/'screen-helper.png'))
            window.close()
        finally:
            store.close()
    print('Captured four application screens with fictional demo data.')


if __name__=='__main__':
    main()
