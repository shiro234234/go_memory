# -*- coding: utf-8 -*-
"""
起動の入口。アプリ本体は go_app.py です。

落ちた理由を、スマホの画面に出します（パソコンが無くても原因を読めるようにするため）。
  - Python のエラー・Kivy が「画面を作れない」として静かに終了した場合 … その場で記録して画面に出す
  - 強制終了(SIGSEGV など)・記録なしの終了 … 次の起動で、記録と「最後に到達した段階」を画面に出す
  - 表示は、まず Kivy の画面（コピーボタン付き）。画面が作れないときは Android 標準のダイアログ。
記録は表示したあとで消えるので、次の起動からは通常どおり始まります。
"""

import os
import re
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
PY_LOG = os.path.join(_DIR, 'crash_python.log')       # Python のエラー
NATIVE_LOG = os.path.join(_DIR, 'crash_native.log')   # 強制終了（faulthandler）
STAGE_LOG = os.path.join(_DIR, 'crash_stage.log')     # どこまで進んだか
ALIVE = os.path.join(_DIR, 'alive.flag')              # 動作中の印（正常終了で消える。残っていれば異常終了）
_fh_file = None


def _read(path):
    try:
        with open(path, 'r', encoding='utf-8', errors='replace') as f:
            return f.read().strip()
    except OSError:
        return ''


def _write(path, text, mode='w'):
    try:
        with open(path, mode, encoding='utf-8') as f:
            f.write(text)
    except OSError:
        pass


def _remove(path):
    try:
        os.remove(path)
    except OSError:
        pass


def _clear_logs():
    for p in (PY_LOG, NATIVE_LOG, STAGE_LOG):
        _write(p, '')
    _remove(ALIVE)


def _stage(msg):
    _write(STAGE_LOG, '%s %s\n' % (time.strftime('%H:%M:%S'), msg), 'a')


def _env_info():
    return ('時刻: %s\nPython: %s  platform: %s\nANDROID_PRIVATE: %s\n'
            % (time.strftime('%Y-%m-%d %H:%M:%S'), sys.version.split()[0], sys.platform,
               os.environ.get('ANDROID_PRIVATE')))


def _kivy_log_tail(max_chars=6000):
    """Kivy が書いたログ（止まった理由が書いてある）のうち、警告・エラーと主要な行を取り出す。"""
    bases = [os.environ.get('ANDROID_APP_PATH'), _DIR, os.path.expanduser('~')]
    newest = None
    for base in bases:
        if not base:
            continue
        d = os.path.join(base, '.kivy', 'logs')
        try:
            for fn in os.listdir(d):
                p = os.path.join(d, fn)
                t = os.path.getmtime(p)
                if newest is None or t > newest[0]:
                    newest = (t, p)
        except OSError:
            pass
    if newest is None:
        return '[Kivy のログ: 見つかりませんでした]'
    try:
        with open(newest[1], 'r', encoding='utf-8', errors='replace') as f:
            lines = f.read().splitlines()
    except OSError:
        return '[Kivy のログ: 読めませんでした]'
    keep, out = False, []
    for ln in lines:
        m = re.match(r'\[(\w+)\s*\]\s*\[(\w+)', ln)
        if m:
            keep = (m.group(1) in ('WARNING', 'ERROR', 'CRITICAL')
                    or m.group(2) in ('Kivy', 'Python', 'Window', 'GL', 'Base', 'Text', 'Image', 'Audio'))
        if keep:
            out.append(ln)
    text = '\n'.join(out)
    return '[Kivy のログ: %s]\n%s' % (os.path.basename(newest[1]), text[-max_chars:])


FONT_CANDIDATES = [
    os.path.join(_DIR, 'jp.ttf'),
    '/system/fonts/NotoSansCJK-Regular.ttc', '/system/fonts/NotoSerifCJK-Regular.ttc',
    '/system/fonts/NotoSansJP-Regular.otf', '/system/fonts/NotoSansCJKjp-Regular.otf',
    '/system/fonts/SourceHanSansJP-Regular.otf', '/system/fonts/DroidSansFallback.ttf',
]


def _show_report(text):
    """Kivy の画面でエラーの内容を出す。Kivy が画面を作れないときは例外(SystemExit含む)が出る。"""
    from kivy.app import App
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
            head = Label(text='エラーの記録 (Error report)', size_hint_y=None, height=dp(48),
                         font_size=sp(16), **kw)
            ti = TextInput(text=text, readonly=True, font_size=sp(12),
                           background_color=(0.12, 0.12, 0.12, 1), foreground_color=(1, 1, 1, 1))
            row = BoxLayout(orientation='horizontal', size_hint_y=None, height=dp(56), spacing=dp(8))
            b1 = Button(text='コピー', font_size=sp(16), **kw)
            b2 = Button(text='閉じる', font_size=sp(16), **kw)
            b1.bind(on_release=lambda *a: Clipboard.copy(text))
            b2.bind(on_release=lambda *a: self.stop())
            row.add_widget(b1)
            row.add_widget(b2)
            for w in (head, ti, row):
                root.add_widget(w)
            return root

    ReportApp().run()


def _show_native(text):
    """Kivy の画面が作れないとき用。Android 標準のダイアログに出し、プロセスを止めずに待つ。"""
    from jnius import autoclass
    from android.runnable import run_on_ui_thread

    activity = autoclass('org.kivy.android.PythonActivity').mActivity
    builder_cls = autoclass('android.app.AlertDialog$Builder')
    done = []

    @run_on_ui_thread
    def _go():
        try:
            b = builder_cls(activity)
            b.setTitle('エラーの記録 (Error report)')
            b.setMessage(text)
            b.setCancelable(False)
            b.show()
            done.append(1)
        except Exception:
            done.append(0)

    _go()
    for _ in range(50):
        if done:
            break
        time.sleep(0.2)
    if done != [1]:
        raise RuntimeError('native dialog failed')
    _clear_logs()                                     # 見せられたので、記録は消す
    for _ in range(3600):                             # 画面に残すため、ここで待つ
        time.sleep(1)


def _present(text):
    """まず Kivy の画面、だめなら Android 標準のダイアログで見せる。見せられたら True。"""
    try:
        _show_report(text)
        return True
    except BaseException:                             # SystemExit（画面が作れない）も含む
        pass
    try:
        _show_native(text)
        return True
    except BaseException:
        return False


def _crash(kind, detail):
    text = _env_info() + '\n' + kind + '\n' + detail
    stage = _read(STAGE_LOG)
    if stage:
        text += '\n[最後に到達した段階]\n' + stage
    text += '\n\n' + _kivy_log_tail()
    _write(PY_LOG, text)                              # 見せられなかったときのため、先に記録する
    _remove(ALIVE)
    if _present(text):
        _clear_logs()


def _main():
    prev_py = _read(PY_LOG)
    prev_native = _read(NATIVE_LOG)
    prev_stage = _read(STAGE_LOG)
    died = os.path.exists(ALIVE)

    if prev_py or prev_native or died:                # 前回、異常に終わっていた → まず原因を見せる
        parts = []
        if prev_py:
            parts.append('[Python のエラー]\n' + prev_py)
        if prev_native:
            parts.append('[強制終了の記録]\n' + prev_native)
        if died and not (prev_py or prev_native):
            parts.append('[前回の起動は、エラーの記録なしに終了しました]')
        if prev_stage:
            parts.append('[最後に到達した段階]\n' + prev_stage)
        text = '\n\n'.join(parts) + '\n\n' + _kivy_log_tail()
        _clear_logs()
        if _present(text):
            return

    _clear_logs()
    _write(ALIVE, '1')
    try:                                              # 強制終了の記録を、次の起動で読めるようにする
        import faulthandler
        global _fh_file
        _fh_file = open(NATIVE_LOG, 'w')
        faulthandler.enable(file=_fh_file, all_threads=True)
    except Exception:
        pass

    _stage('main.py 開始')
    try:
        _stage('go_app を読み込み中')
        import go_app
        _stage('go_app を読み込み済み → 画面を作って実行中')
        go_app.run()
        _stage('正常に終了')
        _clear_logs()
    except SystemExit as e:
        if e.code in (None, 0):
            _clear_logs()
            return
        # Kivy は「画面を作れない」ときに sys.exit(1) で静かに終わる。エラーとして扱う。
        _crash('SystemExit(%r)  ※Kivy が画面を作れずに終了した可能性があります' % (e.code,),
               traceback.format_exc())
    except BaseException:
        _crash('Python のエラー', traceback.format_exc())


_main()
