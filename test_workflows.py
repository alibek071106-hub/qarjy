from __future__ import annotations

import os
import sqlite3
import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')

from PySide6.QtCore import QSettings, QTimer
from PySide6.QtWidgets import (
    QApplication, QComboBox, QDoubleSpinBox, QFileDialog, QLineEdit, QMessageBox, QPushButton,
    QTableWidget, QTextBrowser,
)

from qarjy.forms import RecordDialog
from qarjy.store import Store
from qarjy.window import MainWindow


class TestWorkflows(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)
        self.store = Store(self.path/'qarjy.sqlite3')
        self.addCleanup(self.store.close)
        self.store.seed_demo()
        self.settings = QSettings(str(self.path/'ui.ini'),QSettings.Format.IniFormat)
        self.window = MainWindow(self.store,settings=self.settings)
        self.window.show()
        self.addCleanup(self.window.close)
        self.app.processEvents()
        self.start = date.today().isoformat()
        self.account = self.store.list_accounts()[0]
        self.food = next(c for c in self.store.list_categories('expense') if c['name']=='Азық-түлік')

    def go(self,*pages):
        for key in pages:
            self.click(f'go_{key}')
            self.assertEqual(self.window.current_page,key)

    def child(self,cls,key):
        widgets = self.window.findChildren(cls,key)
        result = next((w for w in widgets if w.isVisible()),None)
        self.assertIsNotNone(result,key)
        return result

    def click(self,key):
        button = self.child(QPushButton,key)
        self.assertTrue(button.isEnabled(),key)
        button.click()
        self.app.processEvents()

    def fill_modal(self, action, configure):
        errors = []
        def fill():
            dialog = self.app.activeModalWidget()
            try:
                self.assertIsInstance(dialog,RecordDialog)
                configure(dialog)
                dialog.findChild(QPushButton,'saveButton').click()
                self.assertFalse(dialog.isVisible())
            except BaseException as error:
                errors.append(error)
                if dialog is not None:
                    dialog.reject()
        QTimer.singleShot(0,fill)
        self.click(action)
        if errors:
            raise errors[0]

    def test_real_expense_editor_budget_and_helper(self):
        def fill(dialog):
            account = dialog.findChild(QComboBox,'field_account_id')
            account.setCurrentIndex(account.findData(self.account['id']))
            cat = dialog.findChild(QComboBox,'field_category_id')
            cat.setCurrentIndex(cat.findData(self.food['id']))
            amount = dialog.findChild(QDoubleSpinBox,'field_amount_cents')
            amount.setValue(3500)
            dialog.findChild(QLineEdit,'field_note').setText('UI demo test')
        self.fill_modal('action_transaction_add_expense',fill)
        spent = self.store.list_budgets(self.window.month)[0]
        self.assertEqual(spent['remaining_cents'],1_450_000)
        self.go('budgets','assistant')
        box = self.child(QLineEdit,'assistantQuestion')
        box.setText('Азық-түлік бюджетінде қанша қалды?')
        self.click('action_assistant_send')
        reply = self.child(QTextBrowser,'assistantTranscript').toPlainText()
        self.assertIn('14 500'.replace(' ','\u00a0'),reply.replace(' ','\u00a0'))
        self.click('action_assistant_clear')
        self.assertNotIn('14',self.child(QTextBrowser,'assistantTranscript').toPlainText())

    def test_transaction_filters(self):
        self.go('transactions')
        search = self.child(QLineEdit,'transactionSearch')
        table = self.child(QTableWidget,'recordsTable')
        search.setText('unlikely to appear')
        self.assertEqual(table.rowCount(),0)
        search.clear()
        kind = self.child(QComboBox,'transactionKindFilter')
        kind.setCurrentIndex(kind.findData('transfer'))
        self.assertEqual(table.rowCount(),len(self.store.list_transactions(kind='transfer')))
        self.assertEqual(table.item(0,2).text(),'Аударым')

    def test_add_income_transfer_and_edit_delete(self):
        income = next(c for c in self.store.list_categories('income'))
        self.go('transactions')
        transactions = len(self.store.list_transactions())
        draft = {'on_date':self.start,'amount_cents':70_000,'kind':'income','account_id':self.account['id'],
                 'category_id':income['id'],'to_account_id':None,'note':'Test income'}
        with patch('qarjy.window.edit_record',return_value=draft):
            self.click('action_transaction_add_income')
        transfer = draft | {'kind':'transfer','category_id':None,'to_account_id':self.store.list_accounts()[1]['id'],'note':'Test transfer'}
        with patch('qarjy.window.edit_record',return_value=transfer):
            self.click('action_transaction_add_transfer')
        table = self.child(QTableWidget,'recordsTable')
        table.selectRow(0)
        with patch('qarjy.window.edit_record',return_value=transfer|{'note':'Edited transfer'}):
            self.click('action_transaction_edit')
        self.assertTrue(any(r['note']=='Edited transfer' for r in self.store.list_transactions()))
        self.child(QTableWidget,'recordsTable').selectRow(0)
        with patch.object(QMessageBox,'question',return_value=QMessageBox.StandardButton.Yes):
            self.click('action_transaction_delete')
        self.assertEqual(len(self.store.list_transactions()),transactions+1)

    def test_budgets_goals_and_contributions(self):
        self.go('budgets')
        cat = self.store.save_category({'kind':'expense','name':'UI budget category'})
        month = self.window.month
        data = {'month':month,'category_id':cat,'limit_cents':10_000}
        with patch('qarjy.window.edit_record',return_value=data):
            self.click('action_budget_add')
        self.assertTrue(any(r['category_id']==cat for r in self.store.list_budgets(month)))
        self.go('goals')
        with patch('qarjy.window.edit_record',return_value={'name':'UI goal','target_cents':20_000,'due_date':None}):
            self.click('action_goal_add')
        goals = self.store.list_goals()
        index = next(i for i,g in enumerate(goals) if g['name']=='UI goal')
        first_table = next(w for w in self.window.findChildren(QTableWidget,'recordsTable') if w.isVisible() and w.columnCount()==4)
        first_table.selectRow(index)
        with patch('qarjy.window.edit_record',return_value={'amount_cents':5000,'on_date':self.start}):
            self.click('action_goal_contribute')
        self.assertEqual(next(g for g in self.store.list_goals() if g['name']=='UI goal')['saved_cents'],5000)

    def test_accounts_categories_and_recurring(self):
        self.go('accounts')
        with patch('qarjy.window.edit_record',return_value={'name':'UI cash','kind':'cash','opening_cents':0}):
            self.click('action_account_add')
        self.go('categories')
        with patch('qarjy.window.edit_record',return_value={'kind':'expense','name':'UI expense'}):
            self.click('action_category_add')
        self.go('accounts','transactions','recurring')
        account = next(r for r in self.store.list_accounts() if r['name']=='UI cash')
        category = next(r for r in self.store.list_categories('expense') if r['name']=='UI expense')
        rule = {'name':'UI schedule','kind':'expense','amount_cents':400,'account_id':account['id'],'category_id':category['id'],
                'to_account_id':None,'note':'UI scheduled','next_date':self.start,'frequency':'monthly','active':True}
        with patch('qarjy.window.edit_record',return_value=rule):
            self.click('action_recurring_add')
        self.click('action_recurring_apply')
        self.click('action_recurring_apply')
        self.assertEqual(sum(r['note']=='UI scheduled' for r in self.store.list_transactions()),1)

    def test_csv_and_backup_actions(self):
        self.go('settings')
        csv = self.path/'export.csv'
        template = self.path/'template.csv'
        backup = self.path/'backup.sqlite3'
        for key,path in [('action_settings_csv_export',csv),('action_settings_csv_template',template),('action_settings_backup',backup)]:
            with patch.object(QFileDialog,'getSaveFileName',return_value=(str(path),'')):
                self.click(key)
            self.assertTrue(path.is_file(),path.name)
        with sqlite3.connect(backup) as copy:
            self.assertEqual(copy.execute('PRAGMA integrity_check').fetchone(),('ok',))
        count = len(self.store.list_transactions())
        with patch.object(QFileDialog,'getOpenFileName',return_value=(str(csv),'')):
            self.click('action_settings_csv_import')
        self.assertEqual(len(self.store.list_transactions()),2*count)

    def test_themes_and_suggestions(self):
        self.go('settings')
        theme = self.child(QComboBox,'themePicker')
        theme.setCurrentIndex(theme.findData('dark'))
        self.assertEqual(self.window.theme,'dark')
        self.assertEqual(self.settings.value('theme'),'dark')
        self.go('dashboard','assistant')
        for i in range(3):
            self.click(f'action_assistant_suggestion_{i}')
        self.assertEqual(len(self.window.chat),3)


if __name__=='__main__':
    unittest.main()
