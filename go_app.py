# -*- coding: utf-8 -*-
"""
碁盤 変化図記録アプリ（Kivy版 / Android アプリとしてインストールできます）

棋譜の処理は go_core.py（Tkinter版と同じコード）、この go_app.py は画面だけを担当します。
起動の入口は main.py（エラーで落ちたとき、次の起動で原因を画面に出す）です。
  - 縦画面: 碁盤の下にボタン。横画面: 碁盤の右にボタン。
  - 路数は初回に選び、メニューの「路数を変える」でいつでも変えられます（路数ごとに別ファイル）。
  - 日本語フォント: アプリのフォルダに jp.ttf（または jp.otf）を置くとそれを使います。
    なければ Android 内蔵の日本語フォントを探します。
"""

import json
import os
import time

from kivy.app import App
from kivy.clock import Clock
from kivy.core.clipboard import Clipboard
from kivy.core.text import Label as CoreLabel
from kivy.core.text import LabelBase
from kivy.core.window import Window
from kivy.graphics import Color, Ellipse, Line, Rectangle
from kivy.lang import Builder
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.modalview import ModalView
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput
from kivy.uix.togglebutton import ToggleButton
from kivy.uix.widget import Widget
from kivy.utils import get_color_from_hex, platform

import go_core as core
from go_core import BLACK, EMPTY, WHITE

HERE = os.path.dirname(os.path.abspath(__file__))
APP_VERSION = '1.0.10'      # buildozer.spec の version と同じ値にする（Android では端末に入っている版を直接読む）


def app_version():
    if platform == 'android':
        try:
            from jnius import autoclass
            act = autoclass('org.kivy.android.PythonActivity').mActivity
            return act.getPackageManager().getPackageInfo(act.getPackageName(), 0).versionName
        except Exception:
            pass
    return APP_VERSION

# ---------------------------------------------------------------------------
# 日本語フォント
# ---------------------------------------------------------------------------
FONT_CANDIDATES = [
    os.path.join(HERE, 'jp.ttf'), os.path.join(HERE, 'jp.otf'), os.path.join(HERE, 'jp.ttc'),
    '/system/fonts/NotoSansCJK-Regular.ttc', '/system/fonts/NotoSerifCJK-Regular.ttc',
    '/system/fonts/NotoSansJP-Regular.otf', '/system/fonts/NotoSansCJKjp-Regular.otf',
    '/system/fonts/SourceHanSansJP-Regular.otf', '/system/fonts/DroidSansJapanese.ttf',
    '/system/fonts/DroidSansFallback.ttf', '/system/fonts/DroidSansFallbackFull.ttf',
    # パソコンで試すとき
    'C:/Windows/Fonts/meiryo.ttc', 'C:/Windows/Fonts/YuGothM.ttc', 'C:/Windows/Fonts/msgothic.ttc',
    '/System/Library/Fonts/Hiragino Sans GB.ttc', '/Library/Fonts/Arial Unicode.ttf',
    '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc',
]
FONT = next((p for p in FONT_CANDIDATES if os.path.exists(p)), None)
if FONT:
    LabelBase.register(name='JP', fn_regular=FONT, fn_bold=FONT)
FONT_NAME = 'JP' if FONT else 'Roboto'

Builder.load_string(f"""
<Label>:
    font_name: '{FONT_NAME}'
<TextInput>:
    font_name: '{FONT_NAME}'
<LLabel@Label>:
    text_size: self.size
    valign: 'middle'
""")

# ---------------------------------------------------------------------------
# 色
# ---------------------------------------------------------------------------
def hexc(h, a=1.0):
    r, g, b, _ = get_color_from_hex(h)
    return (r, g, b, a)


C_WOOD = hexc(core.COLOR_WOOD)
C_INK = hexc(core.COLOR_INK)
C_SHU = hexc(core.COLOR_SHU)

# 画面の配色（盤の木目・石の色は共通。背景・パネル・文字・ボタンの色だけ切り替える）
THEMES = {
    'dark': dict(bg=core.COLOR_BG, panel=core.COLOR_PANEL, paper=core.COLOR_PAPER,
                 btn='#2e2b27', btn_down='#4a453d', tbtn_down='#7a3a2a', gray='#8f8878'),
    'light': dict(bg='#f1eee6', panel='#e4dfd3', paper='#231f1a',
                  btn='#d3cdbd', btn_down='#b9b19d', tbtn_down='#e3a896', gray='#6a6456'),
}
THEME_NAMES = (('dark', '黒背景'), ('light', '白背景'))
theme_name = 'dark'
C_BG = C_PANEL = C_PAPER = C_BTN = C_GRAY = C_BTN_DOWN = C_TBTN_DOWN = None


def apply_theme(name):
    global theme_name, C_BG, C_PANEL, C_PAPER, C_BTN, C_GRAY, C_BTN_DOWN, C_TBTN_DOWN
    if name not in THEMES:
        name = 'dark'
    t = THEMES[name]
    theme_name = name
    C_BG, C_PANEL, C_PAPER = hexc(t['bg']), hexc(t['panel']), hexc(t['paper'])
    C_BTN, C_GRAY = hexc(t['btn']), hexc(t['gray'])
    C_BTN_DOWN, C_TBTN_DOWN = hexc(t['btn_down']), hexc(t['tbtn_down'])


apply_theme('dark')


class Btn(Button):
    def __init__(self, text='', font_size=sp(15), **kw):
        kw.setdefault('background_normal', '')
        kw.setdefault('background_down', '')
        kw.setdefault('background_color', C_BTN)
        kw.setdefault('color', C_PAPER)
        super().__init__(text=text, font_size=font_size, **kw)
        self.bind(state=self._on_state)

    def _on_state(self, *a):
        self.background_color = C_BTN_DOWN if self.state == 'down' else C_BTN


class TBtn(ToggleButton):
    def __init__(self, text='', **kw):
        kw.setdefault('background_normal', '')
        kw.setdefault('background_down', '')
        kw.setdefault('color', C_PAPER)
        kw.setdefault('font_size', sp(14))
        super().__init__(text=text, **kw)
        self.bind(state=self._on_state)
        self._on_state()

    def _on_state(self, *a):
        self.background_color = C_TBTN_DOWN if self.state == 'down' else C_BTN


class KivyScheduler:
    """GoModel の自動保存を、Kivy の Clock で少し待ってから行うためのもの。"""
    def after(self, ms, fn):
        return Clock.schedule_once(lambda dt: fn(), ms / 1000.0)

    def after_cancel(self, ev):
        if ev is not None:
            ev.cancel()


# ---------------------------------------------------------------------------
# 碁盤
# ---------------------------------------------------------------------------
class BoardView(Widget):
    def __init__(self, app, **kw):
        super().__init__(**kw)
        self.app = app
        self._geo = None
        self._tex = {}
        self._ev = None
        self.bind(pos=self.request, size=self.request)

    def request(self, *a):
        if self._ev is None:
            self._ev = Clock.schedule_once(self._do, 0)

    def _do(self, dt):
        self._ev = None
        self.redraw()

    # --- 文字 ---
    def _texture(self, text, size, bold=True):
        key = (text, int(size), bold)
        t = self._tex.get(key)
        if t is None:
            lab = CoreLabel(text=text, font_size=int(size), font_name=FONT_NAME, bold=bold)
            lab.refresh()
            t = lab.texture
            if len(self._tex) > 400:
                self._tex.clear()
            self._tex[key] = t
        return t

    def _text(self, text, cx, cy, size, rgba, shadow=None, bold=True):
        t = self._texture(text, size, bold)
        w, h = t.size
        if shadow:
            Color(*shadow)
            Rectangle(texture=t, pos=(cx - w / 2 + 1, cy - h / 2 - 1), size=(w, h))
        Color(*rgba)
        Rectangle(texture=t, pos=(cx - w / 2, cy - h / 2), size=(w, h))

    # --- 座標 ---
    def _x(self, c):
        x0, y0, s, cell, margin = self._geo
        return x0 + margin + c * cell

    def _y(self, r):
        x0, y0, s, cell, margin = self._geo
        return y0 + s - margin - r * cell

    def _stone(self, x, y, color, rad, alpha=1.0):
        fill = hexc(core.COLOR_STONE_B if color == BLACK else core.COLOR_STONE_W)
        out = hexc('#000000' if color == BLACK else '#8f8672')
        if alpha >= 1.0:
            Color(*out)
            Ellipse(pos=(x - rad, y - rad), size=(2 * rad, 2 * rad))
            Color(*fill)
            Ellipse(pos=(x - rad + 1, y - rad + 1), size=(2 * rad - 2, 2 * rad - 2))
        else:       # 薄い石。下の碁盤の線が透けて見える
            Color(fill[0], fill[1], fill[2], alpha)
            Ellipse(pos=(x - rad, y - rad), size=(2 * rad, 2 * rad))
            Color(out[0], out[1], out[2], alpha)
            Line(circle=(x, y, rad), width=1)

    # --- 描画 ---
    def redraw(self):
        m = self.app.model
        self.canvas.clear()
        if m is None or not m.positions or self.width < 10 or self.height < 10:
            return
        n = core.N
        s = min(self.width, self.height)
        x0 = self.x + (self.width - s) / 2
        y0 = self.y + (self.height - s) / 2
        cell = s / (n - 1 + 1.7)
        margin = cell * 0.85
        self._geo = (x0, y0, s, cell, margin)
        rad = cell * 0.44
        cur = m.positions[m.current_id]
        view = m.views[-1]
        with self.canvas:
            Color(*C_WOOD)
            Rectangle(pos=(x0, y0), size=(s, s))
            # 罫線
            Color(*C_INK)
            for i in range(n):
                Line(points=[self._x(0), self._y(i), self._x(n - 1), self._y(i)], width=1)
                Line(points=[self._x(i), self._y(0), self._x(i), self._y(n - 1)], width=1)
            for r, c in core.hoshi_points(n):
                hr = max(2.0, cell * 0.06)
                Ellipse(pos=(self._x(c) - hr, self._y(r) - hr), size=(2 * hr, 2 * hr))
            # 座標
            fs = max(9, cell * 0.28)
            for c in range(n):
                self._text(core.COLS[c], self._x(c), y0 + s - margin * 0.78, fs, C_INK, bold=False)
            for r in range(n):
                self._text(str(n - r), x0 + margin * 0.78, self._y(r), fs, C_INK, bold=False)
            # 石
            dboard = m._displayed_board()
            for r in range(n):
                for c in range(n):
                    v = dboard[core.idx(r, c)]
                    if v != EMPTY:
                        self._stone(self._x(c), self._y(r), v, rad)
            last = m._last_move_point()
            if last is not None:
                Color(*C_SHU)
                Line(circle=(self._x(last[1]), self._y(last[0]), cell * 0.14), width=1.6)
            if m.score_mode:
                self._score_overlay(m, cell)
            elif self.app.show_previews:
                self._previews(m, cur, rad, cell, view)

    def _score_overlay(self, m, cell):
        """計地モード: 空点の地を小さな四角で、死に石を赤い×で示す。"""
        sc = m._score
        if not sc:
            return
        n, view = core.N, m.views[-1]
        board = m.positions[m.current_id].board
        half, d = cell * 0.17, cell * 0.26
        for s, col in sc['owner'].items():
            if board[s] != EMPTY:
                continue
            r, c = divmod(core.PERM[view][s], n)
            x, y = self._x(c), self._y(r)
            Color(*hexc('#8f8672' if col == WHITE else '#000000'))
            Rectangle(pos=(x - half - 1, y - half - 1), size=(2 * half + 2, 2 * half + 2))
            Color(*hexc(core.COLOR_STONE_B if col == BLACK else core.COLOR_STONE_W))
            Rectangle(pos=(x - half, y - half), size=(2 * half, 2 * half))
        Color(*C_SHU)
        for s in m._dead:
            r, c = divmod(core.PERM[view][s], n)
            x, y = self._x(c), self._y(r)
            Line(points=[x - d, y - d, x + d, y + d], width=2)
            Line(points=[x - d, y + d, x + d, y - d], width=2)

    def _previews(self, m, cur, rad, cell, view):
        """記録済みの次の一手を薄い石で示し、石の上に目数差（と終局数）を出す。"""
        n = core.N
        real = [mv for mv in cur.moves
                if mv['kind'] != 'pass' and not (mv['kind'] == 'edit' and mv['color'] == EMPTY)]
        if not real:
            return
        memo = {}
        group = core.automorphisms(cur.board, cur.ko)
        size = max(12, cell * 0.30)
        sub = max(9, size * 0.75)
        line_h = size * 1.35
        shadow = hexc(core.COLOR_TEXT_SHADOW)
        for mv in real:
            s_rep = core.idx(mv['r'], mv['c'])
            points = sorted({core.PERM[view][core.PERM[g][s_rep]] for g in group})
            value = core.position_value(m.positions, mv['to'], memo)
            text = core.format_value(value, cur.to_move)
            fg = hexc(core.value_color(value, cur.to_move))
            n_res = core.count_results(m.positions, mv['to'])
            for p in points:
                r, c = divmod(p, n)
                x, y = self._x(c), self._y(r)
                self._stone(x, y, mv['color'], rad, alpha=0.35)
                ty = y + line_h * 0.4 if n_res else y
                self._text(text, x, ty, size, fg, shadow)
                if n_res:
                    self._text(str(n_res), x, y - line_h * 0.55, sub, fg, shadow)

    # --- タッチ ---
    def on_touch_down(self, touch):
        if self.collide_point(*touch.pos):
            touch.grab(self)
            touch.ud['start'] = touch.pos
            return True
        return False

    def on_touch_up(self, touch):
        if touch.grab_current is self:
            touch.ungrab(self)
            sx, sy = touch.ud.get('start', touch.pos)
            if (touch.x - sx) ** 2 + (touch.y - sy) ** 2 < dp(24) ** 2:     # なぞっただけなら着手しない
                self.tap(touch.x, touch.y)
            return True
        return False

    def tap(self, x, y):
        m = self.app.model
        if m is None or self._geo is None:
            return
        x0, y0, s, cell, margin = self._geo
        n = core.N
        c = round((x - x0 - margin) / cell)
        r = round((y0 + s - margin - y) / cell)
        if not (0 <= r < n and 0 <= c < n):
            return
        if abs(x - self._x(c)) > cell * 0.55 or abs(y - self._y(r)) > cell * 0.55:
            return
        if m.score_mode:
            m.toggle_dead_at(r, c)
        else:
            m.play_at(r, c)


# ---------------------------------------------------------------------------
# 画面全体（縦: 碁盤の下にボタン / 横: 碁盤の右にボタン）
# ---------------------------------------------------------------------------
class RootLayout(FloatLayout):
    def __init__(self, app, **kw):
        super().__init__(**kw)
        self.app = app
        self.insets = (0, 0, 0, 0)       # 左・上・右・下（px）。システムバーに隠れない範囲に収めるための余白
        self.board = BoardView(app, size_hint=(None, None))
        self.panel = BoxLayout(orientation='vertical', size_hint=(None, None),
                               padding=dp(6), spacing=dp(4))
        with self.panel.canvas.before:
            Color(*C_PANEL)
            self._panel_bg = Rectangle()
        self.panel.bind(pos=self._bg, size=self._bg)
        self.add_widget(self.board)
        self.add_widget(self.panel)
        self._build_panel()
        self.bind(size=lambda *a: self.relayout())

    def _bg(self, *a):
        self._panel_bg.pos, self._panel_bg.size = self.panel.pos, self.panel.size

    def _build_panel(self):
        app, p = self.app, self.panel
        status = BoxLayout(orientation='horizontal', size_hint_y=None, height=dp(34))
        self.lbl_turn = Label(text='', font_size=sp(18), bold=True, color=C_PAPER,
                              size_hint_x=None, width=dp(70))
        self.lbl_move = Label(text='', font_size=sp(14), color=C_GRAY, halign='left')
        self.lbl_move.bind(size=lambda w, s: setattr(w, 'text_size', s))
        self.lbl_aga = Label(text='', font_size=sp(13), color=C_PAPER, halign='right')
        self.lbl_aga.bind(size=lambda w, s: setattr(w, 'text_size', s))
        for w in (self.lbl_turn, self.lbl_move, self.lbl_aga):
            status.add_widget(w)
        p.add_widget(status)

        self.lbl_score = Label(text='', font_size=sp(13), color=C_PAPER, halign='left',
                               size_hint_y=None, height=0)
        self.lbl_score.bind(width=lambda w, v: setattr(w, 'text_size', (v, None)))
        p.add_widget(self.lbl_score)

        self.main_row = BoxLayout(orientation='horizontal', spacing=dp(4), size_hint_y=1.3)
        for text, fn in (('＜ 戻る', lambda: app.model.step_back()),
                         ('進む ＞', lambda: app.model.step_forward()),
                         ('メニュー', app.open_menu)):
            b = Btn(text, font_size=sp(17), bold=True)
            b.bind(on_release=lambda inst, fn=fn: fn())
            self.main_row.add_widget(b)
        p.add_widget(self.main_row)

        self.grid = GridLayout(cols=3, spacing=dp(4), size_hint_y=3)
        self.btn_score = None
        self.btn_prev = None
        items = [
            ('パス', lambda: app.model.do_pass()),
            ('開始局面へ', lambda: app.model.go_to_start()),
            ('この手を削除', lambda: app.model.delete_current_node()),
            ('ランダム1手', lambda: app.model.random_moves(1)),
            ('ランダム10手', lambda: app.model.random_moves(10)),
            ('終局最少1手', lambda: app.model.least_results_moves(1)),
            ('地を数える', lambda: app.model.toggle_score_mode()),
            ('終局記録', app.on_result),
            ('死石を自動判定', lambda: app.model.auto_dead()),
            ('記録を隠す', app.toggle_previews),
        ]
        for text, fn in items:
            b = Btn(text, font_size=sp(14))
            b.bind(on_release=lambda inst, fn=fn: fn())
            if text == '地を数える':
                self.btn_score = b
            elif text == '記録を隠す':
                self.btn_prev = b
            self.grid.add_widget(b)
        p.add_widget(self.grid)

    def relayout(self):
        il, it, ir, ib = self.insets
        x0, y0 = il, ib
        w, h = self.width - il - ir, self.height - it - ib
        if w < 10 or h < 10:
            return
        land = w > h * 1.1
        if land:
            panel_w = min(max(w - h, dp(300)), dp(440))
            self.panel.size = (panel_w, h)
            self.panel.pos = (x0 + w - panel_w, y0)
            self.board.size = (w - panel_w, h)
            self.board.pos = (x0, y0)
            self.grid.cols = 2
            self.grid.size_hint_y = 5            # 10個 ÷ 2列 = 5段
        else:
            board_h = min(w, h - dp(350))
            self.board.size = (w, board_h)
            self.board.pos = (x0, y0 + h - board_h)
            self.panel.size = (w, h - board_h)
            self.panel.pos = (x0, y0)
            self.grid.cols = 3
            self.grid.size_hint_y = 4            # 10個 ÷ 3列 = 4段
        self.board.request()

    def refresh(self):
        m = self.app.model
        if m is None:
            return
        turn, mv, aga = m.status()
        self.lbl_turn.text, self.lbl_move.text, self.lbl_aga.text = turn, mv, aga
        self.lbl_score.text = m.score_text
        self.lbl_score.height = dp(54) if m.score_text else 0
        if self.btn_score is not None:
            self.btn_score.text = '計地を終える' if m.score_mode else '地を数える'
        if self.btn_prev is not None:
            self.btn_prev.text = '記録を隠す' if self.app.show_previews else '記録を表示'
        self.board.request()


# ---------------------------------------------------------------------------
# 部品: 確認・通知・メッセージ
# ---------------------------------------------------------------------------
def modal(app, size_hint=(0.92, None), height=None, auto_dismiss=True):
    v = ModalView(size_hint=size_hint, auto_dismiss=auto_dismiss,
                  background='', background_color=(0, 0, 0, 0.6))
    if height is not None:
        v.size_hint_y = None
        v.height = height
    v.bind(on_dismiss=lambda *a: app._modal_closed(v))
    app._modal_opened(v)
    return v


def framed(content_widget):
    """パネル色の背景つきの枠。"""
    box = BoxLayout(orientation='vertical', padding=dp(12), spacing=dp(8))
    with box.canvas.before:
        Color(*C_PANEL)
        bg = Rectangle()
    box.bind(pos=lambda w, v: setattr(bg, 'pos', v), size=lambda w, v: setattr(bg, 'size', v))
    box.add_widget(content_widget)
    return box


def wrapped_label(text, **kw):
    kw.setdefault('color', C_PAPER)
    kw.setdefault('font_size', sp(14))
    lab = Label(text=text, size_hint_y=None, halign='left', valign='top', **kw)
    lab.bind(width=lambda w, v: setattr(w, 'text_size', (v, None)))
    lab.bind(texture_size=lambda w, v: setattr(w, 'height', v[1] + dp(6)))
    return lab


def make_input(text='', **kw):
    kw.setdefault('multiline', False)
    kw.setdefault('size_hint_y', None)
    kw.setdefault('height', dp(44))
    kw.setdefault('font_size', sp(15))
    ti = TextInput(text=text, background_color=C_BTN, foreground_color=C_PAPER,
                   cursor_color=C_PAPER, hint_text_color=C_GRAY, padding=(dp(8), dp(10)), **kw)
    return ti


def section_title(text):
    lab = Label(text=text, size_hint_y=None, height=dp(30), color=C_GRAY, font_size=sp(13),
                halign='left', valign='bottom')
    lab.bind(size=lambda w, s: setattr(w, 'text_size', s))
    return lab


def hrow(*widgets, height=dp(48), spacing=dp(6)):
    row = BoxLayout(orientation='horizontal', size_hint_y=None, height=height, spacing=spacing)
    for w in widgets:
        row.add_widget(w)
    return row


# ---------------------------------------------------------------------------
# 終局の記録ダイアログ
# ---------------------------------------------------------------------------
class ResultDialog:
    def __init__(self, app, existing=None):
        self.app = app
        ex = existing or {}
        self.method = ex.get('method', 'score')
        w0 = ex.get('winner', 'B')
        self.winner = w0 if w0 in ('B', 'W', 'draw') else 'B'
        self.black_text = ex.get('black_score', '')
        self.white_text = ex.get('white_score', '')
        if 'komi' in ex:
            self.komi_text = ex['komi']
        elif ex.get('black_score') or ex.get('white_score'):
            self.komi_text = '0'
        else:
            self.komi_text = core._fmt_margin(core.DEFAULT_KOMI)
        self.note_text = ex.get('note', '')

        self.view = modal(app, size_hint=(0.94, None), height=dp(510))
        root = BoxLayout(orientation='vertical', spacing=dp(8))
        root.add_widget(Label(text='終局の記録', size_hint_y=None, height=dp(30), bold=True,
                              color=C_PAPER, font_size=sp(17)))
        mrow = BoxLayout(orientation='horizontal', size_hint_y=None, height=dp(44), spacing=dp(4))
        for label, val in (('目数', 'score'), ('中押し', 'resign'), ('時間切れ', 'time'), ('その他', 'other')):
            b = TBtn(label, group='method', state='down' if val == self.method else 'normal',
                     allow_no_selection=False)
            b.bind(on_release=lambda inst, val=val: self._set_method(val))
            mrow.add_widget(b)
        root.add_widget(mrow)
        self.var_area = BoxLayout(orientation='vertical', spacing=dp(6), size_hint_y=None, height=dp(270))
        root.add_widget(self.var_area)
        self.note = make_input(self.note_text, hint_text='備考（任意）')
        root.add_widget(self.note)
        root.add_widget(hrow(Btn('記録する', on_release=lambda *a: self._ok()),
                             Btn('キャンセル', on_release=lambda *a: self.view.dismiss())))
        self.view.add_widget(framed(root))
        self._rebuild()

    def open(self):
        self.view.open()

    def _set_method(self, val):
        self._grab_inputs()
        self.method = val
        self._rebuild()

    def _grab_inputs(self):
        if self.method == 'score' and hasattr(self, 'ti_black'):
            self.black_text, self.white_text = self.ti_black.text, self.ti_white.text
            self.komi_text = self.ti_komi.text

    def _rebuild(self):
        a = self.var_area
        a.clear_widgets()
        if self.method == 'score':
            self.ti_black = make_input(self.black_text, hint_text='黒の目数', input_filter='float')
            self.ti_white = make_input(self.white_text, hint_text='白の目数', input_filter='float')
            self.ti_komi = make_input(self.komi_text, hint_text='コミ（白に加算）', input_filter='float')
            self.preview = wrapped_label('', color=C_SHU, bold=True)
            for lab, ti in (('黒の目数', self.ti_black), ('白の目数', self.ti_white), ('コミ（白に加算）', self.ti_komi)):
                a.add_widget(hrow(Label(text=lab, color=C_PAPER, size_hint_x=0.45, font_size=sp(14)), ti,
                                  height=dp(44)))
                ti.bind(text=lambda *x: self._update_preview())
            a.add_widget(wrapped_label('黒・白は盤上の目数を入力。コミは別欄で、0 ならコミなし、'
                                       'マイナスなら黒に加算します。', color=C_GRAY, font_size=sp(11)))
            a.add_widget(self.preview)
            self._update_preview()
        else:
            row = BoxLayout(orientation='horizontal', size_hint_y=None, height=dp(44), spacing=dp(4))
            for label, val in (('黒の勝ち', 'B'), ('白の勝ち', 'W'), ('持碁', 'draw')):
                b = TBtn(label, group='winner', state='down' if val == self.winner else 'normal',
                         allow_no_selection=False)
                b.bind(on_release=lambda inst, val=val: setattr(self, 'winner', val))
                row.add_widget(b)
            a.add_widget(Label(text='勝者', size_hint_y=None, height=dp(30), color=C_PAPER))
            a.add_widget(row)

    def _compute(self):
        try:
            bf = float(self.ti_black.text.strip())
            wf = float(self.ti_white.text.strip())
            k = self.ti_komi.text.strip()
            komi = float(k) if k else 0.0
        except ValueError:
            return None
        diff = bf - (wf + komi)
        return bf, wf, komi, diff, ('B' if diff > 0 else ('W' if diff < 0 else 'draw'))

    def _update_preview(self):
        c = self._compute()
        if c is None:
            self.preview.text = ''
            return
        bf, wf, komi, diff, winner = c
        detail = f'（白 {core._fmt_margin(wf)}＋コミ {core._fmt_margin(komi)} ＝ {core._fmt_margin(wf + komi)}）'
        if winner == 'draw':
            self.preview.text = '→ 持碁（引き分け）' + detail
        else:
            self.preview.text = f"→ {'黒' if winner == 'B' else '白'} {core._fmt_margin(abs(diff))}目勝ち" + detail

    def _ok(self):
        note = self.note.text.strip()
        if self.method == 'score':
            c = self._compute()
            if c is None:
                self.app.toast('黒・白の目数とコミを数値で入力してください（例: 41 / 37.5 / コミ 6.5）')
                return
            bf, wf, komi, _d, _w = c
            result = core.make_score_result(bf, wf, komi, note)
        else:
            result = {'winner': self.winner, 'method': self.method, 'margin': '', 'note': note}
        self.view.dismiss()
        self.app.model.set_result(result)


# ---------------------------------------------------------------------------
# アプリ本体
# ---------------------------------------------------------------------------
class GoApp(App):
    title = '変化図記録'
    model = None
    show_previews = True       # 記録済みの次の一手（薄い石と数字）を盤に出すか

    def build(self):
        core.set_data_dir(self.user_data_dir)
        if platform not in ('android', 'ios'):
            Window.size = (430, 900)       # パソコンで試すとき
        prefs = self._load_prefs()
        apply_theme(prefs.get('theme', 'dark'))
        Window.clearcolor = C_BG
        Window.softinput_mode = 'below_target'
        self._modals = []
        self._toast_widget = None
        self.menu_view = None
        self.root_w = RootLayout(self)
        Window.bind(on_keyboard=self._on_keyboard)
        self.show_previews = bool(prefs.get('show_previews', True))
        saved = prefs.get('size')
        if isinstance(saved, int) and core.MIN_SIZE <= saved <= core.MAX_SIZE:
            self.switch_size(saved)
        else:
            self.switch_size(9)
            Clock.schedule_once(lambda dt: self.choose_size(first=True), 0.2)
        return self.root_w

    def on_start(self):
        self._follow_system_rotation()
        self._setup_system_bars()

    def _follow_system_rotation(self):
        """Android: 本体の「画面の自動回転」の設定に従う（オフなら回転しない、オンなら端末の向きに合わせる）。"""
        if platform != 'android':
            return
        try:
            from android.runnable import run_on_ui_thread
            from jnius import autoclass
            activity = autoclass('org.kivy.android.PythonActivity').mActivity

            @run_on_ui_thread
            def set_orientation():
                try:
                    activity.setRequestedOrientation(-1)    # SCREEN_ORIENTATION_UNSPECIFIED（システムの設定に従う）
                except Exception:
                    activity.setRequestedOrientation(2)     # SCREEN_ORIENTATION_USER
            set_orientation()
        except Exception as e:                              # 設定できなくてもアプリは続行する
            print('rotation setup failed:', e)

    def _setup_system_bars(self):
        """Android 15 以降（API 35+ を対象にしたアプリ）は、画面の端まで描く表示が必須になる。
        Android のバージョンによらず同じ表示にそろえ、ステータスバー・ナビゲーションバーの分は自分で空ける。"""
        if platform != 'android':
            return
        try:
            from android.runnable import run_on_ui_thread
            from jnius import autoclass
            activity = autoclass('org.kivy.android.PythonActivity').mActivity
            sdk = autoclass('android.os.Build$VERSION').SDK_INT

            @run_on_ui_thread
            def apply():
                try:
                    window = activity.getWindow()
                    if sdk >= 30:
                        window.setDecorFitsSystemWindows(False)
                    else:           # LAYOUT_STABLE | LAYOUT_HIDE_NAVIGATION | LAYOUT_FULLSCREEN
                        window.getDecorView().setSystemUiVisibility(0x100 | 0x200 | 0x400)
                except Exception as e:
                    print('edge-to-edge setup failed:', e)
            apply()
        except Exception as e:
            print('system bars setup failed:', e)
        for delay in (0.4, 1.2, 2.5):           # 起動直後は値が取れないことがあるので、少し待って何度か読む
            Clock.schedule_once(self._apply_insets, delay)
        Window.bind(size=lambda *a: Clock.schedule_once(self._apply_insets, 0.25))

    def _read_insets(self):
        """(左, 上, 右, 下) のシステムバーの大きさ(px)。読めなければ None。"""
        if platform != 'android':
            return (0, 0, 0, 0)
        try:
            from jnius import autoclass
            activity = autoclass('org.kivy.android.PythonActivity').mActivity
            wi = activity.getWindow().getDecorView().getRootWindowInsets()
            if wi is None:
                return None
            if autoclass('android.os.Build$VERSION').SDK_INT >= 30:
                t = autoclass('android.view.WindowInsets$Type')
                ins = wi.getInsets(t.systemBars() | t.displayCutout())
                return (ins.left, ins.top, ins.right, ins.bottom)
            return (wi.getSystemWindowInsetLeft(), wi.getSystemWindowInsetTop(),
                    wi.getSystemWindowInsetRight(), wi.getSystemWindowInsetBottom())
        except Exception as e:
            print('read insets failed:', e)
            return None

    def _apply_insets(self, *a):
        ins = self._read_insets()
        if ins is not None and tuple(ins) != tuple(self.root_w.insets):
            self.root_w.insets = tuple(ins)
            self.root_w.relayout()

    # ---- 設定 ----
    def _prefs_path(self):
        return os.path.join(self.user_data_dir, 'prefs.json')

    def _load_prefs(self):
        try:
            with open(self._prefs_path(), 'r', encoding='utf-8') as f:
                return json.load(f)
        except (OSError, ValueError):
            return {}

    def _save_prefs(self, **kw):
        prefs = self._load_prefs()
        prefs.update(kw)
        try:
            with open(self._prefs_path(), 'w', encoding='utf-8') as f:
                json.dump(prefs, f)
        except OSError:
            pass

    def set_theme(self, name):
        """背景（配色）を切り替える。画面を作り直して、すぐ反映する。"""
        if name == theme_name or name not in THEMES:
            return
        apply_theme(name)
        self._save_prefs(theme=name)
        Window.clearcolor = C_BG
        old = self.root_w
        new = RootLayout(self)
        new.insets = old.insets
        Window.remove_widget(old)
        Window.add_widget(new)
        self.root_w = new
        self.root = new
        self._toast_widget = None
        self.model.on_render = new.refresh
        new.relayout()
        new.refresh()

    def toggle_previews(self):
        self.show_previews = not self.show_previews
        self._save_prefs(show_previews=self.show_previews)
        self.root_w.refresh()

    # ---- 路数の切り替え ----
    def switch_size(self, n):
        if self.model is not None:
            self.model.flush()
        core.set_board_size(n)
        m = core.GoModel(scheduler=KivyScheduler())
        m.on_render = self.root_w.refresh
        m.on_toast = self.toast
        m.confirm = self.confirm
        self.model = m
        restored = m.start()
        self._save_prefs(size=n)
        self.root_w.relayout()
        self.root_w.refresh()
        if restored and len(m.positions) > 1:
            Clock.schedule_once(lambda dt: self.toast('前回の棋譜を自動で読み込みました'), 0.3)

    def choose_size(self, first=False):
        v = modal(self, size_hint=(0.9, None), height=dp(280), auto_dismiss=not first)
        box = BoxLayout(orientation='vertical', spacing=dp(10))
        box.add_widget(Label(text='路数を選んでください', size_hint_y=None, height=dp(34),
                             bold=True, color=C_PAPER, font_size=sp(17)))
        row = BoxLayout(orientation='horizontal', spacing=dp(6), size_hint_y=None, height=dp(56))
        for n in (9, 13, 19):
            b = Btn(f'{n}路盤', font_size=sp(16))
            b.bind(on_release=lambda inst, n=n: (v.dismiss(), self.switch_size(n)))
            row.add_widget(b)
        box.add_widget(row)
        box.add_widget(section_title(f'その他（{core.MIN_SIZE}〜{core.MAX_SIZE}）'))
        ti = make_input('11', input_filter='int')

        def other(*a):
            try:
                n = int(ti.text)
            except ValueError:
                return
            if core.MIN_SIZE <= n <= core.MAX_SIZE:
                v.dismiss()
                self.switch_size(n)
        box.add_widget(hrow(ti, Btn('決定', on_release=other, size_hint_x=0.4)))
        if not first:
            box.add_widget(Btn('キャンセル', on_release=lambda *a: v.dismiss(), size_hint_y=None, height=dp(44)))
        v.add_widget(framed(box))
        v.open()

    # ---- 通知・確認 ----
    def toast(self, message):
        root = self.root_w
        if self._toast_widget is not None:
            root.remove_widget(self._toast_widget)
        lab = Label(text=message, size_hint=(None, None), color=(1, 1, 1, 1), font_size=sp(14),
                    halign='center', valign='middle', padding=(dp(14), dp(10)))
        maxw = max(dp(240), root.width - dp(40))
        lab.text_size = (maxw, None)
        lab.texture_update()
        lab.size = (min(lab.texture_size[0], maxw) + dp(28), lab.texture_size[1] + dp(20))
        lab.text_size = (lab.width - dp(28), None)
        with lab.canvas.before:
            Color(*C_SHU)
            bg = Rectangle(pos=lab.pos, size=lab.size)
        lab.bind(pos=lambda w, v: setattr(bg, 'pos', v), size=lambda w, v: setattr(bg, 'size', v))
        lab.pos = ((root.width - lab.width) / 2, root.height * 0.2)
        root.add_widget(lab)
        self._toast_widget = lab

        def remove(dt, lab=lab):
            if lab.parent is not None:
                root.remove_widget(lab)
            if self._toast_widget is lab:
                self._toast_widget = None
        Clock.schedule_once(remove, 2.2)

    def confirm(self, title, message, on_yes):
        v = modal(self, size_hint=(0.9, None), height=dp(220))
        box = BoxLayout(orientation='vertical', spacing=dp(10))
        box.add_widget(Label(text=title, size_hint_y=None, height=dp(28), bold=True, color=C_PAPER))
        lab = Label(text=message, color=C_PAPER, font_size=sp(14), halign='left', valign='middle')
        lab.bind(size=lambda w, s: setattr(w, 'text_size', s))
        box.add_widget(lab)

        def yes(*a):
            v.dismiss()
            on_yes()
        box.add_widget(hrow(Btn('はい', on_release=yes), Btn('いいえ', on_release=lambda *a: v.dismiss())))
        v.add_widget(framed(box))
        v.open()

    # ---- ダイアログの管理（戻るボタンで閉じる） ----
    def _modal_opened(self, v):
        self._modals.append(v)

    def _modal_closed(self, v):
        if v in self._modals:
            self._modals.remove(v)

    def _on_keyboard(self, window, key, *args):
        if key == 27 and self._modals:       # Android の戻るボタン: 開いている画面を閉じる
            self._modals[-1].dismiss()
            return True
        return False

    def _clear_alive(self):
        # main.py の「異常終了の印」を消す（ここまで来れば、画面は作れて動いていた）
        try:
            os.remove(os.path.join(os.environ.get('ANDROID_PRIVATE') or os.path.dirname(os.path.abspath(__file__)), 'alive.flag'))
        except OSError:
            pass

    def on_pause(self):
        if self.model:
            self.model.flush()
        self._clear_alive()
        return True

    def on_stop(self):
        if self.model:
            self.model.flush()
        self._clear_alive()

    # ---- 終局記録 ----
    def on_result(self):
        m = self.model
        cur = m.positions[m.current_id]
        if m.score_mode and m._score:        # 計地中は、押すだけで登録まで行う
            m._register_score_result(cur)
            return
        ResultDialog(self, cur.result).open()

    # ---- メニュー ----
    def open_menu(self):
        m = self.model
        v = modal(self, size_hint=(0.96, 0.94))
        self.menu_view = v
        sv = ScrollView(do_scroll_x=False, bar_width=dp(4))
        col = BoxLayout(orientation='vertical', size_hint_y=None, spacing=dp(6), padding=(0, 0, dp(6), 0))
        col.bind(minimum_height=col.setter('height'))
        sv.add_widget(col)

        def close_then(fn):
            def run(*a):
                v.dismiss()
                fn()
            return run

        head = hrow(Label(text=f'メニュー　v{app_version()}', bold=True, color=C_PAPER, font_size=sp(18)),
                    Btn('閉じる', on_release=lambda *a: v.dismiss(), size_hint_x=0.4))
        col.add_widget(head)

        # 着手モード
        col.add_widget(section_title('着手モード'))
        mrow = BoxLayout(orientation='horizontal', size_hint_y=None, height=dp(44), spacing=dp(4))
        for label, val in (('通常', 'normal'), ('黒を置く', 'black'), ('白を置く', 'white'), ('消去', 'empty')):
            b = TBtn(label, group='editmode', state='down' if m.edit_mode.get() == val else 'normal',
                     allow_no_selection=False)
            b.bind(on_release=lambda inst, val=val: m.edit_mode.set(val))
            mrow.add_widget(b)
        col.add_widget(mrow)

        # コメント
        col.add_widget(section_title('この局面のコメント'))
        ti = make_input(m.comment(), multiline=True, height=dp(90), hint_text='コメント')
        ti.bind(text=lambda inst, val: m.set_comment(val))
        col.add_widget(ti)

        # ランダム
        col.add_widget(section_title('ランダム着手・終局最少の点への着手（手数を入力）'))
        cnt = make_input('10', input_filter='int', size_hint_x=0.3)

        def count():
            try:
                n = int(cnt.text)
            except ValueError:
                n = 0
            if n < 1:
                self.toast('1以上の手数を入力してください')
                return None
            return min(n, m.MAX_RANDOM_MOVES)
        col.add_widget(hrow(
            cnt,
            Btn('ランダム', on_release=close_then(lambda: (lambda n: n and m.random_moves(n))(count()))),
            Btn('終局最少', on_release=close_then(lambda: (lambda n: n and m.least_results_moves(n))(count())))))

        # 計地
        col.add_widget(section_title('計地（地を数える）'))
        col.add_widget(hrow(
            Btn('計地を終える' if m.score_mode else '地を数える',
                on_release=close_then(m.toggle_score_mode)),
            Btn('死石を自動判定', on_release=close_then(m.auto_dead)),
            Btn('指定を外す', on_release=close_then(m.clear_dead))))
        col.add_widget(wrapped_label('計地中は、盤上の石をタップすると死石の指定を切り替えます。',
                                     color=C_GRAY, font_size=sp(12)))

        # 終局記録
        col.add_widget(section_title('終局の記録'))
        rt = m.result_text()
        col.add_widget(wrapped_label('🏁 ' + rt if rt else '（この局面はまだ終局として記録されていません）',
                                     color=C_SHU if rt else C_GRAY))
        col.add_widget(hrow(Btn('終局を記録', on_release=close_then(self.on_result)),
                            Btn('記録を削除', on_release=close_then(m.clear_result))))

        # 保存
        col.add_widget(section_title(f'棋譜の保存（{core.N}路盤）'))
        name = make_input('', hint_text='棋譜の名前')

        def save(*a):
            if m.save_record(name.text):
                name.text = ''
                fill_saved()
        col.add_widget(hrow(name, Btn('保存', on_release=save, size_hint_x=0.3)))
        saved_box = BoxLayout(orientation='vertical', size_hint_y=None, spacing=dp(4))
        saved_box.bind(minimum_height=saved_box.setter('height'))
        col.add_widget(saved_box)

        def fill_saved():
            saved_box.clear_widgets()
            recs = m.saved_records()
            if not recs:
                saved_box.add_widget(wrapped_label(f'（{core.N}路盤の保存された棋譜はありません）',
                                                   color=C_GRAY, font_size=sp(12)))
                return
            for rec in recs:
                ts = time.strftime('%m/%d %H:%M', time.localtime(rec['updated']))
                lab = Label(text=f"{rec['name']}   [{ts}]", color=C_PAPER, halign='left',
                            valign='middle', font_size=sp(13))
                lab.bind(size=lambda w, s: setattr(w, 'text_size', s))
                saved_box.add_widget(hrow(
                    lab,
                    Btn('読込', on_release=close_then(lambda rec=rec: m.load_record(rec)),
                        size_hint_x=0.22, font_size=sp(13)),
                    Btn('削除', on_release=lambda *a, rec=rec: m.delete_record(rec, after=fill_saved),
                        size_hint_x=0.22, font_size=sp(13)),
                    height=dp(44)))
        fill_saved()

        # 書き出し
        col.add_widget(section_title('書き出し'))
        col.add_widget(hrow(
            Btn('手順テキスト', on_release=lambda *a: self.show_export('手順テキスト', m.export_text())),
            Btn('SGF', on_release=lambda *a: self.show_export('SGF', m.export_sgf()))))

        # 背景色
        col.add_widget(section_title('背景色'))
        trow = BoxLayout(orientation='horizontal', size_hint_y=None, height=dp(44), spacing=dp(4))
        for key, label in THEME_NAMES:
            b = TBtn(label, group='theme', state='down' if theme_name == key else 'normal',
                     allow_no_selection=False)
            b.bind(on_release=lambda inst, key=key: (v.dismiss(), self.set_theme(key)) if key != theme_name else None)
            trow.add_widget(b)
        col.add_widget(trow)

        # そのほか
        col.add_widget(section_title('そのほか'))
        col.add_widget(hrow(
            Btn('路数を変える', on_release=close_then(self.choose_size)),
            Btn('説明文', on_release=lambda *a: self.show_help())))
        col.add_widget(hrow(
            Btn('新しい棋譜（いまの記録を破棄）',
                on_release=lambda *a: self.confirm(
                    '確認', 'いまの棋譜をすべて消して、新しい棋譜を始めますか？\n（保存した棋譜は消えません）',
                    lambda: (v.dismiss(), m.new_game())))))

        v.add_widget(framed(sv))
        v.open()

    def show_export(self, title, text):
        v = modal(self, size_hint=(0.94, 0.8))
        box = BoxLayout(orientation='vertical', spacing=dp(6))
        box.add_widget(Label(text=title, size_hint_y=None, height=dp(30), bold=True, color=C_PAPER))
        ti = TextInput(text=text, readonly=True, background_color=C_BTN, foreground_color=C_PAPER,
                       font_size=sp(13))
        box.add_widget(ti)

        def copy(*a):
            Clipboard.copy(text)
            self.toast('コピーしました')
        box.add_widget(hrow(Btn('コピー', on_release=copy),
                            Btn('閉じる', on_release=lambda *a: v.dismiss())))
        v.add_widget(framed(box))
        v.open()

    def show_help(self):
        v = modal(self, size_hint=(0.94, 0.85))
        box = BoxLayout(orientation='vertical', spacing=dp(6))
        sv = ScrollView(do_scroll_x=False)
        sv.add_widget(wrapped_label(core.HELP_TEXT, font_size=sp(13)))
        box.add_widget(sv)
        box.add_widget(Btn('閉じる', on_release=lambda *a: v.dismiss(), size_hint_y=None, height=dp(48)))
        v.add_widget(framed(box))
        v.open()


def run():
    GoApp().run()
