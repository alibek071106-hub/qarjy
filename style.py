"""Styles for Qarjy's cream-and-forest light and dark themes."""

LIGHT = dict(
    canvas="#F5F3EB", panel="#FEFDF7", input="#F5F3EB", hover="#EDF0E5",
    alternate="#F8F8F1", text="#18332D", mute="#51675D", line="#DBE2D7",
    sidebar="#10352F", sidebar_active="#1B4A40", sidebar_text="#F3F8EE",
    sidebar_mute="#B8CDC2", sidebar_line="#34564A",
    accent="#146551", accent_hover="#0F5646", accent_press="#104A3D",
    accent_text="#FFFFFF", lime="#D5ECA6", focus="#2E8366",
    selected="#D7ECE0", selected_ink="#18332D", danger="#A1332C",
    danger_bg="#FCECE4", disabled="#EAEDE4", disabled_ink="#647468",
)

DARK = dict(
    canvas="#102720", panel="#1A342B", input="#122A23", hover="#22443A",
    alternate="#1C392F", text="#F0F4EA", mute="#B5C9BE", line="#34554A",
    sidebar="#0B241D", sidebar_active="#214538", sidebar_text="#F3F8EE",
    sidebar_mute="#B8CDC2", sidebar_line="#345649",
    accent="#D5ECA6", accent_hover="#E2F3BC", accent_press="#BCD687",
    accent_text="#142D25", lime="#D5ECA6", focus="#B6D691",
    selected="#315B4A", selected_ink="#F0F4EA", danger="#FFD0C5",
    danger_bg="#4B2B29", disabled="#273D34", disabled_ink="#96AEA1",
)


def stylesheet(theme="light") -> str:
    p = DARK if theme == "dark" else LIGHT
    return f"""
    QWidget {{
        color: {p['text']};
        font-family: "Noto Sans", "Segoe UI", sans-serif;
        font-size: 14px;
        selection-background-color: {p['selected']};
        selection-color: {p['selected_ink']};
    }}
    QMainWindow, QDialog, QWidget#centralWidget, QWidget#appSurface, QWidget#page,
    QWidget#workspace, QWidget#content, QStackedWidget,
    QWidget[objectName^="page_"], QScrollArea#pageScroll QWidget#qt_scrollarea_viewport {{
        background-color: {p['canvas']};
    }}
    QLabel {{ background-color: transparent; }}
    QToolTip {{
        background-color: {p['panel']};
        color: {p['text']};
        border: 1px solid {p['line']};
        padding: 6px;
    }}
    QWidget#sidebar {{
        background-color: {p['sidebar']};
        border: 0;
    }}
    #sidebar QLabel {{ color: {p['sidebar_text']}; }}
    #sidebar #secondary, #sidebar #statusText {{ color: {p['sidebar_mute']}; }}
    #sidebar #sidebarLine {{ color: {p['sidebar_line']}; }}
    #brand {{
        font-size: 27px;
        font-weight: 800;
        color: {p['sidebar_text']};
        background: transparent;
    }}
    #brandMark, #sidebar QLabel#logoMark {{
        background-color: {p['lime']};
        color: #10352F;
        font-size: 21px;
        font-weight: 850;
        border-radius: 10px;
        padding: 5px 8px;
    }}
    #sidebar QLabel#sidebarCurrent, #sidebar QLabel#sidebarFoot {{
        color: {p['sidebar_mute']};
        font-size: 11px;
    }}
    #sidebar QLabel#sidebarCurrent {{ font-weight: 700; }}
    #sidebar QLabel#currentNav {{
        color: {p['sidebar_text']};
        background-color: {p['sidebar_active']};
        border-radius: 8px;
        border-left: 3px solid {p['lime']};
        font-weight: 750;
    }}
    QPushButton#navButton, QToolButton#navButton, QPushButton[navigation="true"] {{
        border: 1px solid transparent;
        border-left: 3px solid transparent;
        border-radius: 8px;
        padding: 4px 14px;
        min-height: 34px;
        text-align: left;
        color: {p['sidebar_mute']};
        background-color: transparent;
        font-weight: 600;
    }}
    QPushButton#navButton:hover, QToolButton#navButton:hover, QPushButton[navigation="true"]:hover {{
        color: {p['sidebar_text']};
        background-color: {p['sidebar_active']};
    }}
    QPushButton#navButton[active="true"], QToolButton#navButton[active="true"],
    QPushButton#navButton:checked, QToolButton#navButton:checked {{
        color: {p['sidebar_text']};
        background-color: {p['sidebar_active']};
        border-left: 3px solid {p['lime']};
        font-weight: 750;
    }}
    QPushButton#navButton:focus, QToolButton#navButton:focus, QPushButton[navigation="true"]:focus {{
        border-top-color: {p['sidebar_mute']};
        border-bottom-color: {p['sidebar_mute']};
        border-right-color: {p['sidebar_mute']};
    }}
    QWidget#topbar {{
        background-color: {p['canvas']};
        border: 0;
        border-bottom: 1px solid {p['line']};
    }}
    QLabel#topbarTitle {{ font-size: 15px; font-weight: 700; }}
    QLabel#pageTitle {{
        font-weight: 800;
        font-size: 31px;
        color: {p['text']};
    }}
    QLabel#sectionTitle, QLabel#cardTitle {{
        font-weight: 750;
        font-size: 17px;
        color: {p['text']};
    }}
    QLabel#secondary, QLabel#statLabel {{
        color: {p['mute']};
    }}
    QLabel#secondary {{ font-size: 13px; }}
    QLabel#statLabel {{ font-size: 13px; font-weight: 600; }}
    QLabel#statValue {{ font-size: 30px; font-weight: 800; }}
    QLabel#statusText {{ color: {p['mute']}; font-size: 12px; }}
    QLabel#statusText[error="true"] {{ color: {p['danger']}; }}
    QWidget#card {{
        background-color: {p['panel']};
        border: 1px solid {p['line']};
        border-radius: 13px;
    }}
    QWidget#heroCard, QWidget#card[hero="true"] {{
        background-color: #103D34;
        border: 1px solid #235449;
        border-radius: 13px;
    }}
    #heroCard QLabel, #heroCard #statValue, #card[hero="true"] QLabel#statValue {{
        color: #FEFFF5;
        font-size: 35px;
    }}
    #heroCard #statLabel, #heroCard #secondary, #card[hero="true"] QLabel#statLabel {{
        color: #C8DED2;
        font-size: 13px;
    }}
    QPushButton, QToolButton {{
        min-height: 31px;
        padding: 3px 13px;
        border-radius: 8px;
        border: 1px solid {p['line']};
        background-color: {p['panel']};
        color: {p['text']};
        font-weight: 650;
    }}
    QPushButton:hover, QToolButton:hover {{ background-color: {p['hover']}; }}
    QPushButton:pressed, QToolButton:pressed {{ background-color: {p['selected']}; }}
    QPushButton:focus, QToolButton:focus {{ border-color: {p['focus']}; }}
    QPushButton:disabled, QToolButton:disabled {{
        background-color: {p['disabled']};
        color: {p['disabled_ink']};
    }}
    QPushButton#primaryButton, QToolButton#primaryButton, QPushButton#saveButton,
    QPushButton[primary="true"] {{
        color: {p['accent_text']};
        background-color: {p['accent']};
        border: 1px solid {p['accent']};
    }}
    QPushButton#primaryButton:hover, QToolButton#primaryButton:hover, QPushButton#saveButton:hover,
    QPushButton[primary="true"]:hover {{
        background-color: {p['accent_hover']};
        border-color: {p['accent_hover']};
    }}
    QPushButton#primaryButton:pressed, QToolButton#primaryButton:pressed, QPushButton#saveButton:pressed,
    QPushButton[primary="true"]:pressed {{
        background-color: {p['accent_press']};
    }}
    QPushButton#primaryButton:focus, QToolButton#primaryButton:focus, QPushButton#saveButton:focus,
    QPushButton[primary="true"]:focus {{
        border: 1px solid {p['text']};
    }}
    QPushButton#primaryButton:disabled, QToolButton#primaryButton:disabled, QPushButton#saveButton:disabled,
    QPushButton[primary="true"]:disabled {{
        background-color: {p['disabled']};
        border-color: {p['line']};
        color: {p['disabled_ink']};
    }}
    QPushButton#dangerButton {{ color: {p['danger']}; }}
    QPushButton#dangerButton:hover {{ background-color: {p['danger_bg']}; }}
    QLineEdit, QComboBox, QDateEdit, QTimeEdit, QDateTimeEdit, QSpinBox, QDoubleSpinBox,
    QTextEdit, QPlainTextEdit {{
        min-height: 31px;
        border: 1px solid {p['line']};
        border-radius: 7px;
        padding: 3px 9px;
        background-color: {p['input']};
        color: {p['text']};
    }}
    QLineEdit:focus, QComboBox:focus, QDateEdit:focus, QTimeEdit:focus, QDateTimeEdit:focus,
    QSpinBox:focus, QDoubleSpinBox:focus, QTextEdit:focus, QPlainTextEdit:focus {{
        border-color: {p['focus']};
    }}
    QLineEdit, QTextEdit, QPlainTextEdit {{ placeholder-text-color: {p['mute']}; }}
    QLineEdit:disabled, QComboBox:disabled, QDateEdit:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled {{
        background-color: {p['disabled']};
        color: {p['disabled_ink']};
    }}
    QComboBox QLineEdit, QDateEdit QLineEdit, QTimeEdit QLineEdit, QDateTimeEdit QLineEdit,
    QSpinBox QLineEdit, QDoubleSpinBox QLineEdit {{
        padding: 0;
        border: 0;
        background-color: transparent;
        min-height: 0;
    }}
    QSpinBox QLineEdit, QDoubleSpinBox QLineEdit {{
        padding-left: 9px;
        padding-right: 3px;
    }}
    QComboBox QAbstractItemView {{
        background-color: {p['panel']};
        border: 1px solid {p['line']};
        color: {p['text']};
        selection-background-color: {p['selected']};
        selection-color: {p['selected_ink']};
        padding: 3px;
    }}
    QCheckBox {{ spacing: 7px; min-height: 28px; }}
    QCheckBox:disabled {{ color: {p['disabled_ink']}; }}
    QTableView, QListView, QTreeView {{
        color: {p['text']};
        background-color: {p['panel']};
        alternate-background-color: {p['alternate']};
        border: 1px solid {p['line']};
        border-radius: 8px;
        gridline-color: {p['line']};
        show-decoration-selected: 1;
    }}
    QTableView::item, QTreeView::item, QListView::item {{ padding: 5px 8px; }}
    QTableView::item:hover, QTreeView::item:hover, QListView::item:hover {{
        background-color: {p['hover']};
    }}
    QTableView::item:selected, QTreeView::item:selected, QListView::item:selected {{
        color: {p['selected_ink']};
        background-color: {p['selected']};
    }}
    QHeaderView {{ background-color: {p['alternate']}; }}
    QHeaderView::section {{
        color: {p['mute']};
        background-color: {p['alternate']};
        padding: 8px 10px;
        border: 0;
        border-bottom: 1px solid {p['line']};
        font-weight: 700;
    }}
    QTableCornerButton::section {{
        background-color: {p['alternate']};
        border: 0;
        border-bottom: 1px solid {p['line']};
    }}
    QProgressBar {{
        min-height: 8px;
        border: 0;
        border-radius: 5px;
        background-color: {p['line']};
        color: {p['text']};
        text-align: center;
    }}
    QProgressBar::chunk {{
        background-color: {p['accent']};
        border-radius: 5px;
    }}
    QScrollArea {{ border: 0; background-color: transparent; }}
    QScrollBar:vertical {{ width: 11px; background-color: {p['canvas']}; }}
    QScrollBar:horizontal {{ height: 11px; background-color: {p['canvas']}; }}
    QScrollBar::handle {{ min-height: 26px; min-width: 26px; background-color: {p['line']}; border-radius: 4px; }}
    QScrollBar::handle:hover {{ background-color: {p['mute']}; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
    QScrollBar::add-page, QScrollBar::sub-page {{ background-color: transparent; }}
    QDialog#recordDialog {{ background-color: {p['panel']}; }}
    QLabel#dialogTitle {{ font-size: 23px; font-weight: 800; margin-bottom: 3px; }}
    QLabel#formError {{
        color: {p['danger']};
        background-color: {p['danger_bg']};
        border-radius: 7px;
        padding: 8px;
    }}
    QCalendarWidget QWidget {{ background-color: {p['panel']}; color: {p['text']}; }}
    QCalendarWidget QWidget#qt_calendar_navigationbar {{ background-color: {p['hover']}; }}
    QCalendarWidget QToolButton {{ margin: 2px; }}
    QCalendarWidget QAbstractItemView {{
        selection-background-color: {p['selected']};
        selection-color: {p['selected_ink']};
    }}
    QMenu {{
        border: 1px solid {p['line']};
        padding: 4px;
        background-color: {p['panel']};
        color: {p['text']};
    }}
    QMenu::item {{ padding: 7px 18px; border-radius: 4px; }}
    QMenu::item:selected {{ background-color: {p['selected']}; }}
    """
