"""Native Qt screens and interactions for Qarjy."""
from __future__ import annotations

import html
import sqlite3
from datetime import date
from pathlib import Path

from PySide6.QtCore import QDate, QSettings, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QDateEdit, QFileDialog, QFrame, QHBoxLayout,
    QHeaderView, QLabel, QLineEdit, QMainWindow, QMessageBox, QProgressBar,
    QPushButton, QScrollArea, QSizePolicy, QTableWidget, QTableWidgetItem,
    QTextBrowser, QVBoxLayout, QWidget,
)

from . import __version__, assistant, csvio
from .forms import edit_record
from .routes import LABELS, PRIMARY, SECONDARY, TRANSITIONS
from .style import stylesheet

KINDS = {'income':'Кіріс', 'expense':'Шығыс', 'transfer':'Аударым'}
ACCOUNT_TYPES = {'cash':'Қолма-қол','card':'Карта','bank':'Банк шоты','savings':'Жинақ','other':'Басқа'}
FREQUENCIES = {'weekly':'Апта сайын','monthly':'Ай сайын'}
MONTHS = ('Қаңтар', 'Ақпан', 'Наурыз', 'Сәуір', 'Мамыр', 'Маусым', 'Шілде', 'Тамыз', 'Қыркүйек', 'Қазан', 'Қараша', 'Желтоқсан')
HELP_TEXT = {
    'dashboard':'Қалдық, кіріс, шығыс және айдың басты санаттары',
    'transactions':'Кіріс, шығыс және шоттар арасындағы аударымдар',
    'budgets':'Айлық лимиттер мен санат бойынша қалған сома',
    'goals':'Жинақ мақсатын қойып, оған қанша қосқаныңызды бақылаңыз',
    'accounts':'Ақша сақталатын шоттар және олардың қалдығы',
    'reports':'Таңдалған айдың қаржылық қорытындысы мен санаттар',
    'assistant':'Бюджет, шығын немесе жинақ туралы жергілікті сұрақ-жауап',
    'categories':'Операцияларды қолданылатын санаттарға бөліңіз',
    'recurring':'Тұрақты операцияларға үлгі жасап, мерзімі келгендерін тіркеңіз',
    'settings':'Көрініс, CSV файлдары және дерекқордың сақтық көшірмесі',
}


def money(cents):
    value = int(cents)
    whole, remainder = divmod(abs(value), 100)
    number = f'{whole:,}'.replace(',', '\u00a0')
    tail = f',{remainder:02d}' if remainder else ''
    return f'{"−" if value < 0 else ""}{number}{tail}\u00a0₸'


def text_label(text, role=None):
    widget = QLabel(str(text))
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setWordWrap(True)
    if role:
        widget.setObjectName(role)
    return widget


def make_button(text, name, callback, primary=False):
    button = QPushButton(text)
    button.setObjectName(name)
    button.setProperty('primary', primary)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    button.clicked.connect(callback)
    return button


def card(title=None):
    frame = QFrame()
    frame.setObjectName('card')
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(22,18,22,20)
    layout.setSpacing(12)
    if title:
        layout.addWidget(text_label(title,'cardTitle'))
    return frame, layout


def pack_buttons(*buttons):
    row = QHBoxLayout()
    row.setSpacing(9)
    for button in buttons:
        row.addWidget(button)
    row.addStretch()
    return row


class MainWindow(QMainWindow):
    def __init__(self, store, *, data_path=None, settings=None):
        super().__init__()
        self.store = store
        self.data_path = Path(data_path or getattr(store,'path','qarjy.sqlite3')).absolute()
        self.settings = settings if settings is not None else QSettings('Qarjy','Qarjy')
        self.theme = str(self.settings.value('theme','light'))
        self.current_page = 'dashboard'
        self.chat = []
        self.month = date.today().strftime('%Y-%m')
        self.setWindowTitle(f'Qarjy • Жеке қаржы')
        self.setMinimumSize(960,650)
        self.resize(1440,940)
        self._build_shell()
        self.apply_theme(self.theme)
        self.refresh()

    def _build_shell(self):
        root = QWidget()
        root.setObjectName('appSurface')
        self.setCentralWidget(root)
        shell = QHBoxLayout(root)
        shell.setSpacing(0)
        shell.setContentsMargins(0,0,0,0)
        self.sidebar = QFrame()
        self.sidebar.setObjectName('sidebar')
        self.sidebar.setFixedWidth(242)
        rail = QVBoxLayout(self.sidebar)
        rail.setContentsMargins(19,24,19,19)
        rail.setSpacing(12)
        logo = QHBoxLayout()
        mark = text_label('Q','logoMark')
        mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        mark.setFixedSize(44,44)
        logo.addWidget(mark)
        logo.addWidget(text_label('Qarjy','brand'))
        logo.addStretch()
        rail.addLayout(logo)
        rail.addSpacing(15)
        self.section_name = text_label('','sidebarCurrent')
        rail.addWidget(self.section_name)
        self.menu = QVBoxLayout()
        self.menu.setSpacing(7)
        rail.addLayout(self.menu)
        rail.addStretch()
        rail.addWidget(text_label('Жергілікті дерекқор  ·  KZT','sidebarFoot'))
        shell.addWidget(self.sidebar)
        work = QVBoxLayout()
        work.setContentsMargins(0,0,0,0)
        work.setSpacing(0)
        shell.addLayout(work,1)
        top = QFrame()
        top.setObjectName('topbar')
        toolbar = QHBoxLayout(top)
        toolbar.setContentsMargins(27,13,29,13)
        toolbar.addWidget(text_label('Жеке қаржы','topbarTitle'))
        toolbar.addStretch()
        toolbar.addWidget(text_label('Есептік ай','secondary'))
        self.period = QDateEdit(QDate.currentDate())
        self.period.setObjectName('monthPicker')
        self.period.setDisplayFormat('MMMM yyyy')
        self.period.setDateRange(QDate(1970,1,1),QDate(9998,12,31))
        self.period.setAccessibleName('Есептік ай')
        self.period.dateChanged.connect(self._change_month)
        self.period.setMinimumWidth(163)
        toolbar.addWidget(self.period)
        work.addWidget(top)
        self.scroll = QScrollArea()
        self.scroll.setObjectName('pageScroll')
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        work.addWidget(self.scroll,1)
        self.status = text_label('','statusText')
        self.status.setContentsMargins(28,6,28,9)
        work.addWidget(self.status)

    def _change_month(self, value):
        month = value.toString('yyyy-MM')
        if month != self.month:
            self.month = month
            self.refresh()

    def apply_theme(self, name):
        self.theme = 'dark' if name == 'dark' else 'light'
        self.setStyleSheet(stylesheet(self.theme))
        self.settings.setValue('theme',self.theme)

    def navigate(self, page):
        if page not in TRANSITIONS[self.current_page]:
            return False
        self.current_page = page
        self.status.clear()
        self.refresh()
        return True

    def _replace_menu(self):
        while self.menu.count():
            widget = self.menu.takeAt(0).widget()
            if widget is not None:
                widget.hide()
                widget.deleteLater()
        self.section_name.setText(LABELS[self.current_page].upper())
        route_labels = TRANSITIONS[self.current_page]
        menu_order = tuple(PRIMARY) + tuple(SECONDARY)
        for key in menu_order:
            if key == self.current_page and key in PRIMARY:
                current = text_label(LABELS[key],'currentNav')
                current.setContentsMargins(11,10,11,10)
                self.menu.addWidget(current)
            elif key in route_labels:
                link = make_button(route_labels[key],f'go_{key}',lambda checked=False,target=key:self.navigate(target))
                link.setProperty('navigation',True)
                self.menu.addWidget(link)

    def refresh(self):
        self._replace_menu()
        old = self.scroll.takeWidget()
        if old is not None:
            old.hide()
            old.deleteLater()
        frame = QWidget()
        frame.setObjectName(f'page_{self.current_page}')
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(29,25,29,32)
        layout.setSpacing(18)
        title_group = QVBoxLayout()
        title_group.setSpacing(6)
        title_group.addWidget(text_label(LABELS[self.current_page],'pageTitle'))
        title_group.addWidget(text_label(HELP_TEXT[self.current_page],'secondary'))
        layout.addLayout(title_group)
        getattr(self,f'_page_{self.current_page}')(layout)
        layout.addStretch(1)
        self.scroll.setWidget(frame)
        self.scroll.verticalScrollBar().setValue(0)

    def _table(self, headers, rows, *, expandable=0):
        table = QTableWidget(0,len(headers))
        table.setObjectName('recordsTable')
        table.setHorizontalHeaderLabels(headers)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setAlternatingRowColors(True)
        table.verticalHeader().hide()
        table.verticalHeader().setDefaultSectionSize(39)
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        table.horizontalHeader().setSectionResizeMode(expandable,QHeaderView.ResizeMode.Stretch)
        table.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Preferred)
        self._fill_table(table,rows)
        return table

    @staticmethod
    def _fill_table(table, rows):
        table.clearContents()
        table.setRowCount(len(rows))
        for index,(item_id, cells) in enumerate(rows):
            for col, item in enumerate(cells):
                value = QTableWidgetItem(str(item if item is not None else '—'))
                value.setData(Qt.ItemDataRole.UserRole,item_id)
                value.setToolTip(value.text())
                table.setItem(index,col,value)
        table.setMinimumHeight(65+min(9,max(2,len(rows)))*39)

    @staticmethod
    def _selected(table):
        row = table.currentRow()
        field = table.item(row,0) if row >= 0 else None
        return field.data(Qt.ItemDataRole.UserRole) if field is not None else None

    def _stat(self, title, value, *, hero=False):
        block, body = card()
        block.setProperty('hero',hero)
        body.addWidget(text_label(title,'statLabel'))
        body.addWidget(text_label(value,'statValue'))
        return block

    def _month_title(self):
        year, month = self.month.split('-')
        return f'{MONTHS[int(month)-1]} {year}'

    def _date_limits(self):
        first = date.fromisoformat(self.month+'-01')
        next_month = QDate(first.year,first.month,1).addMonths(1)
        return first.isoformat(),next_month.addDays(-1).toString('yyyy-MM-dd')

    def _amount_bar(self, layout, name, value, ratio):
        row = QHBoxLayout()
        row.addWidget(text_label(name),1)
        row.addWidget(text_label(value,'secondary'))
        layout.addLayout(row)
        bar = QProgressBar()
        bar.setTextVisible(False)
        bar.setFixedHeight(9)
        bar.setRange(0,100)
        bar.setValue(max(0,min(100,ratio)))
        bar.setAccessibleName(f'{name} · {value}')
        layout.addWidget(bar)

    def _operation(self, callback, message, *, refresh=True):
        try:
            result = callback()
        except (ValueError, OSError, sqlite3.Error) as error:
            QMessageBox.warning(self,'Qarjy',str(error))
            return None
        self.status.setText(message(result) if callable(message) else message)
        if refresh:
            self.refresh()
        return result

    def _edit(self, entity, save, previous=None, defaults=None):
        # Keep form values available for correction when storage rejects input.
        form_defaults = dict(defaults or {})
        identity = previous['id'] if previous else None
        while True:
            data = edit_record(self, entity, self.store, previous, form_defaults)
            if data is None:
                return
            try:
                save(data,identity)
            except (ValueError,sqlite3.Error) as error:
                QMessageBox.warning(self,'Деректерді тексеріңіз',str(error))
                if previous:
                    previous = previous | data
                else:
                    form_defaults.update(data)
                continue
            self.status.setText('Өзгеріс сақталды.')
            self.refresh()
            return

    def _row_actions(self, table, entity, get_record, save, remove):
        def open_selected():
            item_id = self._selected(table)
            if item_id is not None:
                record = get_record(item_id)
                if record:
                    self._edit(entity,save,record)

        def delete_selected():
            item_id = self._selected(table)
            if item_id is None:
                return
            answer = QMessageBox.question(self,'Жазбаны жою','Таңдалған жазбаны жоюды растайсыз ба?',
                                          QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,
                                          QMessageBox.StandardButton.No)
            if answer == QMessageBox.StandardButton.Yes:
                self._operation(lambda:remove(item_id),'Жазба жойылды.')

        edit = make_button('Өңдеу',f'action_{entity}_edit',open_selected)
        delete = make_button('Жою',f'action_{entity}_delete',delete_selected)
        def sync():
            enabled = self._selected(table) is not None
            edit.setEnabled(enabled)
            delete.setEnabled(enabled)
        table.itemSelectionChanged.connect(sync)
        table.cellDoubleClicked.connect(lambda *_:open_selected())
        sync()
        return edit,delete

    def _new_transaction(self, kind):
        self._edit('transaction',self.store.save_transaction,defaults={'kind':kind})

    @staticmethod
    def _transaction_rows(records):
        return [(r['id'],(r['note'] or r['category_name'] or KINDS[r['kind']],r['on_date'],KINDS[r['kind']],
                          r['category_name'] or '—',r['account_name'],r.get('to_account_name') or '—',
                          money(-r['amount_cents'] if r['kind']=='expense' else r['amount_cents']))) for r in records]

    def _page_dashboard(self, layout):
        summary = self.store.monthly_summary(self.month)
        stats = QHBoxLayout()
        stats.addWidget(self._stat('Ай соңындағы қалдық',money(summary['balance_cents']),hero=True),2)
        stats.addWidget(self._stat('Айлық кіріс',money(summary['income_cents'])),1)
        stats.addWidget(self._stat('Айлық шығыс',money(summary['expense_cents'])),1)
        layout.addLayout(stats)
        if not self.store.list_accounts():
            setup, message = card('Алғашқы шот')
            message.addWidget(text_label('Операцияларды бастау үшін қолма-қол ақшаға немесе банк картасына шот ашыңыз. Санаттарды «Шоттар» бөлімінен қосуға болады.','secondary'))
            message.addLayout(pack_buttons(make_button('+ Шот қосу','action_account_add',lambda:self._edit('account',self.store.save_account),True)))
            layout.addWidget(setup)
        layout.addLayout(pack_buttons(make_button('+ Шығын қосу','action_transaction_add_expense',lambda:self._new_transaction('expense'),True),
                                      make_button('+ Кіріс қосу','action_transaction_add_income',lambda:self._new_transaction('income'))))
        start,end = self._date_limits()
        records = self.store.list_transactions(start=start,end=end)[:6]
        left, body = card('Соңғы операциялар')
        if records:
            for r in records:
                line = QHBoxLayout()
                line.addWidget(text_label(r['note'] or r['category_name'] or KINDS[r['kind']]),1)
                line.addWidget(text_label(money(-r['amount_cents'] if r['kind']=='expense' else r['amount_cents']),'statLabel'))
                body.addLayout(line)
        else:
            body.addWidget(text_label('Таңдалған айда операция жоқ.','secondary'))
        body.addStretch()
        right, budget_body = card('Айлық бюджет')
        budgets = self.store.list_budgets(self.month)
        if not budgets:
            budget_body.addWidget(text_label('Лимиттерді «Бюджет» бөлімінен қосуға болады.','secondary'))
        for r in budgets[:4]:
            self._amount_bar(budget_body,r['category_name'],f'{money(r["remaining_cents"])} қалды',round(100*r['spent_cents']/r['limit_cents']))
        budget_body.addStretch()
        overview = QHBoxLayout()
        overview.setSpacing(15)
        overview.addWidget(left,3)
        overview.addWidget(right,2)
        layout.addLayout(overview)

    def _page_transactions(self, layout):
        filters = QHBoxLayout()
        query = QLineEdit()
        query.setObjectName('transactionSearch')
        query.setPlaceholderText('Жазба, санат немесе шот бойынша іздеу')
        query.setClearButtonEnabled(True)
        types = QComboBox()
        types.setObjectName('transactionKindFilter')
        types.addItem('Барлық түр',None)
        for key,label in KINDS.items():
            types.addItem(label,key)
        accounts = QComboBox()
        accounts.setObjectName('transactionAccountFilter')
        accounts.addItem('Барлық шот',None)
        for r in self.store.list_accounts():
            accounts.addItem(r['name'],r['id'])
        span = QComboBox()
        span.setObjectName('transactionMonthFilter')
        span.addItems((self._month_title(),'Барлық кезең'))
        for widget in (query,types,accounts,span):
            filters.addWidget(widget,1 if widget is query else 0)
        layout.addLayout(filters)
        table = self._table(['Жазба','Күні','Түрі','Санат','Шот','Алушы шот','Сома'],[])
        empty = text_label('Көрсетілген сүзгі бойынша операция жоқ.','secondary')
        def populate():
            start,end = self._date_limits() if span.currentIndex()==0 else (None,None)
            records = self.store.list_transactions(kind=types.currentData(),account_id=accounts.currentData(),start=start,end=end,search=query.text())
            self._fill_table(table,self._transaction_rows(records))
            empty.setVisible(not records)
        query.textChanged.connect(populate)
        for combo in (types,accounts,span):
            combo.currentIndexChanged.connect(populate)
        change,delete = self._row_actions(table,'transaction',self.store.get_transaction,self.store.save_transaction,self.store.delete_transaction)
        layout.addLayout(pack_buttons(*[make_button(label,f'action_transaction_add_{kind}',lambda checked=False,value=kind:self._new_transaction(value),kind=='expense')
                                        for kind,label in (('expense','+ Шығын'),('income','+ Кіріс'),('transfer','+ Аударым'))],change,delete))
        populate()
        layout.addWidget(table)
        layout.addWidget(empty)

    def _list_page(self, layout, entity, rows, headers, values, save, delete, *, defaults=None, extra=None):
        by_id = {record['id']:record for record in rows}
        table = self._table(headers,[(r['id'],values(r)) for r in rows])
        add = make_button('+ Қосу',f'action_{entity}_add',lambda:self._edit(entity,save,defaults=defaults),True)
        change,remove = self._row_actions(table,entity,by_id.get,save,delete)
        actions = [add,change,remove]
        if extra:
            actions.extend(extra(table,by_id))
        layout.addLayout(pack_buttons(*actions))
        layout.addWidget(table)
        if not rows:
            layout.addWidget(text_label('Тізім бос. Жаңа жазба қосуға болады.','secondary'))
        return table

    def _page_budgets(self, layout):
        rows = self.store.list_budgets(self.month)
        self._list_page(layout,'budget',rows,['Санат','Айлық лимит','Жұмсалды','Қалды','Күйі'],
                        lambda r:(r['category_name'],money(r['limit_cents']),money(r['spent_cents']),money(r['remaining_cents']),
                                  'Лимиттен асты' if r['remaining_cents']<0 else 'Лимит ішінде'),
                        self.store.save_budget,self.store.delete_budget,defaults={'month':self.month})
        if rows:
            block, body = card('Лимиттердің орындалуы')
            for row in rows:
                ratio = round(100*row['spent_cents']/row['limit_cents'])
                self._amount_bar(body,row['category_name'],f'{ratio}%',ratio)
            layout.addWidget(block)

    def _page_goals(self, layout):
        rows = self.store.list_goals()
        detail, detail_body = card('Таңдалған мақсаттың жарналары')
        contributions = self._table(['Күні','Сома'],[])
        detail_body.addWidget(text_label('Жарналар мақсат бойынша бөлек есептеледі.','secondary'))
        detail_body.addWidget(contributions)
        def tools(table, values):
            def add_contribution():
                identity = self._selected(table)
                if identity is None:
                    return
                data = edit_record(self,'contribution',self.store)
                if data:
                    self._operation(lambda:self.store.add_contribution(identity,data['amount_cents'],data['on_date']),'Жарна сақталды.')
            action = make_button('+ Жарна','action_goal_contribute',add_contribution)
            def sync():
                identity = self._selected(table)
                action.setEnabled(identity is not None)
                records = self.store.list_contributions(identity) if identity is not None else []
                self._fill_table(contributions,[(r['id'],(r['on_date'],money(r['amount_cents']))) for r in records])
            table.itemSelectionChanged.connect(sync)
            sync()
            return [action]
        self._list_page(layout,'goal',rows,['Мақсат','Жиналды','Мақсат сомасы','Мерзімі'],
                        lambda r:(r['name'],money(r['saved_cents']),money(r['target_cents']),r.get('due_date') or '—'),
                        self.store.save_goal,self.store.delete_goal,extra=tools)
        layout.addWidget(detail)

    def _page_accounts(self, layout):
        rows = self.store.list_accounts()
        self._list_page(layout,'account',rows,['Шот атауы','Түрі','Бастапқы сома','Ағымдағы қалдық'],
                        lambda r:(r['name'],ACCOUNT_TYPES.get(r['kind'],r['kind']),money(r['opening_cents']),money(r['balance_cents'])),
                        self.store.save_account,self.store.delete_account)

    def _page_categories(self, layout):
        self._list_page(layout,'category',self.store.list_categories(),['Атауы','Түрі'],
                        lambda r:(r['name'],KINDS[r['kind']]),self.store.save_category,self.store.delete_category)

    def _page_recurring(self, layout):
        self._list_page(layout,'recurring',self.store.list_recurring(),['Атауы','Түрі','Сома','Жиілік','Келесі күні','Күйі'],
                        lambda r:(r['name'],KINDS[r['kind']],money(r['amount_cents']),FREQUENCIES[r['frequency']],r['next_date'],
                                  'Белсенді' if r['active'] else 'Тоқтатылған'),self.store.save_recurring,self.store.delete_recurring,
                        extra=lambda table,records:[make_button('Мерзімі келгенін тіркеу','action_recurring_apply',
                          lambda:self._operation(lambda:self.store.apply_recurring(date.today().isoformat()),lambda n:f'{n} операция тіркелді.'))])

    def _page_reports(self, layout):
        data = self.store.monthly_summary(self.month)
        stats = QHBoxLayout()
        for title,key in (('Кіріс','income_cents'),('Шығыс','expense_cents'),('Таза өзгеріс','net_cents')):
            stats.addWidget(self._stat(title,money(data[key])))
        layout.addLayout(stats)
        details = QHBoxLayout()
        for kind in ('expense','income'):
            panel, body = card(f'{KINDS[kind]} санаттары · {self._month_title()}')
            rows = self.store.category_totals(self.month,kind=kind)
            total = sum(r['amount_cents'] for r in rows)
            for r in rows:
                self._amount_bar(body,r['category_name'],money(r['amount_cents']),round(100*r['amount_cents']/total) if total else 0)
            if not rows:
                body.addWidget(text_label('Таңдалған айда дерек жоқ.','secondary'))
            body.addStretch()
            details.addWidget(panel,1)
        layout.addLayout(details)
        year,month = map(int,self.month.split('-'))
        previous = QDate(year,month,1).addMonths(-1).toString('yyyy-MM')
        old = self.store.monthly_summary(previous)
        comparison, body = card('Өткен аймен салыстыру')
        rows = [(key,(title,money(old[key]),money(data[key]),money(data[key]-old[key])))
                for title,key in (('Кіріс','income_cents'),('Шығыс','expense_cents'))]
        body.addWidget(self._table(['Көрсеткіш','Өткен ай','Таңдалған ай','Айырма'],rows))
        layout.addWidget(comparison)

    def _page_assistant(self, layout):
        panel, body = card('Qarjy көмекшісі')
        body.addWidget(text_label(f'Есептік ай · {self._month_title()}','secondary'))
        transcript = QTextBrowser()
        transcript.setObjectName('assistantTranscript')
        transcript.setMinimumHeight(295)
        transcript.setOpenLinks(False)
        prompt = QLineEdit()
        prompt.setObjectName('assistantQuestion')
        prompt.setPlaceholderText('Мысалы, «Азық-түлікке қанша қалды?»')
        def draw_chat():
            if not self.chat:
                transcript.setPlainText('Сәлем! Кіріс, шығыс, бюджет және жинақ туралы сұрай аласыз.')
            else:
                blocks = []
                for question,reply in self.chat:
                    question = html.escape(question).replace('\n','<br>')
                    reply = html.escape(reply).replace('\n','<br>')
                    blocks.append(f'<p><b>Сіз</b><br>{question}</p><p><b>Qarjy</b><br>{reply}</p>')
                transcript.setHtml(''.join(blocks))
                transcript.verticalScrollBar().setValue(transcript.verticalScrollBar().maximum())
        def submit(question):
            cleaned = question.strip()
            if not cleaned:
                return
            try:
                reply = assistant.answer(self.store,cleaned,self.month)
            except (ValueError,sqlite3.Error) as error:
                QMessageBox.warning(self,'Qarjy',str(error))
                return
            self.chat.append((cleaned,reply))
            prompt.clear()
            draw_chat()
        def clear_chat():
            self.chat.clear()
            draw_chat()
        draw_chat()
        body.addWidget(transcript)
        chips = QHBoxLayout()
        short_prompts = ('Айлық шығын', 'Қалған бюджет', 'Өткен аймен салыстыру')
        for i,(caption,question) in enumerate(zip(short_prompts,assistant.SUGGESTIONS)):
            suggestion = make_button(caption,f'action_assistant_suggestion_{i}',lambda checked=False,q=question:submit(q))
            suggestion.setToolTip(question)
            suggestion.setAccessibleName(question)
            chips.addWidget(suggestion)
        body.addLayout(chips)
        entry = QHBoxLayout()
        entry.addWidget(prompt,1)
        send = make_button('Жіберу','action_assistant_send',lambda:submit(prompt.text()),True)
        send.setEnabled(False)
        prompt.textChanged.connect(lambda value:send.setEnabled(bool(value.strip())))
        prompt.returnPressed.connect(lambda:submit(prompt.text()))
        entry.addWidget(send)
        entry.addWidget(make_button('Тазарту','action_assistant_clear',clear_chat))
        body.addLayout(entry)
        layout.addWidget(panel)

    def _save_file(self, title, filename, types):
        return QFileDialog.getSaveFileName(self,title,filename,types)[0]

    def _page_settings(self, layout):
        appearance, body = card('Көрініс')
        options = QComboBox()
        options.setObjectName('themePicker')
        options.addItem('Ашық','light')
        options.addItem('Күңгірт','dark')
        options.setCurrentIndex(options.findData(self.theme))
        options.currentIndexChanged.connect(lambda _:self.apply_theme(options.currentData()))
        body.addWidget(options)
        layout.addWidget(appearance)
        actions, body = card('Деректер мен файлдар')
        body.addWidget(text_label(str(self.data_path),'secondary'))
        def export():
            path = self._save_file('Операцияларды экспорттау','qarjy-transactions.csv','CSV (*.csv)')
            if path:
                self._operation(lambda:csvio.export_csv(self.store,path),lambda n:f'{n} операция экспортталды.',refresh=False)
        def upload():
            path = QFileDialog.getOpenFileName(self,'Операцияларды импорттау','','CSV (*.csv)')[0]
            if path:
                self._operation(lambda:csvio.import_csv(self.store,path),lambda n:f'{n} операция импортталды.',refresh=False)
        def template():
            path = self._save_file('CSV үлгісін сақтау','qarjy-template.csv','CSV (*.csv)')
            if path:
                self._operation(lambda:csvio.export_csv_template(path),'CSV үлгісі сақталды.',refresh=False)
        def backup():
            path = self._save_file('Сақтық көшірме','qarjy-backup.sqlite3','SQLite (*.sqlite3)')
            if path:
                self._operation(lambda:self.store.backup_to(path),'Дерекқордың сақтық көшірмесі сақталды.',refresh=False)
        def open_folder():
            if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.data_path.parent))):
                self.status.setText('Деректер қалтасын жүйелік файл менеджерінен ашыңыз.')
        body.addLayout(pack_buttons(make_button('CSV импорт','action_settings_csv_import',upload,True),
                                    make_button('CSV экспорт','action_settings_csv_export',export),
                                    make_button('CSV үлгісі','action_settings_csv_template',template)))
        body.addLayout(pack_buttons(make_button('Сақтық көшірме','action_settings_backup',backup),
                                    make_button('Деректер қалтасы','action_settings_folder',open_folder)))
        layout.addWidget(actions)
        layout.addWidget(text_label(f'Qarjy {__version__} · Тұжырымдама авторлары Қойшыбек Алибек және Қувандық Арғын','secondary'))
