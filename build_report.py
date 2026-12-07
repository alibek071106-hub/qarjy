"""Build the Kazakh Qarjy report from observed application evidence.

Install python-docx, then run:
    python tools/build_report.py --evidence path/to/evidence.json \
        --transitions path/to/transitions.csv --checks path/to/checks.csv

Evidence JSON accepts repo_url after publication. It may include app_version, python_version,
pyside_version, sqlite_version, platform, test_command, test_summary, checked_on,
launch_command, and demo_result. A test summary must describe observed results.
Transition CSV accepts id, subject, origin, action, destination, result, evidence.
Checks CSV accepts id, scenario, steps, expected, actual, status.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from pathlib import Path
from urllib.parse import urlparse

from docx import Document
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.opc.constants import RELATIONSHIP_TYPE
from docx.shared import Mm, Pt, RGBColor


PROJECT_ROOT = Path(__file__).resolve().parents[1]
FIGMA_URL = 'https://www.figma.com/design/08HCzVDicOPa0OgEUYPkPt?node-id=1-2'
AUTHORS = ('Қойшыбек Алибек', 'Қувандық Арғын')
INK = '142C32'
MUTED = '52696B'
TEAL = '176955'
DARK = '12483E'
PALE = 'E8F3EF'
RULE = 'CDDCD6'
WHITE = 'FFFFFF'
BODY = 'Noto Sans'
DISPLAY = 'Noto Serif'


def xml(name, **attributes):
    element = OxmlElement(f'w:{name}')
    for key, value in attributes.items():
        element.set(qn(f'w:{key}'), str(value))
    return element


def configure_style(style, size, color=INK, *, family=BODY, bold=False):
    style.font.name = family
    style.font.size = Pt(size)
    style.font.color.rgb = RGBColor.from_string(color)
    style.font.bold = bold
    fonts = style.element.get_or_add_rPr().rFonts
    for name in ('ascii', 'hAnsi', 'eastAsia', 'cs'):
        fonts.set(qn(f'w:{name}'), family)


def configure_paragraph(paragraph, *, before=0, after=0, line=1.22, keep=False):
    paragraph.paragraph_format.space_before = Pt(before)
    paragraph.paragraph_format.space_after = Pt(after)
    paragraph.paragraph_format.line_spacing = line
    paragraph.paragraph_format.keep_with_next = keep


def add_style(doc, name, size, color=INK, *, family=BODY, bold=False, before=0, after=0,
              line=1.22, keep=False):
    style = doc.styles.add_style(name, WD_STYLE_TYPE.PARAGRAPH)
    configure_style(style, size, color, family=family, bold=bold)
    configure_paragraph(style, before=before, after=after, line=line, keep=keep)
    return style


def hyperlink(paragraph, label, url):
    relationship = paragraph.part.relate_to(url, RELATIONSHIP_TYPE.HYPERLINK, is_external=True)
    link = xml('hyperlink')
    link.set(qn('r:id'), relationship)
    run = xml('r')
    props = xml('rPr')
    props.append(xml('color', val=TEAL))
    props.append(xml('u', val='single'))
    run.append(props)
    token = xml('t')
    token.text = label
    run.append(token)
    link.append(run)
    paragraph._p.append(link)


def line_border(paragraph, where):
    props = paragraph._p.get_or_add_pPr()
    element = xml('pBdr')
    element.append(xml(where, val='single', sz=7, space=7, color=RULE))
    props.append(element)


def field(paragraph, instruction):
    paragraph._p.append(xml('fldSimple', instr=instruction))


def prepare_document():
    doc = Document()
    properties = doc.core_properties
    properties.title = 'Қаржы (Qarjy). Жобалық есеп'
    properties.subject = 'Жеке қаржыны басқаруға арналған десктоп қолданба'
    properties.author = ', '.join(AUTHORS)
    properties.keywords = 'Qarjy, Қаржы, PySide6, SQLite, BPMN, SWOT'
    section = doc.sections[0]
    section.page_width = Mm(210)
    section.page_height = Mm(297)
    section.left_margin = section.right_margin = Mm(19)
    section.top_margin = Mm(21)
    section.bottom_margin = Mm(20)
    section.header_distance = Mm(9)
    section.footer_distance = Mm(9)
    section.different_first_page_header_footer = True

    normal = doc.styles['Normal']
    configure_style(normal, 10.5)
    configure_paragraph(normal, after=7, line=1.23)
    language = xml('lang', val='kk-KZ')
    normal.element.get_or_add_rPr().append(language)
    heading1 = doc.styles['Heading 1']
    configure_style(heading1, 24, DARK, family=DISPLAY, bold=True)
    configure_paragraph(heading1, after=10, keep=True, line=1.12)
    heading2 = doc.styles['Heading 2']
    configure_style(heading2, 14, DARK, bold=True)
    configure_paragraph(heading2, before=7, after=4, keep=True, line=1.16)
    add_style(doc, 'QarjyKicker', 9.5, TEAL, bold=True, after=7, keep=True)
    add_style(doc, 'QarjyLead', 12, MUTED, after=11, line=1.23)
    add_style(doc, 'QarjyCaption', 9, MUTED, after=6, line=1.13)
    add_style(doc, 'QarjyCell', 9, INK, line=1.14)
    add_style(doc, 'QarjyHeadCell', 9, WHITE, bold=True, line=1.14)
    add_style(doc, 'QarjySmall', 9, MUTED, after=4, line=1.18)
    add_style(doc, 'QarjyCoverTitle', 52, DARK, family=DISPLAY, bold=True, after=9, line=1.03)
    add_style(doc, 'QarjyCoverSubtitle', 22, INK, family=DISPLAY, after=24, line=1.18)
    add_style(doc, 'QarjyCoverName', 16, INK, bold=True, after=5, line=1.18)
    add_style(doc, 'QarjyCmd', 9, INK, family='Noto Sans Mono', after=6, line=1.2)

    header = section.header.paragraphs[0]
    header.style = 'QarjySmall'
    header.add_run('ҚАРЖЫ  /  ЖОБАЛЫҚ ЕСЕП')
    line_border(header, 'bottom')

    footer = section.footer.paragraphs[0]
    footer.style = 'QarjySmall'
    footer.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    line_border(footer, 'top')
    footer.add_run('Qarjy  /  ')
    field(footer, 'PAGE')
    return doc


def page(doc, label, title, lead=None):
    marker = doc.add_paragraph(label, style='QarjyKicker')
    marker.paragraph_format.page_break_before = True
    doc.add_heading(title, level=1)
    if lead:
        doc.add_paragraph(lead, style='QarjyLead')


def paragraph(doc, text):
    doc.add_paragraph(text)


def heading(doc, text):
    doc.add_heading(text, level=2)


def callout(doc, title, text):
    tbl = doc.add_table(rows=1, cols=1)
    tbl.autofit = False
    tbl.columns[0].width = Mm(172)
    cell = tbl.cell(0, 0)
    cell.width = Mm(172)
    cell._tc.get_or_add_tcPr().append(xml('shd', fill=PALE))
    padding = xml('tcMar')
    for side in ('top', 'bottom', 'start', 'end'):
        padding.append(xml(side, w=155, type='dxa'))
    cell._tc.get_or_add_tcPr().append(padding)
    key = cell.paragraphs[0]
    key.style = 'QarjyKicker'
    key.add_run(title)
    cell.add_paragraph(text)


def table(doc, headers, rows, widths):
    dimensions = list(map(Mm, widths))
    tbl = doc.add_table(rows=0, cols=len(headers))
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.autofit = False
    for column, width in zip(tbl.columns, dimensions, strict=True):
        column.width = width
    borders = xml('tblBorders')
    for edge in ('top', 'left', 'bottom', 'right', 'insideH', 'insideV'):
        borders.append(xml(edge, val='single', sz=5, color=RULE))
    tbl._tbl.tblPr.append(borders)
    gap = xml('tblCellMar')
    for edge, width in (('top', 78), ('bottom', 78), ('left', 90), ('right', 90)):
        gap.append(xml(edge, w=width, type='dxa'))
    tbl._tbl.tblPr.append(gap)

    for row_number, values in enumerate((headers, *rows)):
        row = tbl.add_row()
        properties = row._tr.get_or_add_trPr()
        properties.append(xml('cantSplit'))
        if row_number == 0:
            properties.append(xml('tblHeader'))
        for cell, value, width in zip(row.cells, values, dimensions, strict=True):
            cell.width = width
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            cell._tc.get_or_add_tcPr().append(
                xml('shd', fill=DARK if row_number == 0 else ('F5F9F7' if row_number % 2 == 0 else WHITE))
            )
            target = cell.paragraphs[0]
            target.style = 'QarjyHeadCell' if row_number == 0 else 'QarjyCell'
            text = str(value).strip() if value is not None else ''
            target.add_run(text or '—')
    doc.add_paragraph('', style='QarjySmall')
    return tbl


def figure(doc, assets, filename, caption, width=168, max_height=None):
    holder = doc.add_paragraph()
    configure_paragraph(holder, after=2, line=1, keep=True)
    holder.alignment = WD_ALIGN_PARAGRAPH.CENTER
    shape = holder.add_run().add_picture(str(assets / filename), width=Mm(width))
    if max_height is not None and shape.height > Mm(max_height):
        shape.width = int(shape.width * Mm(max_height) / shape.height)
        shape.height = Mm(max_height)
    shape._inline.docPr.set('descr', caption)
    label = doc.add_paragraph(caption, style='QarjyCaption')
    label.alignment = WD_ALIGN_PARAGRAPH.CENTER


def cover(doc, metadata):
    for _ in range(5):
        doc.add_paragraph('', style='QarjySmall')

    badge = doc.add_paragraph('СТУДЕНТТІК БАҒДАРЛАМАЛЫҚ ЖОБА', style='QarjyKicker')
    line_border(badge, 'bottom')
    space = doc.add_paragraph('', style='QarjySmall')
    configure_paragraph(space, after=17)
    doc.add_paragraph('Қаржы', style='QarjyCoverTitle')
    doc.add_paragraph('Жеке қаржыны басқаруға арналған\nдесктоп қолданба', style='QarjyCoverSubtitle')
    doc.add_paragraph('Qarjy  /  Жобалық есеп', style='QarjyLead')
    line_border(doc.paragraphs[-1], 'bottom')

    for _ in range(4):
        doc.add_paragraph('', style='QarjySmall')
    doc.add_paragraph('ЖОБА АВТОРЛАРЫ', style='QarjyKicker')
    for author in AUTHORS:
        doc.add_paragraph(author, style='QarjyCoverName')
    for _ in range(3):
        doc.add_paragraph('', style='QarjySmall')
    version = metadata.get('app_version')
    date = metadata.get('checked_on')
    stamp = '  /  '.join(value for value in (f'Нұсқа {version}' if version else '', date) if value)
    if stamp:
        doc.add_paragraph(stamp, style='QarjySmall')


def overview(doc):
    page(doc, 'ЖОБА ТУРАЛЫ', 'Аңдатпа',
         'Қаржы күнделікті ақша қозғалысын тіркеуге және жеке бюджет пен жинақты бақылауға арналған.')
    paragraph(doc, 'Қолданушы кіріс пен шығысты есепшоттарға тіркейді, қаражатты өз есепшоттары арасында '
                   'аударады, санаттарға айлық шек қояды және жинақ мақсаттарына ақша қосады. '
                   'Қолданба осы жазбалардан есепшот қалдығын, бюджет қалдығын және қорытынды көрсеткіштерді шығарады.')
    paragraph(doc, 'Жобаны талдауда Исикава диаграммасы, BPMN, SWOT және деректер ағынының диаграммасы '
                   'қолданылды. Бастапқы интерфейс Figma-да жобаланып, жұмыс істейтін нұсқа Python мен PySide6 '
                   'арқылы жасалды. Жазбалар жергілікті SQLite дерекқорында сақталады. '
                   'Көмекші қолданыстағы жазбалар мен алдын ала анықталған ережелерге сүйенеді.')
    heading(doc, 'Мазмұны')
    table(doc, ('Бөлім', 'Бет'), (
        ('1. Мақсат және талаптар', '3'),
        ('2. Пайдалану сценарийлері', '4'),
        ('3. Жүйелік талдау', '5–7'),
        ('4. Архитектура және деректер', '8–9'),
        ('5. Интерфейс және іске асыру', '10–11'),
        ('6. Пайдалану және тексеру', '12–13'),
        ('7. Қорытынды және сілтемелер', '14'),
        ('А қосымшасы. 48 интерфейс ауысымы', '15–20'),
    ), (148, 24))


def requirements(doc):
    page(doc, '01  /  МАҚСАТ ЖӘНЕ ТАЛАПТАР', 'Жобаның мақсаты',
         'Кіріс, шығыс және жинақ жазбаларын бір жерге жинап, айлық қаржы жағдайын түсінікті көрсету.')
    heading(doc, 'Шешілетін мәселе')
    paragraph(doc, 'Ақша қозғалысы түбіртек, банк хабарламасы және жеке жазба түрінде әр жерде сақталуы мүмкін. '
                   'Ұсақ шығыстар уақытында тіркелмесе, ай соңында қай санатқа қанша жұмсалғанын және жинақ мақсатына '
                   'қанша қалғанын есептеу қиындайды. Жоба осы сценарийге арналған.')
    heading(doc, 'Функционалдық талаптар')
    table(doc, ('Талап', 'Қолданушы орындайтын әрекет'), (
        ('Есепшоттар мен санаттар', 'Есепшот пен санат қосу, өңдеу және қолжетімді жазбаларды пайдалану.'),
        ('Ақша қозғалысы', 'Кіріс, шығыс және екі есепшот арасындағы аударымды енгізу.'),
        ('Айлық бюджет', 'Санат бойынша шек қою және жұмсалған соманы бақылау.'),
        ('Жинақ', 'Мақсат құру, жарна қосу және орындалу деңгейін көру.'),
        ('Қайталанатын операциялар', 'Тұрақты кіріс пен шығыс ережелерін басқару.'),
        ('Талдау', 'Кезең мен санат бойынша қорытынды және диаграмма көру.'),
        ('Деректерді басқару', 'Операцияларды CSV арқылы жүктеу, шығару және SQLite көшірмесін сақтау.'),
        ('Көмекші және баптау', 'Қаржы жазбалары туралы сұрау және интерфейс тақырыбын таңдау.'),
    ), (51, 121))
    heading(doc, 'Сапа талаптары')
    paragraph(doc, 'Интерфейс қазақша беріледі. Сома бүтін тиынмен сақталады. '
                   'Өрістерге енгізілген мән тексеріледі, ал қосу мен өңдеу нәтижесі тиісті экрандардан көрінеді. '
                   'Негізгі әрекеттер интернетсіз орындалады.')


def use_cases(doc):
    page(doc, '02  /  ПАЙДАЛАНУ СЦЕНАРИЙЛЕРІ', 'Қолданушы әрекеттері',
         'Жобада қаржысын өзі жүргізетін қолданушының негізгі жұмыс жолдары қарастырылған.')
    table(doc, ('Сценарий', 'Алғышарт және әрекет', 'Нәтиже'), (
        ('Шығыс енгізу', 'Есепшот пен шығыс санаты бар. Сома мен күнді толтырып, жазбаны сақтау.',
         'Операция тізімде көрінеді, есепшот пен бюджет көрсеткіші жаңарады.'),
        ('Кіріс енгізу', 'Кіріс санаты мен есепшотты таңдап, соманы енгізу.',
         'Кіріс тіркеледі және есепшоттың қалдығына қосылады.'),
        ('Ақша аудару', 'Екі түрлі есепшотты және соманы таңдау.',
         'Бір есепшоттың қалдығы азаяды, екіншісінікі артады.'),
        ('Айлық шек қою', 'Шығыс санатын, айды және шек сомасын таңдау.',
         'Осы санатта жұмсалған және шекке дейін қалған сома көрсетіледі.'),
        ('Жинақ жүргізу', 'Мақсат сомасын орнату және жарна қосу.',
         'Жиналған сома мен мақсатқа дейінгі қалдық жаңарады.'),
        ('Көмекшіге сұрақ қою', 'Мысалы, «Осы айда қанша жұмсадым?» деген қолдау көрсетілетін сұрақты жазу.',
         'Жауап жергілікті деректер бойынша есептеледі.'),
        ('Деректі шығару', 'CSV экспорты немесе сақтық көшірме әрекетін ашу және файл орнын таңдау.',
         'Таңдалған жерде файл пайда болады.'),
    ), (36, 70, 66))
    callout(doc, 'Өрістегі қатемен жұмыс',
            'Сома мен міндетті өрістерді толтырғаннан кейін ғана жазба сақталады. '
            'Аударымда екі есепшот көрсетіледі. Қате туралы хабарлама қолданушыға өрісті түзетуге мүмкіндік береді.')


def analysis_sections(doc, assets):
    page(doc, '03  /  ЖҮЙЕЛІК ТАЛДАУ', 'Исикава диаграммасы',
         'Шығысты бақылау қиындайтын себептерді бөліп, әр себепке сәйкес интерфейс шешімін таңдадық.')
    figure(doc, assets, 'ishikawa.png', '1-сурет. Жеке қаржыны бақылауға кедергі келтіретін себептер')
    table(doc, ('Себеп', 'Жобада қабылданған шешім'), (
        ('Жазбалар әр жерде сақталады немесе ұмытылады', 'Шығысты бір формадан енгізу және операцияларды бір тізімде көрсету.'),
        ('Қай шығыс қай санатқа жататыны белгісіз', 'Шығыс санатын міндетті таңдау және санаттық қорытынды.'),
        ('Бюджет қалдығы бірден көрінбейді', 'Ай мен санат бойынша шекті, жұмсалған соманы және қалдықты көрсету.'),
    ), (69, 103))
    paragraph(doc, 'Талдау нәтижесінде ақпаратты бір жерге жинау, операцияны санаттау және әрекеттен кейін '
                   'қалдықты бірден жаңарту интерфейстің негізгі шешімдері ретінде таңдалды.')

    page(doc, '03  /  ЖҮЙЕЛІК ТАЛДАУ', 'BPMN үдерісі',
         'Үдеріс моделінде шығысты енгізуден айлық шек көрсеткішінің жаңаруына дейінгі әрекеттер берілген.')
    figure(doc, assets, 'bpmn.png', '2-сурет. Шығысты тіркеу және бюджетке әсерін көрсету')
    heading(doc, 'Практикалық қолдану')
    paragraph(doc, 'Қолданушы шығыс формасын ашып, санатты, есепшотты, күнді және соманы көрсетеді. '
                   'Қолданба өрістерді тексереді. Шарт бұзылса, форма түзетуге қайтарылады.')
    paragraph(doc, 'Жарамды дерек сақталғаннан кейін қолданба тиісті санаттың айлық шығысын есептейді. '
                   'Бюджет қойылған санатта жұмсалған сома мен қалған шек жаңарады. Осылайша модельдегі '
                   'тексеру және есептеу қадамдары нақты интерфейс әрекеттеріне сәйкес келеді.')

    page(doc, '03  /  ЖҮЙЕЛІК ТАЛДАУ', 'SWOT-талдау',
         'Төрт бағыт жоба мүмкіндігін бағалауға және келесі жұмысты жоспарлауға көмектеседі.')
    figure(doc, assets, 'swot.png', '3-сурет. Қаржы жобасының SWOT-талдауы')
    table(doc, ('Бағыт', 'Жобаға қатысты тұжырым'), (
        ('Күшті жағы', 'Операциялар, айлық бюджет, жинақ және талдау бір қолданбада қолжетімді.'),
        ('Әлсіз жағы', 'Дерек бір құрылғыдағы SQLite файлына тәуелді, енгізу қолмен жүргізіледі.'),
        ('Мүмкіндік', 'Шағын топта пилоттық сынақ өткізіп, санаттарды қолданушылардың қажетіне бейімдеуге болады.'),
        ('Қауіп', 'Қаржы деректерінің сақталуына қатысты күмән қолданбаны пайдалануға кедергі келтіруі мүмкін.'),
    ), (36, 136))
    paragraph(doc, 'Жергілікті сақтау және бөлек сақтық көшірме қолданушыға дерегін өзі басқаруға '
                   'мүмкіндік береді. Пилотта жаңа қолданушының шығысты тіркеу жолы мен бюджет қалдығын '
                   'түсінуі бақылана алады.')


def architecture(doc, assets, metadata):
    page(doc, '04  /  АРХИТЕКТУРА', 'Жүйе құрылымы',
         'Қаржы интерфейсті, есептеу ережелерін және жергілікті дерекқорды байланыстырады.')
    figure(doc, assets, 'dfd.png', '4-сурет. Қолданушы, Қаржы және SQLite арасындағы деректер ағыны')
    table(doc, ('Құрамдас бөлік', 'Міндеті'), (
        ('main.py', 'Қолданбаны іске қосу, жеке немесе оқу дерекқорын таңдау.'),
        ('PySide6 · window.py, forms.py', 'Десктоп терезесін, формаларды және диаграммаларды көрсету.'),
        ('SQLite · store.py', 'Жазбаларды сақтау, өрістерді тексеру және қорытынды мәндерді есептеу.'),
        ('assistant.py', 'Қолдау көрсетілетін сұрақтарды дайын ережелермен өңдеп, дерекке сүйеніп жауап беру.'),
        ('csvio.py', 'Операцияларды CSV файлы арқылы жүктеу және шығару.'),
    ), (53, 119))
    versions = [
        f'{label} {metadata[key]}'
        for key, label in (
            ('python_version', 'Python'), ('pyside_version', 'PySide6'), ('sqlite_version', 'SQLite')
        )
        if metadata.get(key)
    ]
    if versions:
        doc.add_paragraph('Тексеру ортасы  /  ' + '  ·  '.join(versions), style='QarjySmall')

    page(doc, '04  /  АРХИТЕКТУРА', 'Деректер моделі',
         'Операция сомасы бүтін тиынмен сақталады. Бұл есептеуді қайталанатын және дәл етеді.')
    table(doc, ('Мән', 'Сақталатын дерек және байланыс'), (
        ('accounts · есепшот', 'Атауы және бастапқы қалдығы. Ақша қозғалыстары есепшотты көрсетеді.'),
        ('categories · санат', 'Атауы және кіріс немесе шығыс түрі. Операциялар мен бюджеттер санатқа байланысады.'),
        ('transactions · операция', 'Күні, сомасы, түрі, түсініктемесі және есепшоты. Аударымда қабылдайтын есепшот көрсетіледі.'),
        ('budgets · бюджет', 'Ай, шығыс санаты және шек сомасы. Жұмсалған сома операциялардан есептеледі.'),
        ('goals, contributions\nМақсат және жарна', 'Мақсат атауы, жоспарланған сома және жинақ жарналары. Әр жарна бір мақсатқа тиесілі.'),
        ('recurring · қайталану', 'Операция түрі, сома, кезең және келесі жоспарлы күн.'),
        ('app_meta · метадеректер', 'Қолданбаның дерекқорға қатысты қызметтік белгілері.'),
    ), (53, 119))
    heading(doc, 'Есептеу және тұтастық')
    paragraph(doc, 'Қалған бюджет айлық шектен тиісті санаттың шығысын шегеру арқылы есептеледі. '
                   'Айлық таза өзгеріс — кіріс пен шығыс айырмасы. Аударым екі есепшоттың қалдығына әсер етеді '
                   'және бөлек операция түрі ретінде сақталады. Операция мен оған байланысты жазбалардың '
                   'тұтастығы SQLite сыртқы кілттері мен транзакциялар арқылы тексеріледі.')
    heading(doc, 'Жергілікті сақтау')
    paragraph(doc, 'Операциялар мен бюджеттер дербес компьютердегі SQLite файлында, ал көрініс тақырыбы '
                   'Qt QSettings арқылы сақталады. Операцияны форма арқылы немесе CSV импортынан енгізуге болады.')


def interface(doc, assets):
    page(doc, '05  /  ИНТЕРФЕЙС', 'Экрандар және енгізу',
         'Төмендегі суреттер орындалатын Қаржы қолданбасынан алынды.')
    figure(doc, assets, 'screen-dashboard.png', '5-сурет. Басты шолу және қаржы көрсеткіштері',
           width=153, max_height=89)
    figure(doc, assets, 'screen-expense.png', '6-сурет. Шығыс операциясын тіркеу формасы',
           width=153, max_height=89)
    paragraph(doc, 'Бастапқы Figma жобасы экрандардың құрылымы мен көрнекі стиліне негіз болды. '
                   'Десктоп нұсқасында мәзір, негізгі көрсеткіштер және операция формасы іске асырылды.')

    page(doc, '05  /  ИНТЕРФЕЙС', 'Бюджет және көмекші',
         'Екі экран бір дерекке сүйенеді. Өзгерістер операция сақталған соң есептеледі.')
    figure(doc, assets, 'screen-budget.png', '7-сурет. Айлық санат шектері және орындалу барысы',
           width=153, max_height=89)
    figure(doc, assets, 'screen-helper.png', '8-сурет. Жергілікті көмекшінің дерекке сүйенген жауабы',
           width=153, max_height=89)
    paragraph(doc, 'Интерфейс қолданушыға айлық бюджет шегін көруге және шығындар туралы нақты сұраққа '
                   'жауап алуға көмектеседі. Ашық және қараңғы тақырып баптаулардан таңдалады.')


def usage_and_checks(doc, metadata, checks):
    page(doc, '06  /  ПАЙДАЛАНУ ЖӘНЕ ТЕКСЕРУ', 'Қолданбаны іске қосу',
         'Жоба бумасындағы README орнату және іске қосу қадамдарын қамтиды.')
    if metadata.get('repo_url'):
        paragraph(doc, 'GitHub репозиторийін жүктеп, терминалда жоба бумасын ашыңыз.')
    else:
        paragraph(doc, 'Жоба архивін шығарып, терминалда жоба бумасын ашыңыз.')
    script = (metadata.get('launch_command') or 'python main.py').removeprefix('python ')
    heading(doc, 'Linux және macOS')
    doc.add_paragraph('python3 -m venv .venv\n.venv/bin/python -m pip install -r requirements.txt\n'
                      f'.venv/bin/python {script}', style='QarjyCmd')
    heading(doc, 'Windows PowerShell')
    doc.add_paragraph('py -3 -m venv .venv\n.\\.venv\\Scripts\\python.exe -m pip install -r requirements.txt\n'
                      f'.\\.venv\\Scripts\\python.exe {script}', style='QarjyCmd')
    paragraph(doc, 'Оқу деректерін бөлек дерекқорда ашу үшін іске қосу пәрменінің соңына --demo параметрін қосыңыз.')
    heading(doc, 'Шығысты тіркеу мысалы')
    paragraph(doc, 'Операциялар бетін ашып, жаңа шығыс таңдаңыз. Есепшот, санат, күн және соманы '
                   'енгізіп, жазбаны сақтаңыз. Операция тізімін, есепшот қалдығын және тиісті санаттың '
                   'бюджетін тексеріңіз. Бюджет өзгерісін көру үшін сол ай мен санатқа шек орнатылған болуы керек.')
    if metadata.get('demo_result'):
        callout(doc, 'Тексерілген оқу мысалы', metadata['demo_result'])
    heading(doc, 'Тексеру тәртібі')
    paragraph(doc, 'Функцияларды тексергенде жеке жұмыс базасынан бөлек дерекқор қолданылады. '
                   'Қадамнан кейін экранның күйі, есептелген мән немесе файлдың пайда болуы бақыланады. '
                   'Қолданушы ағындарының толық тізімі А қосымшасында берілген.')

    page(doc, '06  /  ПАЙДАЛАНУ ЖӘНЕ ТЕКСЕРУ', 'Тексеру нәтижелері',
         'Төмендегі кестеде орындалған тексерулер мен алынған нәтижелер көрсетілген.')
    system = [metadata[key] for key in ('platform', 'checked_on') if metadata.get(key)]
    if system:
        doc.add_paragraph('Орта және күн  /  ' + '  ·  '.join(system), style='QarjySmall')
    if metadata.get('test_command'):
        doc.add_paragraph(metadata['test_command'], style='QarjyCmd')
    if metadata.get('test_summary'):
        paragraph(doc, metadata['test_summary'])
    if checks:
        table(doc, ('Тексеру', 'Қадам және күту', 'Бақыланған нәтиже'), (
            (f"{record['id']}  {record['scenario']}",
             '\n'.join(filter(None, (record['steps'], record['expected']))),
             '\n'.join(filter(None, (record['actual'], record['status']))))
            for record in checks
        ), (38, 71, 63))
    else:
        paragraph(doc, 'Қайталанатын интерфейс қадамдары және олардың бақыланған нәтижелері '
                       'А қосымшасындағы 48 жолда көрсетілген.')
    heading(doc, 'Тексерудің ауқымы')
    paragraph(doc, 'Нәтижелер осы орындалымға және қолданылған оқу деректеріне қатысты. '
                   'Өмірдегі қаржы әдетіне ықпалды бағалау үшін қолданбаны ұзақ уақыт қолдану қажет.')


def conclusion(doc, metadata):
    page(doc, '07  /  ҚОРЫТЫНДЫ', 'Қорытынды',
         'Қаржы дербес компьютерде күнделікті операцияны тіркеп, сол деректерден бюджет пен жинақ күйін шығаруға мүмкіндік береді.')
    paragraph(doc, 'Исикава диаграммасы шығыс туралы деректің шашырау себептерін талдауға көмектесті. '
                   'BPMN енгізілген мәнді тексеру, операцияны сақтау және бюджет көрсеткішін жаңарту '
                   'қадамдарын ашып берді. SWOT-талдау жергілікті қолданбаның артықшылықтарын, '
                   'шектеулерін және тәжірибелік тексеруде бақыланатын бағыттарын анықтады.')
    paragraph(doc, 'Жобада есепшот, операция, бюджет, жинақ және талдау экрандары біріктірілді. '
                   'Көмекші жергілікті жазбаларға сүйеніп қолдау көрсетілетін сұрақтарға жауап береді. '
                   'Келесі қадам ретінде жаңа қолданушылардың операция тіркеу және бюджет шегін түсіну '
                   'сценарийлерін бақылап, олардың пікірінен кейін енгізу формасын жетілдіруге болады.')
    heading(doc, 'Жоба материалдары')
    repo_url = metadata.get('repo_url')
    if repo_url:
        row = doc.add_paragraph()
        hyperlink(row, 'GitHub репозиторийі', repo_url)
        doc.add_paragraph(repo_url, style='QarjySmall')
    else:
        paragraph(doc, 'GitHub-та жариялау жаңа репозиторий ашуға берілетін рұқсатты күтуде.')
    row = doc.add_paragraph()
    hyperlink(row, 'Figma интерфейс жобасы', FIGMA_URL)
    doc.add_paragraph(FIGMA_URL, style='QarjySmall')
    heading(doc, 'Авторлар')
    paragraph(doc, ' және '.join(AUTHORS))


def appendix(doc, transitions):
    for offset in range(0, len(transitions), 8):
        batch = transitions[offset:offset + 8]
        lead = ('Әр жолда бастапқы күй, орындалатын әрекет, кейінгі күй және тексерілген нәтиже берілген.')
        if offset == 0:
            lead = (
                'Жеті негізгі беттің әрқайсысынан қалған алтауына өтуге болады. Бұл 42 ауысым береді. '
                'Баптау, қайталанатын операция және санат беттеріне кіру мен кері қайту тағы 6 ауысымды құрайды.'
            )
        page(doc, 'А ҚОСЫМШАСЫ  /  ИНТЕРФЕЙС АУЫСЫМДАРЫ',
             f'А. {offset + 1:02d}–{offset + len(batch):02d} ауысым',
             lead)
        table(doc, ('№', 'Бастапқы күй', 'Әрекет', 'Кейінгі күй және нәтиже'), (
            (record['id'],
             '\n'.join(filter(None, (record['subject'], record['origin']))),
             record['action'],
             '\n'.join(dict.fromkeys(filter(None, (record['destination'], record['result'], record['evidence'])))))
            for record in batch
        ), (18, 41, 48, 65))


def read_metadata(path):
    metadata = json.loads(path.read_text(encoding='utf-8'))
    repo_url = metadata.get('repo_url')
    if not repo_url:
        return metadata
    address = urlparse(repo_url)
    if address.scheme != 'https' or address.netloc != 'github.com' or not re.fullmatch(
        r'/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/?', address.path
    ):
        raise ValueError('evidence.json must contain the actual https://github.com/owner/repository URL')
    return metadata


def read_records(path, columns):
    with path.open(encoding='utf-8-sig', newline='') as source:
        reader = csv.DictReader(source)
        if reader.fieldnames is None:
            raise ValueError(f'Empty CSV: {path}')
        missing = set(columns).difference(reader.fieldnames)
        if missing:
            raise ValueError(f'{path} is missing columns: {", ".join(sorted(missing))}')
        return [{name: (record[name] or '').strip() for name in columns} for record in reader]


def build(args):
    metadata = read_metadata(args.evidence)
    transition_columns = ('id', 'subject', 'origin', 'action', 'destination', 'result', 'evidence')
    transitions = read_records(args.transitions, transition_columns)
    if len(transitions) != 48 or len({row['id'] for row in transitions}) != 48:
        raise ValueError('The transition evidence must contain exactly 48 unique rows')
    if any(not all(row[key] for key in ('id', 'origin', 'action', 'destination', 'result')) for row in transitions):
        raise ValueError('Each transition must identify its initial state, action, next state, and observed result')
    check_columns = ('id', 'scenario', 'steps', 'expected', 'actual', 'status')
    checks = read_records(args.checks, check_columns) if args.checks else []
    if any(not record['actual'] or not record['status'] for record in checks):
        raise ValueError('Verification rows require an observed result and a status')

    doc = prepare_document()
    cover(doc, metadata)
    overview(doc)
    requirements(doc)
    use_cases(doc)
    analysis_sections(doc, args.assets)
    architecture(doc, args.assets, metadata)
    interface(doc, args.assets)
    usage_and_checks(doc, metadata, checks)
    conclusion(doc, metadata)
    appendix(doc, transitions)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    doc.save(args.output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--evidence', type=Path, required=True)
    parser.add_argument('--transitions', type=Path, required=True)
    parser.add_argument('--checks', type=Path)
    parser.add_argument('--assets', type=Path, default=PROJECT_ROOT / 'docs' / 'assets')
    parser.add_argument('--output', type=Path, default=PROJECT_ROOT / 'docs' / 'Qarjy_Report_KZ.docx')
    build(parser.parse_args())


if __name__ == '__main__':
    main()
