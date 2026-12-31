#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Калькулятор расхода в самотечной канализационной трубе — версия с интерфейсом
(Kivy). Работает в Pydroid 3: установите пакет kivy и запустите файл.
Формулы полностью повторяют файл 'Расчёт расхода воды.xls' (строка 5).

Два режима расчёта:
- 'Ручной ввод'     — пять параметров вводятся вручную;
- 'Из базы данных'  — диаметр, длина, перепад и материал берутся из pipes.csv
                      (столбцы: id, OD, L, dz, material, material_id, begin, end),
                      пользователь вводит только заполнение h/D и id участка.
"""

# --- Проверка Kivy (чтобы без библиотеки не падало с непонятной ошибкой) ---
try:
    from kivy.app import App
    from kivy.uix.gridlayout import GridLayout
    from kivy.uix.scrollview import ScrollView
    from kivy.uix.label import Label
    from kivy.uix.textinput import TextInput
    from kivy.uix.spinner import Spinner, SpinnerOption
    from kivy.uix.button import Button
    from kivy.graphics import Color, RoundedRectangle
    from kivy.core.window import Window
    from kivy.utils import platform
    from kivy.metrics import dp, sp
    KIVY_OK = True
except ImportError:
    KIVY_OK = False

import csv
import math
import os
import sys

CSV_NAME = 'pipes.csv'

if KIVY_OK:
    Window.clearcolor = (0.18, 0.31, 0.31, 1)

# --- Таблицы из файла (строки 7-13 / 7-16) -------------------------------

# E7:E13 -> K7:K13 : стандартные наружные диаметры -> внутренние.
# Если диаметр не из таблицы, внутренний = наружный * 0,94 (исключение в K5).
OD_TO_ID = {110: 104, 160: 150, 200: 190, 250: 235, 315: 297,
            400: 377, 500: 471}

# I7:I9 : материал -> (коэф. шероховатости J, макс. скорость T)
MATERIALS = {
    'пластик, металл':  {'n': 0.012, 'vmax': 8.0},
    'керамика, бетон':  {'n': 0.014, 'vmax': 4.0},
    'другое':           {'n': 0.013, 'vmax': 4.0},
}

# Подписи для выпадающего списка
MATERIAL_LABELS = [
    'пластик, металл',
    'керамика, бетон',
    'другое',
]

# Номер материала в CSV (столбец material_id) -> название материала
MATERIAL_BY_NUM = {
    '1': 'пластик, металл',
    '2': 'керамика, бетон',
    '3': 'другое',
}

# U7:U16 (интервалы диаметра) -> S7:S15 (мин. скорость самоочищения)
VMIN_TABLE = [(300, 0.7), (450, 0.8), (600, 0.9), (900, 1.0),
              (1000, 1.1), (1500, 1.2), (1600, 1.3), (2000, 1.5), (3000, 1.6)]


def vmin_lookup(id_mm):
    """S5: мин. скорость самоочищения по интервалам диаметра."""
    for limit, v in VMIN_TABLE:
        if id_mm <= limit:
            return v
    return VMIN_TABLE[-1][1]          # выше 3000 мм


def calc(od, length, dz, h_over_d, material):
    """Возвращает словарь со всеми расчётными ячейками строки 5.
    Заполнение h/D больше 0,7 не блокирует расчёт — даёт предупреждение."""
    if material not in MATERIALS:
        raise ValueError('Материал не из списка')
    if od <= 0:
        raise ValueError('Диаметр должен быть положительным числом')
    if not 0 < h_over_d <= 1:
        raise ValueError('Заполнение h/D должно быть в диапазоне (0; 1]')
    if length <= 0:
        raise ValueError('Длина должна быть больше нуля')
    if dz <= 0:
        raise ValueError('Перепад высот должен быть больше нуля')

    # --- расчётные ячейки -------------------------------------------------
    n = MATERIALS[material]['n']                    # J5
    if od in OD_TO_ID:
        id_mm = float(OD_TO_ID[od])                 # K5: диаметр из таблицы
        id_note = 'стандартный ряд'
    else:
        id_mm = od * 0.94                           # K5: исключение из файла
        id_note = 'вне стандартного ряда'
    i = dz / length                                 # L5 = G5/F5
    theta = 2 * math.acos(1 - 2 * h_over_d)         # R5 = 2*ACOS(1-2*H5)
    D = id_mm / 1000.0                              # диаметр в м
    A = (D ** 2 / 8) * (theta - math.sin(theta))    # N5
    P = D * theta / 2                               # Q5
    R = A / P                                       # P5
    C = R ** (1 / 6) / n                            # O5 (Шези)
    V = (1 / n) * R ** (2 / 3) * math.sqrt(i)       # M5 (Маннинг)
    Q_m3s = V * A                                   # B5
    vmin = vmin_lookup(id_mm)                       # S5
    vmax = MATERIALS[material]['vmax']              # T5
    i_min = 0.008 if id_mm < 200 else 0.007         # V5

    # --- проверки (аналог условного форматирования) ------------------------
    red = []
    if V > vmax or V < vmin:                        # M5 > T5 или M5 < S5
        red.append(f'СКОРОСТЬ {V:.2f} м/с вне диапазона '
                   f'[{vmin:.1f} … {vmax:.1f}] м/с')
    if i < i_min:                                   # L5 < V5
        red.append(f'УКЛОН {i:.4f} меньше миним. {i_min}')

    # Предупреждения: расчёт выполняется, но результат выходит за нормы
    warn = []
    if h_over_d > 0.7:
        warn.append(f'Заполнение h/D = {h_over_d:.2f} больше допустимого 0.7')

    return {
        'E5': od, 'F5': length, 'G5': dz, 'H5': h_over_d, 'I5': material,
        'J5': n, 'K5': id_mm, 'K5_note': id_note, 'L5': i, 'M5': V,
        'N5': A, 'O5': C, 'P5': R, 'Q5': P, 'R5': theta,
        'A5': Q_m3s * 1000,          # л/с
        'B5': Q_m3s,                 # м3/с
        'C5': Q_m3s * 3600,          # м3/час
        'D5': Q_m3s * 3600 * 24,     # м3/сут
        'S5': vmin, 'T5': vmax, 'V5': i_min,
        'red_flags': red,
        'warn_flags': warn,
    }


# --- Работа с CSV-файлом участков -----------------------------------------

def parse_float(s):
    """Число с запятой или точкой."""
    return float(str(s).strip().replace(',', '.'))


def fmt_num(x):
    """Число строкой с запятой — как принято в русских таблицах."""
    s = f'{x:g}'
    return s.replace('.', ',')


def csv_paths():
    """Куда смотреть в поисках pipes.csv."""
    if getattr(sys, 'frozen', False):
        # Работаем из exe (PyInstaller): искать рядом с самим exe
        here = os.path.dirname(sys.executable)
    elif '__file__' in globals():
        here = os.path.dirname(os.path.abspath(__file__))
    else:
        here = os.getcwd()
    return [
        os.path.join(here, CSV_NAME),
        os.path.join('/storage/emulated/0/Download', CSV_NAME),
        os.path.join('/storage/emulated/0', CSV_NAME),
    ]



def find_csv_file():
    for p in csv_paths():
        if os.path.isfile(p):
            return p
    return None


_PIPE_CACHE = {'key': None, 'data': None, 'errors': None}

def load_pipes(path):
    """Читает CSV с участками. Возвращает (словарь по id, список ошибок).
    Файл перечитывается только когда он изменился (кеш по времени правки)."""
    try:
        key = (os.path.abspath(path), os.path.getmtime(path))
    except OSError:
        return {}, []
    if _PIPE_CACHE['key'] == key:
        return _PIPE_CACHE['data'], _PIPE_CACHE['errors']
    raw = open(path, 'rb').read()
    text = None
    for enc in ('utf-8-sig', 'cp1251'):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        raise ValueError('не удалось прочитать файл (кодировка?)')

    data, errors = {}, []
    reader = csv.DictReader(text.splitlines())
    for row in reader:
        ln = reader.line_num
        pid = (row.get('id') or '').strip()
        if not pid:
            continue
        try:
            od = parse_float(row['OD'])
            if od == int(od):
                od = int(od)
            L = parse_float(row['L'])
            dz = parse_float(row['dz'])
            mid = str(row.get('material_id', '')).strip()
            mat = MATERIAL_BY_NUM.get(mid)
            if mat is None:
                raise ValueError(f'материал № "{mid}" — не 1, 2 или 3')
        except KeyError as e:
            errors.append(f'строка {ln}: нет колонки {e}')
            continue
        except ValueError as e:
            errors.append(f'строка {ln}: {e}')
            continue
        data[pid] = {'od': od, 'L': L, 'dz': dz, 'material': mat,
                     'begin': (row.get('begin') or '').strip(),
                     'end': (row.get('end') or '').strip()}
    _PIPE_CACHE.update(key=key, data=data, errors=errors)
    return data, errors


def find_pipe(data, query):
    """Ищет участок: точная строка ('05', '001') или число ('5' -> '05')."""
    q = query.strip()
    if q in data:
        return q
    if q.isdigit():
        qn = int(q)
        for pid in data:
            if pid.isdigit() and int(pid) == qn:
                return pid
    return None


# --- Интерфейс -------------------------------------------------------------

# Поля ввода: ключ -> подпись (порядок: заполнение, затем D, длина, перепад)
FIELD_DEFS = [
    ('H5', 'Заполнение h/D\n(не более 0.7)'),
    ('E5', 'Наруж. D, мм'),
    ('F5', 'Длина, м'),
    ('G5', 'Перепад высот, м'),
]

# Результаты: ключ -> подпись -> формат
RESULT_DEFS = [
    ('A5', 'Расход, л/с', '.2f'),
    ('B5', 'Расход, м3/с', '.4f'),
    ('C5', 'Расход, м3/час', '.1f'),
    ('D5', 'Расход, м3/сут', '.1f'),
    ('J5', 'Коэф. шероховатости', '.3f'),
    ('K5', 'Внутренний диаметр, мм', '.0f'),
    ('L5', 'Уклон', '.5f'),
    ('M5', 'Скорость, м/с', '.4f'),
    ('N5', 'Площадь сечения, м2', '.6f'),
    ('O5', 'Коэф. Шези', '.3f'),
    ('P5', 'Гидравл. радиус, м', '.5f'),
    ('Q5', 'Смоч. периметр, м', '.5f'),
    ('R5', 'Центральный угол, рад', '.5f'),
]

WHITE = (1, 1, 1, 1)
LIGHT = (1, 1, 1, 1)
RED_BG = (0.78, 0.12, 0.12, 1)
GREEN_BG = (0.10, 0.55, 0.22, 1)
ORANGE_BG = (0.85, 0.52, 0.05, 1)
FIELD_BG = (1, 1, 1, 1)          # обычное белое поле
FIELD_BG_OFF = (0.72, 0.72, 0.78, 1)   # серое неактивное поле

MODE_LABELS = ['Ручной ввод', 'Из базы данных']


def is_db_mode(mode_text):
    """True, если выбран режим 'Из базы данных'."""
    return 'баз' in mode_text.lower()


def float_filter(substring, *args, **kwargs):
    """Фильтр ввода: цифры, запятая и точка (запятая конвертируется позже)."""
    return ''.join(c for c in substring if c.isdigit() or c in ',.')


if KIVY_OK:

    if platform not in ('android', 'ios'):
        Window.size = (480, 800)

    class BigOption(SpinnerOption):
        """Крупный шрифт для пунктов выпадающих списков."""
        font_size=sp(22)

    class BigSpinner(Spinner):
        """Выпадающий список с крупными пунктами."""
        option_cls = BigOption

    class Plate(Label):
        """Надпись на цветной плашке со скруглёнными углами."""
        def __init__(self, bg=(0, 0, 0, 0), **kw):
            super().__init__(**kw)
            with self.canvas.before:
                self._c = Color(*bg)
                self._r = RoundedRectangle(pos=self.pos, size=self.size,
                                           radius=[10])
            self.bind(pos=self._sync, size=self._sync)

        def _sync(self, *args):
            self._r.pos = self.pos
            self._r.size = self.size

        def set_bg(self, rgba):
            self._c.rgba = rgba

    class CalcApp(App):
        title = 'Калькулятор Чернова'

        @staticmethod
        def _bind_text_size(inst):
            """Привязывает text_size к ширине — работает halign и перенос строк."""
            inst.bind(width=lambda w, val: setattr(w, 'text_size', (val, None)))

        def build(self):
            # Внешний одноколоночный контейнер: в нём заголовок, кнопка и
            # плашки занимают всю ширину. Внутри — две двухколоночные сетки:
            # поля ввода и результаты. Так подписи и значения всегда на одном
            # уровне, а «широкие» элементы не ломают чётность ячеек.
            root = ScrollView()

            outer = GridLayout(cols=1, spacing=10, padding=15,
                               size_hint_y=None)
            outer.bind(minimum_height=outer.setter('height'))
            root.add_widget(outer)

            # Заголовок (на всю ширину)
            head = Label(text='Калькулятор Чернова',
                         size_hint=(1, None), height=dp(60),
                         bold=True, font_size=sp(20), color=LIGHT)
            outer.add_widget(head)

            # --- Секция ввода: подпись + поле в две колонки ----------------
            fields = GridLayout(cols=2, spacing=10, size_hint_y=None)
            fields.bind(minimum_height=fields.setter('height'))
            outer.add_widget(fields)

            self.inputs = {}

            # 1) Заполнение h/D
            fields.add_widget(Label(text=FIELD_DEFS[0][1],
                                    size_hint=(1, None), height=dp(54),
                                    font_size=sp(22)))
            ti = TextInput(multiline=False, size_hint=(1, None),
                           height=dp(54), font_size=sp(22),
                           input_filter=float_filter, write_tab=False,
                           background_color=FIELD_BG)
            self.inputs['H5'] = ti
            fields.add_widget(ti)

            # 2) Режим: подпись + выпадающий список
            fields.add_widget(Label(text='Режим', size_hint=(1, None),
                                    height=dp(54), font_size=sp(22)))
            self.mode = BigSpinner(text='Выбрать',
                                   values=MODE_LABELS,
                                   size_hint=(1, None), height=dp(54),
                                   font_size=sp(22))
            self.mode.bind(text=lambda inst, val: self._apply_mode(val))
            fields.add_widget(self.mode)

            # 3-5) Наружный D, Длина, Перепад высот
            for key, name in FIELD_DEFS[1:]:
                fields.add_widget(Label(text=name, size_hint=(1, None),
                                        height=dp(54), font_size=sp(22)))
                ti = TextInput(multiline=False, size_hint=(1, None),
                               height=dp(54), font_size=sp(22),
                               input_filter=float_filter if key != 'E5' else 'int',
                               write_tab=False,
                               background_color=FIELD_BG)
                self.inputs[key] = ti
                fields.add_widget(ti)

            # 6) Материал: подпись + выпадающий список
            fields.add_widget(Label(text='Материал', size_hint=(1, None),
                                    height=dp(54), font_size=sp(22)))
            self.mat = BigSpinner(text='Выбрать',
                                  values=MATERIAL_LABELS,
                                  size_hint=(1, None), height=dp(54),
                                  font_size=sp(22))
            fields.add_widget(self.mat)

            # 7) id участка (активен только в режиме базы данных)
            fields.add_widget(Label(text='id участка', size_hint=(1, None),
                                    height=dp(54), font_size=sp(22)))
            self.in_id = TextInput(multiline=False, size_hint=(1, None),
                                   height=dp(54), font_size=sp(22),
                                   input_filter='int', write_tab=False,
                                   background_color=FIELD_BG_OFF,
                                   disabled=True)
            self.in_id.bind(text=self._on_id_text)
            fields.add_widget(self.in_id)

            # --- Кнопка и служебные плашки (на всю ширину) -----------------
            btn = Button(text='РАССЧИТАТЬ', size_hint=(1, None),
                         height=dp(78), font_size=sp(27), bold=True)
            btn.bind(on_press=self.on_calculate)
            outer.add_widget(btn)

            # Плашка ошибки (красная, когда есть сообщение)
            self.err = Plate(bg=(0, 0, 0, 0), text='', size_hint=(1, None),
                             height=dp(44), font_size=sp(21), color=WHITE,
                             halign='center', valign='middle')
            self.err.bind(width=lambda inst, w: setattr(inst, 'text_size', (w, None)))
            outer.add_widget(self.err)

            # Строка адресов начала и конца участка (режим базы данных)
            self.addr = Plate(bg=(0, 0, 0, 0), text='', size_hint=(1, None),
                              height=dp(1), font_size=sp(21), color=LIGHT,
                              halign='center', valign='middle')
            self.addr.bind(width=lambda inst, w: setattr(inst, 'text_size', (w, None)))
            outer.add_widget(self.addr)

            # Примечание о внутреннем диаметре (белым — лучше видно)
            self.knote = Label(text='', size_hint=(1, None), height=dp(38),
                               font_size=sp(20), color=WHITE)
            self.knote.bind(width=lambda inst, w: setattr(inst, 'text_size', (w, None)))
            outer.add_widget(self.knote)

            # --- Секция результатов: подпись + значение в две колонки ------
            # Подписи выровнены по правому краю левой колонки, значения — по
            # левому краю правой: пары «подпись — значение» сходятся к середине.
            results = GridLayout(cols=2, spacing=10, size_hint_y=None)
            results.bind(minimum_height=results.setter('height'))
            outer.add_widget(results)

            self.res = {}
            for key, name, fmt in RESULT_DEFS:
                lbl = Label(text=name, size_hint=(1, None),
                            height=dp(44), font_size=sp(21),
                            halign='right')
                self._bind_text_size(lbl)
                results.add_widget(lbl)
                lb = Label(text='—', size_hint=(1, None), height=dp(44),
                           font_size=sp(22), bold=True, color=LIGHT,
                           halign='left')
                self._bind_text_size(lb)
                self.res[key] = lb
                results.add_widget(lb)

            # Плашка проверок: красная (нарушения), оранжевая (предупреждение)
            # или зелёная (всё в норме); текст всегда белый.
            self.flags = Plate(bg=GREEN_BG, text='', size_hint=(1, None),
                               height=dp(88), font_size=sp(21), color=WHITE,
                               halign='left', valign='middle')
            self.flags.bind(width=lambda inst, w: setattr(inst, 'text_size', (w, None)))
            outer.add_widget(self.flags)

            # Режим применяется ПОСЛЕ создания всех виджетов — иначе
            # обращение к ещё не созданным элементам роняло приложение.
            self._apply_mode(self.mode.text)

            return root

        def _apply_mode(self, mode_text):
            """Включает/выключает поля в зависимости от режима.
            При переходе в режим базы данных неактивные поля очищаются —
            значения из базы появятся в них, когда будет введён id."""
            db_mode = is_db_mode(mode_text)
            for key in ('E5', 'F5', 'G5'):
                self.inputs[key].disabled = db_mode
                self.inputs[key].background_color = \
                    FIELD_BG_OFF if db_mode else FIELD_BG
                if db_mode:
                    self.inputs[key].text = ''
            self.mat.disabled = db_mode
            if db_mode:
                self.mat.text = 'Выбрать'
            self.in_id.disabled = not db_mode
            self.in_id.background_color = \
                FIELD_BG if db_mode else FIELD_BG_OFF
            # Плашка адресов есть не всегда (защита от обращения до build)
            if hasattr(self, 'addr'):
                self.addr.text = ''
                self.addr.height = dp(1)
                self.addr.set_bg((0, 0, 0, 0))

        def _fill_db_fields(self, pipe):
            """Показывает в неактивных полях значения, взятые из базы данных."""
            self.inputs['E5'].text = fmt_num(pipe['od'])
            self.inputs['F5'].text = fmt_num(pipe['L'])
            self.inputs['G5'].text = fmt_num(pipe['dz'])
            self.mat.text = pipe['material']

        def _on_id_text(self, instance, value):
            """При вводе id в режиме базы данных подтягивает значения участка
            в неактивные поля (тихо, без ошибок — расчёт всё равно проверит)."""
            if not is_db_mode(self.mode.text):
                return
            q = value.strip()
            if not q:
                return
            path = find_csv_file()
            if path is None:
                return
            try:
                data, errors = load_pipes(path)
            except ValueError:
                return
            pid = find_pipe(data, q)
            if pid is None:
                return
            self._fill_db_fields(data[pid])

        def _show_error(self, text):
            self.err.text = text
            self.err.set_bg(RED_BG)
            self.err.height = 39 * (text.count('\n') + 1) + 36

        def on_calculate(self, instance):
            self.err.set_bg((0, 0, 0, 0))
            self.err.text = ''
            self.err.height = dp(44)
            self.addr.set_bg((0, 0, 0, 0))
            self.addr.text = ''
            self.addr.height = dp(1)

            # Заполнение вводится в обоих режимах
            hs = self.inputs['H5'].text.strip().replace(',', '.')
            if not hs:
                self._show_error('Введите заполнение h/D')
                return
            try:
                h_over_d = float(hs)
            except ValueError:
                self._show_error('Заполнение h/D — число (запятая или точка)')
                return

            if is_db_mode(self.mode.text):
                # --- режим базы данных ---------------------------------------
                query = self.in_id.text.strip()
                if not query:
                    self._show_error('Введите id участка')
                    return
                path = find_csv_file()
                if path is None:
                    self._show_error(f'Файл {CSV_NAME} не найден.\n'
                                     f'Положите его рядом со скриптом '
                                     f'или в папку Download')
                    return
                try:
                    data, errors = load_pipes(path)
                except ValueError as e:
                    self._show_error(f'Ошибка чтения {CSV_NAME}: {e}')
                    return
                pid = find_pipe(data, query)
                if pid is None:
                    sample = ', '.join(list(data)[:10])
                    self._show_error(f'Участок "{query}" не найден')
                    return
                pipe = data[pid]
                od, length, dz, material = (pipe['od'], pipe['L'],
                                            pipe['dz'], pipe['material'])
                # Показать значения участка в неактивных полях
                self._fill_db_fields(pipe)
                self.addr.text = f'Участок {pid}:\n {pipe["begin"]} — {pipe["end"]}'
                self.addr.height = dp(44)
                # Замечания о пропущенных строках файла — не мешают расчёту
                if errors:
                    self._show_error('В файле пропущены строки:\n'
                                     + '\n'.join(errors[:3]))
            else:
                # --- ручной ввод ---------------------------------------------
                try:
                    od = int(self.inputs['E5'].text.strip())
                    length = float(self.inputs['F5'].text.strip().replace(',', '.'))
                    dz = float(self.inputs['G5'].text.strip().replace(',', '.'))
                except ValueError:
                    self._show_error('Заполните все поля числами '
                                     '(запятая или точка)')
                    return
                material = self.mat.text
                if material not in MATERIALS:
                    self._show_error('Выберите материал из списка')
                    return

            try:
                r = calc(od, length, dz, h_over_d, material)
            except ValueError as e:
                self._show_error(f'Ошибка: {e}')
                return

            for key, name, fmt in RESULT_DEFS:
                self.res[key].text = format(r[key], fmt)
            self.knote.text = 'Внутр. диаметр: ' + r['K5_note']

            viol = r['red_flags']
            warn = r['warn_flags']
            if viol:
                txt = 'ВНИМАНИЕ!\n' + '\n'.join(viol + warn)
                self.flags.set_bg(RED_BG)
            elif warn:
                txt = 'ПРЕДУПРЕЖДЕНИЕ\n' + '\n'.join(warn)
                self.flags.set_bg(ORANGE_BG)
            else:
                txt = 'Скорость и уклон — в норме.'
                self.flags.set_bg(GREEN_BG)
            self.flags.text = txt
            self.flags.halign = 'left'
            self.flags.valign = 'middle'
            self.flags.height = 39 * (txt.count('\n') + 1) + 36


else:
    CalcApp = None


if __name__ == '__main__':
    if KIVY_OK:
        CalcApp().run()
    else:
        print('Не установлен Kivy.')
        print('В Pydroid 3: меню (три полоски) -> Pip -> в строке поиска '
              'введите kivy -> INSTALL.')
        print('После установки запустите файл ещё раз.')
        try:
            input('Нажмите Enter для выхода...')
        except EOFError:
            pass
