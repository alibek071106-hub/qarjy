"""Reusable, validated Kazakh-language editors for Qarjy records."""
from __future__ import annotations

from PySide6.QtCore import QDate, QLocale, Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDialog,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

ENTITY_NAMES = {
    "transaction": "Операция",
    "account": "Шот",
    "category": "Санат",
    "budget": "Бюджет",
    "goal": "Жинақ мақсаты",
    "recurring": "Қайталанатын операция",
    "contribution": "Жарна",
}
KINDS = (("Шығыс", "expense"), ("Кіріс", "income"), ("Аударым", "transfer"))
ACCOUNT_KINDS = (
    ("Қолма-қол", "cash"),
    ("Карта", "card"),
    ("Банк шоты", "bank"),
    ("Жинақ", "savings"),
)
FREQUENCIES = (("Ай сайын", "monthly"), ("Апта сайын", "weekly"))

FIELD_LABELS = {
    "name": "Атауы",
    "kind": "Түрі",
    "on_date": "Күні",
    "amount_cents": "Сомасы",
    "account_id": "Шот",
    "to_account_id": "Алушы шот",
    "category_id": "Санат",
    "note": "Сипаттама",
    "opening_cents": "Бастапқы қалдық",
    "month": "Айы",
    "limit_cents": "Лимит",
    "target_cents": "Мақсат сомасы",
    "due_date": "Жинақтау мерзімі",
    "next_date": "Келесі күні",
    "frequency": "Қайталану жиілігі",
    "active": "Күйі",
}
MONEY_MAX = 9_999_999_999.99
KAZAKH = QLocale("kk_KZ")


class FieldError(ValueError):
    """An input error that can return keyboard focus to the relevant field."""

    def __init__(self, field, message):
        super().__init__(message)
        self.field = field


class RecordDialog(QDialog):
    def __init__(self, parent, entity, store, existing=None, defaults=None):
        super().__init__(parent)
        if entity not in ENTITY_NAMES:
            raise ValueError(f"Unknown record type: {entity}")

        self.entity = entity
        self._values = {**(defaults or {}), **(existing or {})}
        self.fields = {}
        self._accounts = []
        self._categories = {"income": [], "expense": []}
        self._remembered_categories = {}
        self._remembered_recipient = self._values.get("to_account_id")
        self._visible_kind = None
        self._optional_date = None

        self.setObjectName("recordDialog")
        self.setModal(True)
        self.setMinimumWidth(510)
        self.setLocale(KAZAKH)
        title = f"{ENTITY_NAMES[entity]} · {'өңдеу' if existing is not None else 'қосу'}"
        self.setWindowTitle(title)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(16)
        heading = QLabel(title)
        heading.setObjectName("dialogTitle")
        layout.addWidget(heading)

        self.form = QFormLayout()
        self.form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.DontWrapRows)
        self.form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.form.setFormAlignment(Qt.AlignmentFlag.AlignTop)
        self.form.setHorizontalSpacing(18)
        self.form.setVerticalSpacing(11)
        layout.addLayout(self.form)

        if entity in {"transaction", "recurring"}:
            self._accounts = self._choices(store.list_accounts())
        if entity in {"transaction", "budget", "recurring"}:
            for row in store.list_categories():
                if row["kind"] in self._categories:
                    self._categories[row["kind"]].append((row["name"], row["id"]))

        builders = {
            "transaction": self._operation_fields,
            "account": self._account_fields,
            "category": self._category_fields,
            "budget": self._budget_fields,
            "goal": self._goal_fields,
            "recurring": self._operation_fields,
            "contribution": self._contribution_fields,
        }
        builders[entity]()

        self._error = QLabel()
        self._error.setObjectName("formError")
        self._error.setWordWrap(True)
        self._error.hide()
        layout.addWidget(self._error)

        actions = QHBoxLayout()
        actions.setSpacing(10)
        actions.addStretch()
        cancel = QPushButton("Бас тарту")
        cancel.setObjectName("cancelButton")
        cancel.clicked.connect(self.reject)
        actions.addWidget(cancel)
        save = QPushButton("Сақтау")
        save.setObjectName("saveButton")
        save.setDefault(True)
        save.clicked.connect(self.accept)
        actions.addWidget(save)
        layout.addLayout(actions)

        first = next(iter(self.fields.values()))
        first.setFocus(Qt.FocusReason.TabFocusReason)

    @staticmethod
    def _choices(records):
        return [(row["name"], row["id"]) for row in records]

    def _add(self, key, field, *, row_field=None):
        field.setObjectName(f"field_{key}")
        field.setAccessibleName(FIELD_LABELS[key])
        self.fields[key] = field
        label = QLabel(FIELD_LABELS[key])
        label.setBuddy(field)
        self.form.addRow(label, field if row_field is None else row_field)
        return field

    def _line(self, key, placeholder="", maximum=160):
        field = QLineEdit(str(self._values.get(key) or ""))
        field.setPlaceholderText(placeholder)
        field.setMaxLength(maximum * 2)
        return self._add(key, field)

    @staticmethod
    def _fill_combo(field, choices, value, placeholder=None):
        was_blocked = field.blockSignals(True)
        field.clear()
        if placeholder is not None:
            field.addItem(placeholder, None)
        for label, data in choices:
            field.addItem(label, data)
        index = field.findData(value)
        field.setCurrentIndex(index if index >= 0 else (0 if field.count() else -1))
        field.blockSignals(was_blocked)

    def _combo(self, key, choices, initial=None, placeholder=None):
        field = QComboBox()
        value = self._values.get(key, initial)
        self._fill_combo(field, choices, value, placeholder)
        return self._add(key, field)

    def _money(self, key, signed=False):
        field = QDoubleSpinBox()
        field.setDecimals(2)
        field.setRange(-MONEY_MAX if signed else 0, MONEY_MAX)
        field.setSingleStep(100)
        field.setSuffix(" ₸")
        field.setLocale(KAZAKH)
        field.setGroupSeparatorShown(True)
        field.setKeyboardTracking(False)
        field.lineEdit().setTextMargins(9, 0, 3, 0)
        field.setValue((self._values.get(key) or 0)/100)
        return self._add(key, field)

    def _date_widget(self, key):
        value = str(self._values.get(key) or "")
        date = QDate.fromString(value + "-01" if key == "month" else value, Qt.DateFormat.ISODate)
        field = QDateEdit()
        field.setMinimumDate(QDate(1, 1, 1))
        field.setMaximumDate(QDate(9999, 12, 31))
        field.setDate(date if date.isValid() else QDate.currentDate())
        field.setCalendarPopup(True)
        field.setDisplayFormat("yyyy-MM" if key == "month" else "dd.MM.yyyy")
        return field

    def _date(self, key, optional=False):
        field = self._date_widget(key)
        if not optional:
            return self._add(key, field)

        enabled = QCheckBox("Күнді таңдау")
        enabled.setObjectName("enableDueDate")
        enabled.setChecked(bool(self._values.get(key)))
        enabled.toggled.connect(field.setEnabled)
        field.setEnabled(enabled.isChecked())
        self._optional_date = enabled
        row = QWidget()
        row_layout = QHBoxLayout(row)
        row_layout.setContentsMargins(0, 0, 0, 0)
        row_layout.setSpacing(8)
        row_layout.addWidget(enabled)
        row_layout.addWidget(field, 1)
        self._add(key, field, row_field=row)
        QWidget.setTabOrder(enabled, field)
        return field

    def _account_fields(self):
        self._line("name", "Мысалы, күнделікті карта", 100)
        kind = self._combo("kind", ACCOUNT_KINDS, "cash")
        kind.setEditable(True)
        kind.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        kind.lineEdit().setMaxLength(160)
        value = self._values.get("kind")
        if value and kind.findData(value) < 0:
            kind.addItem(str(value), value)
            kind.setCurrentIndex(kind.count() - 1)
        self._money("opening_cents", signed=True)

    def _category_fields(self):
        self._line("name", "Мысалы, азық-түлік", 100)
        self._combo("kind", KINDS[:2], "expense")

    def _budget_fields(self):
        self._date("month")
        self._combo("category_id", self._categories["expense"], placeholder="Санатты таңдаңыз")
        self._money("limit_cents")

    def _goal_fields(self):
        self._line("name", "Мысалы, ноутбук алу", 100)
        self._money("target_cents")
        self._date("due_date", optional=True)

    def _contribution_fields(self):
        self._money("amount_cents")
        self._date("on_date")

    def _operation_fields(self):
        recurring = self.entity == "recurring"
        if recurring:
            self._line("name", "Мысалы, интернет төлемі", 100)
        self._combo("kind", KINDS, "expense")
        self._money("amount_cents")
        self._combo("account_id", self._accounts, placeholder="Шотты таңдаңыз")
        self._combo("to_account_id", (), placeholder="Алушы шотты таңдаңыз")
        self._combo("category_id", (), placeholder="Санатты таңдаңыз")
        self._date("next_date" if recurring else "on_date")
        self._line("note", "Қосымша ақпарат", 600)
        if recurring:
            self._combo("frequency", FREQUENCIES, "monthly")
            active = QCheckBox("Белсенді")
            active.setChecked(bool(self._values.get("active", True)))
            self._add("active", active)

        kind = self.fields["kind"].currentData()
        self._remembered_categories[kind] = self._values.get("category_id")
        self.fields["kind"].currentIndexChanged.connect(self._update_operation_kind)
        self.fields["account_id"].currentIndexChanged.connect(self._update_recipient)
        self.fields["to_account_id"].currentIndexChanged.connect(self._remember_recipient)
        self._update_operation_kind()

    def _remember_recipient(self):
        self._remembered_recipient = self.fields["to_account_id"].currentData()

    def _update_recipient(self):
        source = self.fields["account_id"].currentData()
        recipients = [(label, account) for label, account in self._accounts if account != source]
        if self._remembered_recipient == source:
            self._remembered_recipient = None
        self._fill_combo(
            self.fields["to_account_id"], recipients, self._remembered_recipient,
            "Алушы шотты таңдаңыз",
        )

    def _update_operation_kind(self):
        kind = self.fields["kind"].currentData()
        category = self.fields["category_id"]
        recipient = self.fields["to_account_id"]
        if self._visible_kind in self._categories:
            self._remembered_categories[self._visible_kind] = category.currentData()
        transfer = kind == "transfer"
        self.form.setRowVisible(category, not transfer)
        self.form.setRowVisible(recipient, transfer)
        if transfer:
            self._update_recipient()
        else:
            self._fill_combo(
                category, self._categories[kind], self._remembered_categories.get(kind),
                "Санатты таңдаңыз",
            )
        self._visible_kind = kind
        self.layout().activate()
        if self.isVisible():
            self.adjustSize()

    def _required(self, key, value, message):
        if value is None or value == "":
            raise FieldError(key, message)
        return value

    def _name(self):
        name = self._checked_text("name", self.fields["name"].text(), 100)
        return self._required("name", name, "Атауын енгізіңіз.")

    @staticmethod
    def _checked_text(key, value, maximum):
        value = value.strip()
        label = FIELD_LABELS[key]
        if "\x00" in value:
            raise FieldError(key, f"{label} өрісінде жарамсыз таңба бар.")
        if len(value) > maximum:
            raise FieldError(key, f"{label} өрісі {maximum} таңбадан аспауы керек.")
        return value

    def _selected(self, key, message):
        return self._required(key, self.fields[key].currentData(), message)

    def _cents(self, key, positive=True):
        field = self.fields[key]
        field.interpretText()
        amount = round(field.value()*100)
        if positive and amount <= 0:
            raise FieldError(key, f"{FIELD_LABELS[key]} нөлден үлкен болуы керек.")
        return amount

    def _iso_date(self, key):
        field = self.fields[key]
        field.interpretText()
        date = field.date()
        if key == "month":
            return f"{date.year():04}-{date.month():02}"
        return date.toString(Qt.DateFormat.ISODate)

    def _operation_payload(self):
        kind = self.fields["kind"].currentData()
        amount = self._cents("amount_cents")
        account = self._selected("account_id", "Шотты таңдаңыз.")
        result = {
            "kind": kind,
            "amount_cents": amount,
            "account_id": account,
            "to_account_id": None,
            "category_id": None,
            "note": self._checked_text("note", self.fields["note"].text(), 600),
        }
        if kind == "transfer":
            result["to_account_id"] = self._selected("to_account_id", "Алушы шотты таңдаңыз.")
        else:
            result["category_id"] = self._selected("category_id", "Санатты таңдаңыз.")
        if self.entity == "recurring":
            return {
                **result,
                "name": self._name(),
                "next_date": self._iso_date("next_date"),
                "frequency": self.fields["frequency"].currentData(),
                "active": self.fields["active"].isChecked(),
            }
        result["on_date"] = self._iso_date("on_date")
        return result

    def payload(self) -> dict:
        """Return a validated record using integer cents and ISO dates."""
        entity = self.entity
        if entity in {"transaction", "recurring"}:
            return self._operation_payload()
        if entity == "account":
            kind = self.fields["kind"]
            text = self._checked_text("kind", kind.currentText(), 80)
            index = kind.currentIndex()
            kind_value = kind.itemData(index) if index >= 0 and kind.itemText(index) == text else text
            return {
                "name": self._name(),
                "kind": self._required("kind", kind_value, "Шоттың түрін енгізіңіз."),
                "opening_cents": self._cents("opening_cents", positive=False),
            }
        if entity == "category":
            return {"name": self._name(), "kind": self.fields["kind"].currentData()}
        if entity == "budget":
            return {
                "month": self._iso_date("month"),
                "category_id": self._selected("category_id", "Санатты таңдаңыз."),
                "limit_cents": self._cents("limit_cents"),
            }
        if entity == "goal":
            return {
                "name": self._name(),
                "target_cents": self._cents("target_cents"),
                "due_date": self._iso_date("due_date") if self._optional_date.isChecked() else None,
            }
        return {"amount_cents": self._cents("amount_cents"), "on_date": self._iso_date("on_date")}

    def accept(self):
        try:
            self.payload()
        except FieldError as exc:
            self._error.setText(str(exc))
            self._error.show()
            self.fields[exc.field].setFocus(Qt.FocusReason.OtherFocusReason)
            self.adjustSize()
            return
        super().accept()


def edit_record(parent, entity, store, existing=None, defaults=None) -> dict | None:
    dialog = RecordDialog(parent, entity, store, existing=existing, defaults=defaults)
    if dialog.exec() == QDialog.DialogCode.Accepted:
        return dialog.payload()
    return None
