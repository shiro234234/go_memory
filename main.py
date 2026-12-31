# -*- coding: utf-8 -*-
"""
起動の入口。アプリ本体は go_app.py です。

エラーで落ちたとき、原因を記録しておいて、画面に出します（スマホだけで原因を読めるようにするため）。
  - Python のエラー        … その場で記録して、すぐ画面に出す（出せなければ次の起動で出す）
  - 強制終了（SIGSEGV など） … faulthandler が記録し、次の起動で画面に出す
記録は、画面の「閉じる」を押すと消えます。次の起動からは通常どおり始まります。
"""

import os
import sys
import time
import traceback


def _private_dir():
    d = os.environ.get('ANDROID_PRIVATE')            # Android: アプリ専用の保存場所
    if d and os.path.isdir(d):
        return d
    try:
        d = os.path.dirname(os.path.abspath(__file__))
    except NameError:
        d = os.getcwd()
    return d if os.access(d, os.W_OK) else os.path.expanduser('~')


_DIR = _private_dir()
PY_LOG = os.path.join(_DIR, 'crash_python.log')
NATIVE_LOG = os.path.join(_DIR, 'crash_native.log')


def _read(path):
    try:
        with open(path, 'r', encoding='utf-8', errors='replace') as f:
            return f.read().strip()
    except OSError:
        return ''


def _write(path, text):
    try:
        with open(path, 'w', encoding='utf-8') as f:
            f.write(text)
    except OSError:
        pass


def _env_info():
    return ('時刻: %s\nPython: %s  platform: %s\nANDROID_PRIVATE: %s\n'
            % (time.strftime('%Y-%m-%d %H:%M:%S'), sys.version.split()[0], sys.platform,
               os.environ.get('ANDROID_PRIVATE')))


FONT_CANDIDATES = [
    os.path.join(os.path.dirname(os.path.abspath(__file__)) if '__file__' in globals() else '.', 'jp.ttf'),
    '/system/fonts/NotoSansCJK-Regular.ttc', '/system/fonts/NotoSerifCJK-Regular.ttc',
    '/system/fonts/NotoSansJP-Regular.otf', '/system/fonts/NotoSansCJKjp-Regular.otf',
    '/system/fonts/SourceHanSansJP-Regular.otf', '/system/fonts/DroidSansFallback.ttf',
]


def _show_report(text):
    """エラーの内容を画面に出す。「コピー」で文面をコピー、「閉じる」で記録を消して終了。"""
    from kivy.app import App
    from kivy.clock import Clock
    from kivy.core.clipboard import Clipboard
    from kivy.core.text import LabelBase
    from kivy.metrics import dp, sp
    from kivy.uix.boxlayout import BoxLayout
    from kivy.uix.button import Button
    from kivy.uix.label import Label
    from kivy.uix.textinput import TextInput

    font = next((p for p in FONT_CANDIDATES if os.path.exists(p)), None)
    kw = {}
    if font:
        LabelBase.register(name='JPERR', fn_regular=font)
        kw['font_name'] = 'JPERR'

    class ReportApp(App):
        title = 'Error report'

        def build(self):
            root = BoxLayout(orientation='vertical', padding=dp(10), spacing=dp(8))
            head = Label(text='前回の起動でエラーが記録されています\n(An error was recorded)',
                         size_hint_y=None, height=dp(64), font_size=sp(16), **kw)
            ti = TextInput(text=text, readonly=True, font_size=sp(12),
                           background_color=(0.12, 0.12, 0.12, 1), foreground_color=(1, 1, 1, 1))
            row = BoxLayout(orientation='horizontal', size_hint_y=None, height=dp(56), spacing=dp(8))
            b1 = Button(text='コピー', font_size=sp(16), **kw)
            b2 = Button(text='閉じる（記録を消す）', font_size=sp(16), **kw)
            b1.bind(on_release=lambda *a: Clipboard.copy(text))
            b2.bind(on_release=lambda *a: self._close())
            row.add_widget(b1)
            row.add_widget(b2)
            for w in (head, ti, row):
                root.add_widget(w)
            return root

        def _close(self):
            _write(PY_LOG, '')
            _write(NATIVE_LOG, '')
            self.stop()

    ReportApp().run()


def _main():
    prev_py = _read(PY_LOG)
    prev_native = _read(NATIVE_LOG)

    if prev_py or prev_native:                        # 前回エラーで落ちていた → まず原因を見せる（記録は「閉じる」で消える）
        text = ''
        if prev_py:
            text += '[Python のエラー]\n' + prev_py + '\n\n'
        if prev_native:
            text += '[強制終了の記録]\n' + prev_native + '\n'
        try:
            _show_report(text)
            return
        except Exception:
            pass                                      # 表示できなければ、そのまま起動を試みる

    _write(PY_LOG, '')
    try:                                              # 強制終了(SIGSEGV など)の記録を、次の起動で読めるようにする
        import faulthandler
        global _fh_file
        _fh_file = open(NATIVE_LOG, 'w')
        faulthandler.enable(file=_fh_file, all_threads=True)
    except Exception:
        pass

    try:
        import go_app
        go_app.run()
    except SystemExit:
        raise
    except BaseException:
        tb = _env_info() + '\n' + traceback.format_exc()
        _write(PY_LOG, tb)                            # 先に記録（次の起動でも読めるように）
        try:
            _show_report(tb)
        except Exception:
            pass


_main()
