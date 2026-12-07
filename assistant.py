"""Read-only Qarjy summaries with a local, deterministic question matcher.

Supported questions cover a selected month's income, spending, category totals,
and budgets, including comparison with the previous month. Current account
balances, savings goals, and active recurring schedules are also available.
Questions can be in Kazakh, Russian, or English. A YYYY-MM in the question
overrides the selected month and comparisons accept two explicit months.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import date

SUGGESTIONS = (
    "Осы айда қанша жұмсадым?",
    "Бюджетте қанша қалды?",
    "Шығынды өткен аймен салыстыр",
    "Қай санатқа ең көп жұмсадым?",
    "Шоттарымда қанша ақша бар?",
    "Жинақ мақсаттарым қандай?",
)

_TERMS = {
    "comparison": (
        "салыстыр*", "айырмашылық*", "қарағанда", "сравн*", "разниц*", "чем в",
        "compar*", "difference", "vs", "versus",
    ),
    "previous": ("өткен ай*", "алдыңғы ай*", "прошл* месяц*", "предыдущ* месяц*", "last month", "previous month"),
    "expense": ("шығын*", "шығыс*", "жұмса*", "расход*", "потрат*", "трат*", "spend*", "spent", "expense*"),
    "income": ("кіріс*", "табыс*", "доход*", "заработ*", "income", "earn*"),
    "named_expense": ("spent on", "spend* on", "расход* на", "потрат* на"),
    "budget": ("бюджет*", "лимит*", "budget*", "limit*"),
    "remaining": ("қалды*", "қалған*", "остал*", "remaining", "left"),
    "breakdown": ("санат*", "категор*", "categor*", "breakdown", "қайда кет*", "куда ушл*", "biggest", "most", "top", "ең көп", "больше всего"),
    "accounts": ("баланс*", "шот*", "счет*", "account*", "balance*", "қолма қол", "наличн*", "cash"),
    "account_noun": ("шот*", "счет*", "account*"),
    "goals": ("мақсат*", "жинақ*", "накоп*", "цель", "цели", "целям", "сбереж*", "sav*", "goal*"),
    "recurring": ("қайталан*", "жазылым*", "регуляр*", "повтор*", "подписк*", "recurr*", "subscription*"),
    "overview": ("қорытынды*", "шолу", "сводк*", "итог*", "summary", "overview"),
    "advice": ("кеңес бер*", "инвестици*", "қалай инвестицияла*", "совет*", "посовет*", "invest*", "recommend*", "should i"),
}

_MESSAGES = {
    "kk": {
        "unknown": "Мен тіркелген шығынды, кірісті, санат бюджетін, шоттарды, жинақ мақсаттарын және қайталанатын операцияларды көрсете аламын. «Осы айда қанша жұмсадым?» деп сұрап көріңіз.",
        "month": "Айды ЖЖЖЖ-АА пішімінде көрсетіңіз.",
        "spending": "{month} айындағы шығын: {amount}.",
        "income": "{month} айындағы кіріс: {amount}.",
        "overview": "{month} айының қорытындысы\nКіріс: {income}\nШығын: {expense}\nАйырма: {net}",
        "category": "{month} · {name}: {amount}",
        "breakdown": "{month} · {heading} санаттар бойынша",
        "no_categories": "{month} айында бұл санаттар бойынша операция тіркелмеген.",
        "expense_heading": "Шығын",
        "income_heading": "Кіріс",
        "comparison": "{heading}\n{month}: {amount}\n{previous}: {earlier}\nАйырма: {difference}",
        "budget": "{month} · белгіленген санат бюджеттері",
        "no_budget": "{month} айына{category} бюджет белгіленбеген.",
        "for_category": " «{name}» санаты бойынша",
        "budget_row": "{name} · лимит {limit} · жұмсалғаны {spent} · қалдығы {remaining}",
        "budget_total": "Жалпы · лимит {limit} · жұмсалғаны {spent} · қалдығы {remaining}",
        "accounts": "Шоттардың ағымдағы қалдығы",
        "no_accounts": "Шоттар әлі қосылмаған.",
        "account_total": "Жалпы қалдық: {amount}",
        "goals": "Жинақ мақсаттары",
        "no_goals": "Жинақ мақсаты әлі қосылмаған.",
        "goal": "{name} · жиналғаны {saved} / {target} · қалды {remaining}",
        "recurring": "Белсенді қайталанатын операциялар: {count}",
        "no_recurring": "Белсенді қайталанатын операциялар жоқ.",
        "recurring_row": "{name} · {amount} · келесі күні {next_date}",
        "more": "Тағы {count}.",
    },
    "ru": {
        "unknown": "Я могу показать записанные расходы, доходы, бюджеты категорий, счета, накопительные цели и регулярные операции. Попробуйте «Сколько я потратил в этом месяце?»",
        "month": "Укажите месяц в формате ГГГГ-ММ.",
        "spending": "Расходы за {month}: {amount}.",
        "income": "Доходы за {month}: {amount}.",
        "overview": "Итоги за {month}\nДоходы: {income}\nРасходы: {expense}\nРазница: {net}",
        "category": "{month} · {name}: {amount}",
        "breakdown": "{month} · {heading} по категориям",
        "no_categories": "За {month} операций по этим категориям нет.",
        "expense_heading": "Расходы",
        "income_heading": "Доходы",
        "comparison": "{heading}\n{month}: {amount}\n{previous}: {earlier}\nРазница: {difference}",
        "budget": "{month} · бюджеты категорий",
        "no_budget": "На {month} бюджет{category} не задан.",
        "for_category": " категории «{name}»",
        "budget_row": "{name} · лимит {limit} · потрачено {spent} · осталось {remaining}",
        "budget_total": "Всего · лимит {limit} · потрачено {spent} · осталось {remaining}",
        "accounts": "Текущие остатки на счетах",
        "no_accounts": "Счета пока не добавлены.",
        "account_total": "Общий остаток: {amount}",
        "goals": "Цели накоплений",
        "no_goals": "Цели накоплений пока не добавлены.",
        "goal": "{name} · накоплено {saved} / {target} · осталось {remaining}",
        "recurring": "Активных регулярных операций: {count}",
        "no_recurring": "Активных регулярных операций нет.",
        "recurring_row": "{name} · {amount} · следующая дата {next_date}",
        "more": "Ещё {count}.",
    },
    "en": {
        "unknown": "I can summarize recorded spending, income, category budgets, accounts, savings goals, and recurring transactions. Try “How much did I spend this month?”",
        "month": "Enter a month in YYYY-MM format.",
        "spending": "Spending in {month}: {amount}.",
        "income": "Income in {month}: {amount}.",
        "overview": "Summary for {month}\nIncome: {income}\nSpending: {expense}\nNet: {net}",
        "category": "{month} · {name}: {amount}",
        "breakdown": "{month} · {heading} by category",
        "no_categories": "There were no transactions in these categories during {month}.",
        "expense_heading": "Spending",
        "income_heading": "Income",
        "comparison": "{heading}\n{month}: {amount}\n{previous}: {earlier}\nDifference: {difference}",
        "budget": "{month} · configured category budgets",
        "no_budget": "There is no budget{category} for {month}.",
        "for_category": " for the “{name}” category",
        "budget_row": "{name} · limit {limit} · spent {spent} · remaining {remaining}",
        "budget_total": "Total · limit {limit} · spent {spent} · remaining {remaining}",
        "accounts": "Current account balances",
        "no_accounts": "No accounts have been added yet.",
        "account_total": "Total balance: {amount}",
        "goals": "Savings goals",
        "no_goals": "No savings goals have been added yet.",
        "goal": "{name} · saved {saved} / {target} · still needed {remaining}",
        "recurring": "Active recurring transactions: {count}",
        "no_recurring": "There are no active recurring transactions.",
        "recurring_row": "{name} · {amount} · next date {next_date}",
        "more": "{count} more.",
    },
}

_CATEGORY_ALIASES = (
    ("азық түлік", "тамақ", "продукты", "продуктам", "продуктов", "еда", "food", "groceries"),
    ("көлік", "транспорт", "transport", "transportation"),
    ("кафе", "дәмхана", "dining", "dining out", "restaurants"),
    ("тұрғын үй", "жилье", "housing", "rent"),
    ("денсаулық", "здоровье", "health"),
    ("ойын сауық", "развлечения", "entertainment"),
    ("білім", "образование", "education"),
    ("жалақы", "зарплата", "salary", "wages"),
)
_ACCOUNT_ALIASES = (
    ("қолма қол", "наличные", "cash"),
    ("жинақ шоты", "сберегательный счет", "накопительный счет", "savings account"),
    ("банк картасы", "карта", "bank card"),
)
_KAZAKH_ENDING = (
    "ға", "ге", "қа", "ке", "да", "де", "та", "те", "дан", "ден", "тан", "тен",
    "ның", "нің", "дың", "дің", "тың", "тің", "ты", "ті", "ды", "ді", "ны", "ні",
    "нда", "нде",
)
_MONTH = re.compile(r"(?<!\d)([0-9]{4}-[0-9]{2})(?!\d)")


def _normalize(text):
    value = unicodedata.normalize("NFKC", text).casefold().replace("ё", "е")
    return " ".join(re.findall(r"[^\W_]+", value))


def _pattern(term):
    return r"\s+".join(
        re.escape(word.rstrip("*")) + (r"\w*" if word.endswith("*") else "")
        for word in term.split()
    )


_MATCHERS = {
    name: re.compile(r"(?<!\w)(?:" + "|".join(map(_pattern, terms)) + r")(?!\w)")
    for name, terms in _TERMS.items()
}


def _has(intent, question):
    return _MATCHERS[intent].search(question) is not None


def _language(value):
    if re.search(r"[әіңғүұқөһ]", value) or value in {"бюджет", "баланс", "лимит", ""}:
        return "kk"
    return "ru" if re.search(r"[а-я]", value) else "en"


def _money(cents, language):
    whole, fraction = divmod(abs(cents), 100)
    sign = "−" if cents < 0 else ""
    if language == "en":
        return f"{sign}₸{whole:,}.{fraction:02d}"
    return f"{sign}{whole:,}".replace(",", " ") + f",{fraction:02d} ₸"


def _message(language, key, **values):
    return _MESSAGES[language][key].format(**values)


def _previous(month):
    year, month_number = map(int, month.split("-"))
    if month_number > 1:
        return f"{year:04d}-{month_number - 1:02d}"
    return f"{year - 1:04d}-12" if year > 1 else month


def _entity(question, entries, aliases=()):
    ending = r"(?:" + "|".join(_KAZAKH_ENDING) + r")?"
    matches = []
    for entry in entries:
        name = _normalize(entry["name"])
        if not name:
            continue
        labels = next((group for group in aliases if name in group), (name,))
        for label in labels:
            if re.search(r"(?<!\w)" + re.escape(label) + ending + r"(?!\w)", question):
                matches.append((len(label), entry))
    return max(matches, key=lambda pair: pair[0])[1] if matches else None


def _list_response(heading, rows, language, limit=7):
    if len(rows) > limit:
        return "\n".join([heading, *rows[:limit], _message(language, "more", count=len(rows) - limit)])
    return "\n".join([heading, *rows])


def _budget(store, month, entity, language):
    budgets = store.list_budgets(month)
    if entity:
        budgets = [row for row in budgets if row["category_id"] == entity["id"]]
    if not budgets:
        category = _message(language, "for_category", name=entity["name"]) if entity else ""
        return _message(language, "no_budget", month=month, category=category)

    def amounts(row):
        return {
            "limit": _money(row["limit_cents"], language),
            "spent": _money(row["spent_cents"], language),
            "remaining": _money(row["remaining_cents"], language),
        }

    heading = _message(language, "budget", month=month)
    if not entity:
        totals = {
            key: sum(row[key] for row in budgets)
            for key in ("limit_cents", "spent_cents", "remaining_cents")
        }
        heading += "\n" + _message(language, "budget_total", **amounts(totals))
    rows = [
        _message(language, "budget_row", name=row["category_name"], **amounts(row))
        for row in budgets
    ]
    return _list_response(heading, rows, language)


def _accounts(store, question, language):
    accounts = store.list_accounts()
    if not accounts:
        return _message(language, "no_accounts")
    entity = _entity(question, accounts, _ACCOUNT_ALIASES)
    if entity:
        return f"{entity['name']}: {_money(entity['balance_cents'], language)}"
    total = _money(sum(row["balance_cents"] for row in accounts), language)
    heading = _message(language, "accounts") + "\n" + _message(language, "account_total", amount=total)
    rows = [f"{row['name']}: {_money(row['balance_cents'], language)}" for row in accounts]
    return _list_response(heading, rows, language)


def _goals(store, question, language):
    goals = store.list_goals()
    if not goals:
        return _message(language, "no_goals")
    entity = _entity(question, goals)
    rows = [
        _message(
            language,
            "goal",
            name=row["name"],
            saved=_money(row["saved_cents"], language),
            target=_money(row["target_cents"], language),
            remaining=_money(max(0, row["target_cents"] - row["saved_cents"]), language),
        )
        for row in ([entity] if entity else goals)
    ]
    return _list_response(_message(language, "goals"), rows, language)


def _recurring(store, language):
    active = [entry for entry in store.list_recurring() if entry["active"]]
    if not active:
        return _message(language, "no_recurring")
    active.sort(key=lambda entry: (entry["next_date"], entry["name"]))
    rows = [
        _message(
            language,
            "recurring_row",
            name=row["name"],
            amount=_money(row["amount_cents"], language),
            next_date=row["next_date"],
        )
        for row in active
    ]
    return _list_response(_message(language, "recurring", count=len(active)), rows, language)


def _totals(store, month, kind, entity):
    if entity is None:
        return store.monthly_summary(month)[f"{kind}_cents"]
    rows = store.category_totals(month, kind=kind)
    return sum(row["amount_cents"] for row in rows if row["category_id"] == entity["id"])


def _compare(store, month, previous, kind, entity, language):
    amount = _totals(store, month, kind, entity)
    earlier = _totals(store, previous, kind, entity)
    difference = _money(amount - earlier, language)
    heading = _message(language, f"{kind}_heading")
    if entity:
        heading += f" · {entity['name']}"
    return _message(
        language, "comparison", heading=heading, month=month, previous=previous,
        amount=_money(amount, language), earlier=_money(earlier, language),
        difference=difference,
    )


def _breakdown(store, month, kind, language):
    heading = _message(language, "breakdown", month=month, heading=_message(language, f"{kind}_heading"))
    nonempty = [row for row in store.category_totals(month, kind=kind) if row["amount_cents"]]
    if not nonempty:
        return _message(language, "no_categories", month=month)
    nonempty.sort(key=lambda row: (-row["amount_cents"], row["category_name"].casefold()))
    rows = [f"{row['category_name']}: {_money(row['amount_cents'], language)}" for row in nonempty]
    return _list_response(heading, rows, language)


def answer(store, question: str, month: str) -> str:
    """Return a read-only answer using recorded data and the supplied month."""
    normalized = _normalize(question)
    language = _language(normalized)
    if not normalized or _has("advice", normalized):
        return _message(language, "unknown")

    if _has("goals", normalized) and not _has("account_noun", normalized):
        return _goals(store, normalized, language)
    if _has("recurring", normalized):
        return _recurring(store, language)

    income = _has("income", normalized)
    expense = _has("expense", normalized)
    kind = "income" if income and not expense else "expense"
    compare = _has("comparison", normalized)
    budget = _has("budget", normalized)
    if _has("accounts", normalized) and not (income or expense or budget or compare):
        return _accounts(store, normalized, language)

    explicit = _MONTH.findall(question)
    selected = explicit[0] if explicit else month
    try:
        for value in explicit or [selected]:
            date.fromisoformat(value + "-01")
    except ValueError:
        return _message(language, "month")
    if not (explicit or compare) and _has("previous", normalized):
        selected = _previous(selected)

    categories = (entry for entry in store.list_categories() if entry["kind"] == kind)
    entity = _entity(normalized, categories, _CATEGORY_ALIASES)

    if compare:
        earlier = explicit[1] if len(explicit) >= 2 else _previous(selected)
        if income and expense:
            return "\n\n".join(
                _compare(store, selected, earlier, direction, None, language)
                for direction in ("income", "expense")
            )
        return _compare(store, selected, earlier, kind, entity, language)
    if budget or (entity and kind == "expense" and _has("remaining", normalized)):
        return _budget(store, selected, entity, language)
    if _has("overview", normalized) or (income and expense):
        summary = store.monthly_summary(selected)
        return _message(
            language, "overview", month=selected,
            income=_money(summary["income_cents"], language),
            expense=_money(summary["expense_cents"], language),
            net=_money(summary["net_cents"], language),
        )
    if entity:
        return _message(
            language, "category", month=selected, name=entity["name"],
            amount=_money(_totals(store, selected, kind, entity), language),
        )
    if _has("breakdown", normalized) or (_has("named_expense", normalized) and expense):
        return _breakdown(store, selected, kind, language)
    if income or expense:
        message = "income" if kind == "income" else "spending"
        return _message(language, message, month=selected, amount=_money(_totals(store, selected, kind, None), language))
    return _message(language, "unknown")
