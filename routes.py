"""The app's 48 user-facing screen routes."""

PRIMARY = {
    'dashboard': 'Басты бет',
    'transactions': 'Операциялар',
    'budgets': 'Бюджет',
    'goals': 'Жинақ мақсаттары',
    'accounts': 'Шоттар',
    'reports': 'Талдау',
    'assistant': 'Көмекші',
}
SECONDARY = {
    'settings': ('dashboard', 'Баптаулар'),
    'recurring': ('transactions', 'Қайталанатын төлемдер'),
    'categories': ('accounts', 'Санаттар'),
}
LABELS = PRIMARY | {key: label for key, (_, label) in SECONDARY.items()}
TRANSITIONS = {
    source: {destination: LABELS[destination] for destination in PRIMARY if destination != source}
    for source in PRIMARY
}
for destination, (source, label) in SECONDARY.items():
    TRANSITIONS[source][destination] = label
    TRANSITIONS[destination] = {source: f'← {LABELS[source]}'}
