#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
go_core.py — 碁盤 変化図記録アプリの中核（画面に依存しない部分）

局面グラフ・着手・コウ・対称な局面の合流・計地・終局記録・保存・書き出しなど。
Tkinter 版（go_00047.py）のコードをそのまま取り出したもので、画面（Kivy）は main.py が担当します。
"""

import json
import os
import random
import sys
import time

IS_ANDROID = 'ANDROID_ROOT' in os.environ or 'ANDROID_DATA' in os.environ
IS_MOBILE = True          # 盤の大きさの計算（_margin_for など）はスマホ用。Kivy 版では使いません

# ---------------------------------------------------------------------------
# 定数
# ---------------------------------------------------------------------------
MIN_SIZE, MAX_SIZE = 5, 19
EMPTY, BLACK, WHITE = 0, 1, 2
ALL_COLS = 'ABCDEFGHJKLMNOPQRST'       # I を除く標準表記
ALL_SGF_LETTERS = 'abcdefghijklmnopqrs'
def _margin_for(cell):
    """盤の周りの余白。スマホでは端の石（半径0.44マス）が切れないよう、石の半径＋座標文字の分を確保する。"""
    return round(cell * 0.44) + 26 if IS_MOBILE else 42


MARGIN = 32 if IS_MOBILE else 42
LABEL_DY, LABEL_DX = (20, 18) if IS_MOBILE else (22, 26)   # 座標文字の位置

# 路数に依存する値。set_board_size() で設定する（既定は9路）
N = 9
COLS = list(ALL_COLS[:N])
SGF_LETTERS = ALL_SGF_LETTERS[:N]
CELL = 45
BOARD_PX = MARGIN * 2 + CELL * (N - 1)


# ---------------------------------------------------------------------------
# 盤の対称（8通り）
# ---------------------------------------------------------------------------
# 変換 t: 0 そのまま / 1 右90度 / 2 180度 / 3 左90度 / 4 左右反転 / 5 上下反転 / 6 斜め反転 / 7 斜め反転（逆）
PERM = []      # PERM[t][i] = 点 i を変換 t したあとの点
INV = []       # INV[t]     = t の逆変換の番号
COMP = []      # COMP[a][b] = 『先に b、あとに a』を行う変換の番号


def _build_symmetry_tables(n):
    global PERM, INV, COMP

    def image(t, r, c):
        return [(r, c), (c, n - 1 - r), (n - 1 - r, n - 1 - c), (n - 1 - c, r),
                (r, n - 1 - c), (n - 1 - r, c), (c, r), (n - 1 - c, n - 1 - r)][t]

    perms = [tuple(rr * n + cc for rr, cc in (image(t, r, c) for r in range(n) for c in range(n)))
             for t in range(8)]
    where = {p: t for t, p in enumerate(perms)}
    inv = []
    for p in perms:
        q = [0] * (n * n)
        for i, j in enumerate(p):
            q[j] = i
        inv.append(where[tuple(q)])
    comp = [[where[tuple(perms[a][perms[b][i]] for i in range(n * n))] for b in range(8)]
            for a in range(8)]
    PERM, INV, COMP = perms, inv, comp


def transform_board(board, t):
    """盤 board を変換 t した盤（石の点 i が PERM[t][i] へ移る）。"""
    if t == 0:
        return list(board)
    p = PERM[t]
    out = [EMPTY] * len(board)
    for i, v in enumerate(board):
        out[p[i]] = v
    return out


def map_ko(ko, t):
    return None if ko is None else PERM[t][ko]


def canonical_form(board, ko):
    """8通りの向きのうち、盤面（同じならコウの点）が最小になるものを代表形とする。
    戻り値: (代表の盤, 代表のコウ点, 元の盤→代表へ移す変換)。同点なら番号の小さい変換。"""
    best = None
    for t in range(8):
        b = transform_board(board, t)
        k = map_ko(ko, t)
        key = (b, -1 if k is None else k)
        if best is None or key < best[0]:
            best = (key, b, k, t)
    return best[1], best[2], best[3]


def automorphisms(board, ko):
    """盤とコウの点を変えない変換（局面自身の対称）の一覧。必ず 0（そのまま）を含む。"""
    base = list(board)
    return [t for t in range(8) if transform_board(base, t) == base and map_ko(ko, t) == ko]


def rep_point(s, group):
    """局面の対称 group で重なる点のうち最小の点 s_rep と、s を s_rep へ移す変換 g を返す。"""
    best = None
    for g in group:
        v = PERM[g][s]
        if best is None or v < best[0]:
            best = (v, g)
    return best


def set_board_size(n, max_board_px=None):
    """路数を設定する。盤・座標表記・描画サイズに関わるモジュール変数をまとめて更新する。
    盤を作る前（起動時）に呼ぶ。max_board_px を渡すと、盤の一辺がそれに収まるようマスを縮める。"""
    global N, COLS, SGF_LETTERS, CELL, BOARD_PX, MARGIN
    N = n
    _build_symmetry_tables(n)
    COLS = list(ALL_COLS[:n])
    SGF_LETTERS = ALL_SGF_LETTERS[:n]
    cell = max(28, min(45, round(360 / (n - 1))))
    if max_board_px is not None:
        if IS_MOBILE:
            cell = min(cell, int((max_board_px - 54) / (n - 1 + 0.88)))
        else:
            cell = min(cell, (max_board_px - MARGIN * 2) // (n - 1))
    CELL = max(16, cell)
    MARGIN = _margin_for(CELL)
    BOARD_PX = MARGIN * 2 + CELL * (n - 1)


_build_symmetry_tables(N)

RIGHT_W = 520       # 右側パネルの幅（固定）


def set_cell_size(cell):
    """マスの大きさだけを変える（ウィンドウの大きさに合わせて盤を伸縮させるときに使う）。"""
    global CELL, BOARD_PX, MARGIN
    CELL = cell
    MARGIN = _margin_for(CELL)
    BOARD_PX = MARGIN * 2 + CELL * (N - 1)


def hoshi_points(n):
    """路数 n の星（目印の点）の位置 [(行, 列), ...]。"""
    if n < 7:
        return [(n // 2, n // 2)] if n % 2 else []
    e = 2 if n < 11 else (3 if n == 11 else (2 if n < 13 else 3))   # 11路は4の4（端から数えて4つ目）
    lo, hi = e, n - 1 - e
    pts = [(lo, lo), (lo, hi), (hi, lo), (hi, hi)]
    if n == 11:              # 11路は四隅の4つだけ（中央の点はなし）
        return pts
    if n % 2:
        m = n // 2
        pts.append((m, m))
        if n >= 13:
            pts += [(lo, m), (hi, m), (m, lo), (m, hi)]
    return pts


_DATA_DIR_OVERRIDE = None


def set_data_dir(path):
    """棋譜データの置き場所を指定する（Android ではアプリ専用の保存場所）。"""
    global _DATA_DIR_OVERRIDE
    _DATA_DIR_OVERRIDE = path
    os.makedirs(path, exist_ok=True)


def _data_dir():
    """棋譜データの置き場所。set_data_dir で指定がなければ、スクリプトと同じフォルダ。"""
    if _DATA_DIR_OVERRIDE:
        return _DATA_DIR_OVERRIDE
    try:
        d = os.path.dirname(os.path.abspath(__file__))
    except NameError:
        d = os.getcwd()
    if os.access(d, os.W_OK):
        return d
    home = os.path.expanduser('~')
    return home if os.access(home, os.W_OK) else os.getcwd()


LEGACY_DATA_FILE = os.path.join(_data_dir(), 'go9_kifu_data.json')    # 以前の、全路数をまとめた保存ファイル


def data_file(n):
    """n路盤の棋譜の保存先。路数ごとに別ファイル（go_data_9.json、go_data_11.json など）。"""
    return os.path.join(_data_dir(), f'go_data_{n}.json')


def _interim_data_file(n):
    """一時期使っていた保存ファイル名（go9_kifu_data_9.json など）。あれば引き継ぐ。"""
    return os.path.join(_data_dir(), f'go9_kifu_data_{n}.json')

COLOR_BG = '#1b1a17'
COLOR_PANEL = '#242220'
COLOR_WOOD = '#ddb170'
COLOR_INK = '#241f19'
COLOR_PAPER = '#efe7d8'
COLOR_SHU = '#b3432d'
COLOR_STONE_B = '#0d0d0d'
COLOR_STONE_W = '#f7f2e6'


def _blend(fg_hex, bg_hex, alpha):
    """fg_hex を bg_hex に alpha で合成し、疑似的な半透明色を作る汎用関数。
    Canvasのstippleはプラットフォームによって正しく表示されないことがあるため、
    実際に色を混ぜて『背景が透けて見える』薄さを再現する。alpha=1.0で不透明、
    alphaが小さいほど背景色に近づき薄く見える。"""
    def to_rgb(h):
        h = h.lstrip('#')
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    fg = to_rgb(fg_hex)
    bg = to_rgb(bg_hex)
    blended = tuple(round(alpha * f + (1 - alpha) * b) for f, b in zip(fg, bg))
    return '#%02x%02x%02x' % blended


def _blend_with_board(hex_color, alpha):
    """指定した色を碁盤の色(COLOR_WOOD)に溶け込ませる（_blend のショートカット）。"""
    return _blend(hex_color, COLOR_WOOD, alpha)


# ---------------------------------------------------------------------------
# 碁のルール（着手・呼吸点・アタリ判定）
# ---------------------------------------------------------------------------
def idx(r, c):
    return r * N + c


def neighbors(r, c):
    res = []
    if r > 0:
        res.append((r - 1, c))
    if r < N - 1:
        res.append((r + 1, c))
    if c > 0:
        res.append((r, c - 1))
    if c < N - 1:
        res.append((r, c + 1))
    return res


def get_group(board, r, c):
    color = board[idx(r, c)]
    stones = {idx(r, c)}
    stack = [(r, c)]
    libs = set()
    while stack:
        cr, cc = stack.pop()
        for nr, nc in neighbors(cr, cc):
            ni = idx(nr, nc)
            v = board[ni]
            if v == EMPTY:
                libs.add(ni)
            elif v == color and ni not in stones:
                stones.add(ni)
                stack.append((nr, nc))
    return stones, len(libs)


def place_stone(board, r, c, color):
    """石を置く。成功時は (True, 新盤面, 取った石のindexリスト, None)、
    失敗時は (False, None, None, 理由文字列) を返す。"""
    if board[idx(r, c)] != EMPTY:
        return False, None, None, 'occupied'
    nb = board[:]
    nb[idx(r, c)] = color
    opp = WHITE if color == BLACK else BLACK
    captured = []
    for nr, nc in neighbors(r, c):
        if nb[idx(nr, nc)] == opp:
            stones, libs = get_group(nb, nr, nc)
            if libs == 0:
                for s in stones:
                    nb[s] = EMPTY
                    captured.append(s)
    stones, libs = get_group(nb, r, c)
    if libs == 0:
        return False, None, None, 'suicide'
    return True, nb, captured, None


METHOD_LABELS = {
    'score': '目',
    'resign': '中押し',
    'time': '時間切れ',
    'other': 'その他',
}


def _fmt_margin(x):
    """3.0 -> '3'、3.5 -> '3.5' のように整形する。"""
    x = round(x, 1)
    if x == int(x):
        return str(int(x))
    return str(x)


def format_result_text(result):
    """result辞書を『黒 3.5目勝ち』のような日本語表示にする。"""
    if not result:
        return ''
    bs = result.get('black_score', '')
    ws = result.get('white_score', '')
    komi_note = ''
    try:
        if result.get('komi') not in (None, '') and float(result['komi']) != 0:
            komi_note = f"＋コミ{result['komi']}"
    except ValueError:
        pass
    score_note = f'（黒{bs} - 白{ws}{komi_note}）' if bs and ws else ''
    if result.get('winner') == 'draw':
        note = result.get('note', '')
        base = '持碁（引き分け）' + score_note
        return base + (f'　{note}' if note else '')
    winner_label = '黒' if result.get('winner') == 'B' else '白'
    method = result.get('method', 'score')
    if method == 'score':
        margin = result.get('margin', '').strip()
        base = f'{winner_label} {margin}目勝ち' if margin else f'{winner_label}の勝ち'
        base += score_note
    elif method == 'resign':
        base = f'{winner_label}の中押し勝ち'
    elif method == 'time':
        base = f'{winner_label}の時間切れ勝ち'
    else:
        base = f'{winner_label}の勝ち'
    note = result.get('note', '').strip()
    if note:
        base += f'　{note}'
    return base


def result_to_sgf(result):
    """result辞書をSGFのRE[]プロパティ値に変換する。"""
    if not result:
        return None
    if result.get('winner') == 'draw':
        return '0'
    winner_code = result.get('winner', 'B')
    method = result.get('method', 'score')
    if method == 'score':
        margin = result.get('margin', '').strip()
        return f'{winner_code}+{margin}' if margin else f'{winner_code}+'
    if method == 'resign':
        return f'{winner_code}+R'
    if method == 'time':
        return f'{winner_code}+T'
    return f'{winner_code}+'


# ---------------------------------------------------------------------------
# 局面グラフ（局面重視の棋譜データ）
# ---------------------------------------------------------------------------
# 棋譜を「手順の木」ではなく「局面の集まり」として持つ。
#   Position … 1つの局面。盤面・手番・コウ禁止点・連続パス数が同じなら、
#              どの手順で到達しても同一の局面として1つにまとまる。
#              左右反転・上下反転・回転で重なる向きも同じ局面とみなし、盤は8通りの向きの
#              代表形（盤面が最小になる向き）で保存する。
#              コメントと終局記録は局面に付く（手順が違っても共有される）。
#   手(edge) … 局面から局面への遷移 dict(kind, color, r, c, sym, to)
#              (r, c) は移る元の局面の保存向きでの点、sym は『手を打った結果の盤』を
#              移る先の局面の保存向きへ直す変換。局面自身が対称なときは、重なる位置の手を
#              1つの手（最小の点）にまとめて記録する。
#              画面に出す向き（view）は手順ごとに GoKifuApp.views が持ち、打った通りに見える。
#              kind='move' 着手 / 'pass' パス / 'edit' 石の配置・消去
#              color は着手した色（edit の場合は置いた色、EMPTY なら消去）
# 手数・アゲハマは「どの手順で来たか」で変わるため局面には持たず、
# 現在たどっている手順（GoKifuApp.path）から数える。
def position_key(board, to_move, ko, passes):
    """同一局面の判定キー。"""
    return (tuple(board), to_move, ko, passes)


def is_own_eye(board, r, c, color):
    """(r, c) が color 自身の石に四方（盤の端は壁）を囲まれた1点の眼（隙間）か。"""
    return all(board[idx(nr, nc)] == color for nr, nc in neighbors(r, c))


def chain_of(board, s):
    """点 s の石とつながった同じ色の石（連）の点の集合。"""
    color, chain, stack = board[s], {s}, [s]
    while stack:
        p = stack.pop()
        for nr, nc in neighbors(p // N, p % N):
            q = idx(nr, nc)
            if q not in chain and board[q] == color:
                chain.add(q)
                stack.append(q)
    return chain


def estimate_dead_stones(board):
    """死に石の簡易判定（目安）。色 X について、空点と X の石だけがつながった領域が
    相手 Y の石と盤の端に囲まれていて（盤の半分以下の広さ）、その中に
    『眼』が2つ分なければ、領域内の X の石を死に石とみなす。
    眼 = 周りがすべて X の石の空点のつながり。1点〜5点は1つ分、6点以上は2つ分（眼を作れる広さ）。
    狭い囲みから順に判定し、死に石と決まった石は取り除いたものとして次の判定に使う
    （地の中の敵の孤立石が、地を囲む石を死に石に見せてしまうのを防ぐ）。
    セキや、眼がまだない生き石などは判定できないので、手で直す前提。"""
    total = N * N
    comps = []
    for x in (BLACK, WHITE):
        y = WHITE if x == BLACK else BLACK
        seen = set()
        for start in range(total):
            if start in seen or board[start] == y:
                continue
            comp, stack, touches_y = [], [start], False
            seen.add(start)
            while stack:
                p = stack.pop()
                comp.append(p)
                for nr, nc in neighbors(p // N, p % N):
                    q = idx(nr, nc)
                    if board[q] == y:
                        touches_y = True
                    elif q not in seen:
                        seen.add(q)
                        stack.append(q)
            xs = [p for p in comp if board[p] == x]
            if xs and touches_y and len(comp) * 2 <= total:
                comps.append((len(comp), x, comp, xs))
    comps.sort(key=lambda t: (t[0], t[1]))
    work, dead = list(board), set()
    for _, x, comp, xs in comps:
        if all(p in dead for p in xs):
            continue
        y = WHITE if x == BLACK else BLACK
        eyes, seen_e = 0, set()
        for p in comp:
            if work[p] != EMPTY or p in seen_e:
                continue
            region, pure, st = [], True, [p]
            seen_e.add(p)
            while st:
                a_ = st.pop()
                region.append(a_)
                for nr, nc in neighbors(a_ // N, a_ % N):
                    q = idx(nr, nc)
                    if work[q] == EMPTY:
                        if q not in seen_e:
                            seen_e.add(q)
                            st.append(q)
                    elif work[q] == y:
                        pure = False
            if pure:
                eyes += 2 if len(region) >= 6 else 1
        if eyes < 2:
            for p in xs:
                dead.add(p)
                work[p] = EMPTY
    return dead


def score_position(board, dead):
    """死に石 dead を取り除いたものとして地を数える（日本ルールの目安）。
    空点のつながりが片方の色だけに接していれば、その色の地。死に石があった点も地に数え、
    死に石は相手のアゲハマとして更に1点（＝死石1個につき2点）。
    戻り値: dict(owner={点: 色}, terr={色: 地の数}, dead={色: 死石の数})"""
    b2 = [EMPTY if i in dead else v for i, v in enumerate(board)]
    owner, terr, seen = {}, {BLACK: 0, WHITE: 0}, set()
    for start in range(N * N):
        if b2[start] != EMPTY or start in seen:
            continue
        region, colors, stack = [], set(), [start]
        seen.add(start)
        while stack:
            p = stack.pop()
            region.append(p)
            for nr, nc in neighbors(p // N, p % N):
                q = idx(nr, nc)
                if b2[q] == EMPTY:
                    if q not in seen:
                        seen.add(q)
                        stack.append(q)
                else:
                    colors.add(b2[q])
        if len(colors) == 1:
            col = next(iter(colors))
            terr[col] += len(region)
            for p in region:
                owner[p] = col
    dead_n = {BLACK: sum(1 for i in dead if board[i] == BLACK),
              WHITE: sum(1 for i in dead if board[i] == WHITE)}
    return dict(owner=owner, terr=terr, dead=dead_n)


def count_stones(board):
    return sum(1 for v in board if v != EMPTY)


def ko_point_after(new_board, r, c, captured):
    """(r, c) に打ってちょうど1子を取り、打った石が1子で呼吸点が1つ（＝取られた点）だけの場合、
    その取られた点が『直後に相手が打てないコウの点』になる。"""
    if len(captured) != 1:
        return None
    stones, libs = get_group(new_board, r, c)
    if len(stones) == 1 and libs == 1:
        return captured[0]
    return None


def find_move(pos, kind, color, r, c):
    """局面 pos から出ている手のうち、同じ手があればそれを返す。"""
    for mv in pos.moves:
        if mv['kind'] == kind and mv['color'] == color and mv['r'] == r and mv['c'] == c:
            return mv
    return None


HELP_TEXT = """■ 基本の操作
・盤上をクリックして着手します（手番は自動で交代します）。
・既存の変化がある局面で別の手を打つと、新しい変化（枝）として記録されます。記録済みの同じ手を打つと、その変化へ移動します。
・「パス」でパス、「この手を削除」でいまの手を削除します（他の手順から到達できなくなった先の変化も一緒に消えます）。
・「開始局面へ」で、記録を消さずに開始局面へ戻ります。
・「着手モード」で、黒石・白石の配置や消去ができます。

■ 局面の合流
・別の手順で同じ局面（盤面・手番・コウの状態が同じ）になったときは、同じ局面として合流し、コメント・終局記録・以降の変化を共有します。
・左右・上下の反転や回転で重なる形も同じ局面です。盤は常に、打った通りの向きで表示されます。
・他の手順からも来られる局面では、手数の横に「直前の局面 n 通り」と表示されます。

■ 手の移動（↑↓キー・マウスホイール）
・↑キーで一手戻り、↓キーで一手進みます。分岐は考えず、直近にたどった手順に沿って動きます。
・直近の手順の終わりでも、記録済みの次の手が1つだけなら、↓キー（ホイールを下へ）でその手に進みます。次の手が2つ以上あるときは進みません。
・盤上のマウスホイールも同じで、上へ回すと戻り、下へ回すと進みます。
・コメント欄に入力している間は、↑↓は行の移動に使われます（Esc キーか盤をクリックで抜けられます）。

■ 次の一手の表示
・薄く表示される石は、その局面から記録済みの次の一手です。
・石の上の数字は、その手のあと記録済みの終局情報をたどり、双方が最善で進めた場合の目数差です（記録がなければ ？）。文字色は手番側から見て、水色が勝ち・赤が負け、持碁と記録なしは灰色です。
・その下の小さい数字は、その手の先に記録済みの終局の数です。

■ 自動着手
・「ランダム着手」: いまの局面から手番どおりに、打てる場所へランダムに打ち進めます（自分の石に囲まれた1点の眼は埋めません）。「1手」「10手」、または入力した手数で実行します。打てる場所がなければパスして続け、パスが連続したところで終了します（パスも1手に数えます）。
・「終局数最少へ」: 同じ要領で、その手の先に記録済みの終局の数（薄い石の下の小さい数字）が最も少ない点に打ちます。同じ数の点が複数あれば、その中からランダムです。記録のない点は0として扱います。パスと終了の扱いはランダム着手と同じです。

■ 計地（地を数える）
・「地を数える」で計地モードになります。死石を簡易判定して、地を小さな四角、死石を赤い×で示します。
・盤上の石をクリックすると、その石を含む連の死石の指定を切り替えます。「死石を自動判定」でやり直し、「死石を解除」ですべて外します。
・死石は、地とアゲハマで1個につき2点に数えます。結果はコミなしの目安で、「終局として記録」には自動では入りません。
・簡易判定では、セキや、眼がまだない生き石は判定できません。手でクリックして直してください。

■ 終局の記録
・「この局面を終局として記録」で、決着方法（目数・中押し・時間切れ・その他）と勝者を記録します。
・目数のときは、黒と白の盤上の目数を入力します。コミは別の欄で、初期値は白に6.5目です（0 ならコミなし、マイナスなら黒に加算）。
・「地を数える」の計地モードで数えている最中は、ボタンが「計地の結果で終局を記録」に変わります。押すとダイアログを出さず、そのときの黒・白の合計（地＋アゲハマ＋死石）とコミ（白6.5目）で、いまの局面に登録します。登録したら、計地モードは終了します。すでに記録があれば置き換えます（メモは残ります）。コミなどを変えたいときは、計地を終えてから記録してください。
・勝者と目数差は、黒の目数 −（白の目数 ＋ コミ）から自動で計算されます。以前に記録したものを開くと、コミ込みで入力した値はコミ 0 として表示されます。

■ 保存
・棋譜は自動で保存され（路数ごとに1つ）、次の起動時に自動で読み込まれます。
・名前を付けて残す場合は、「棋譜の保存」から保存します。
・起動時に路数を選びます。`--size 13` のように指定すると、選択画面を省略できます。
"""


class Position:
    def __init__(self, pid, board, to_move, ko=None, passes=0, comment='', result=None):
        self.id = pid
        self.board = board          # list[81] of 0/1/2
        self.to_move = to_move      # この局面で次に打つ側 (BLACK / WHITE)
        self.ko = ko                # コウで直後に打てない点の index（なければ None）
        self.passes = passes        # 連続パス数 (0, 1, 2)
        self.moves = []             # この局面から記録済みの手（edge dict のリスト。記録順）
        self.comment = comment
        # result: None、または dict(winner='B'/'W'/'draw', method='score'/'resign'/'time'/'other',
        #         margin=str, note=str) — この局面を終局として記録した場合に設定される
        self.result = result

    @property
    def key(self):
        return position_key(self.board, self.to_move, self.ko, self.passes)

    def to_dict(self):
        return {
            'id': self.id, 'board': self.board, 'to_move': self.to_move,
            'ko': self.ko, 'passes': self.passes, 'moves': self.moves,
            'comment': self.comment, 'result': self.result,
        }

    @staticmethod
    def from_dict(d):
        p = Position(d['id'], d['board'], d['to_move'], d.get('ko'), d.get('passes', 0),
                     d.get('comment', ''), d.get('result'))
        p.moves = [dict(m) for m in d.get('moves', [])]
        return p


def convert_legacy_record(rec):
    """旧形式（手順ツリー rec['nodes']）の棋譜を局面グラフに変換する。
    盤面・手番・コウ・連続パス数が同じ局面は1つに統合する。
    戻り値: (positions, root_id, next_id, 統合された局面数)"""
    old = rec['nodes']
    positions, index = {}, {}
    state = {'n': 0, 'merged': 0}

    def old_to_move(n):
        # 旧仕様の手番: 直前が黒→白、白→黒、開始局面・配置のあと→黒
        return WHITE if n['color'] == BLACK else BLACK

    def get_or_create(n, to_move, ko, passes):
        key = position_key(n['board'], to_move, ko, passes)
        comment = n.get('comment', '') or ''
        result = n.get('result')
        pid = index.get(key)
        if pid is None:
            state['n'] += 1
            pid = f"p{state['n']}"
            positions[pid] = Position(pid, list(n['board']), to_move, ko, passes, comment, result)
            index[key] = pid
            return pid
        # 同じ局面に統合: コメントは連結、終局記録は先にあった方を優先
        state['merged'] += 1
        p = positions[pid]
        if comment and comment not in p.comment.split('\n'):
            p.comment = f'{p.comment}\n{comment}' if p.comment else comment
        if p.result is None and result:
            p.result = result
        return pid

    root_old = rec['root_id']
    root_pid = get_or_create(old[root_old], BLACK, None, 0)
    stack = [(root_old, root_pid, 0)]
    while stack:
        oid, pid, passes = stack.pop()
        o = old[oid]
        src_pos = positions[pid]
        nxt = []
        for cid in o['children']:
            ch = old[cid]
            if ch['color'] == 'edit':
                kind, color, r, c = 'edit', ch.get('edit_color') or EMPTY, ch['r'], ch['c']
                ko, ch_passes = None, 0
            elif ch.get('is_pass'):
                kind, color, r, c = 'pass', ch['color'], None, None
                ko, ch_passes = None, min(passes + 1, 2)
            else:
                kind, color, r, c = 'move', ch['color'], ch['r'], ch['c']
                captured = [i for i in range(N * N)
                            if o['board'][i] not in (EMPTY, color) and ch['board'][i] == EMPTY]
                ko, ch_passes = ko_point_after(ch['board'], r, c, captured), 0
            tpid = get_or_create(ch, old_to_move(ch), ko, ch_passes)
            if tpid != pid and find_move(src_pos, kind, color, r, c) is None:
                src_pos.moves.append({'kind': kind, 'color': color, 'r': r, 'c': c, 'to': tpid})
            nxt.append((cid, tpid, ch_passes))
        stack.extend(reversed(nxt))
    return positions, root_pid, state['n'] + 1, state['merged']


def canonicalize_positions(old, root_id):
    """向きをそろえていない局面グラフ old を、盤の対称（8通り）を同一視した局面グラフに作り直す。
    戻り値: (positions, 開始局面ID, next_id, mapping, 統合件数)
    mapping: 旧ID -> (新ID, 旧の向きから新の保存向きへの変換)"""
    positions, index, mapping = {}, {}, {}
    state = {'n': 0, 'merged': 0}
    order, seen, stack = [], set(), [root_id]
    while stack:                                   # 開始局面から手をたどって到達できる局面だけ
        oid = stack.pop()
        if oid in seen or oid not in old:
            continue
        seen.add(oid)
        order.append(oid)
        stack.extend(reversed([m['to'] for m in old[oid].moves]))
    for oid in order:
        o = old[oid]
        cb, cko, t = canonical_form(o.board, o.ko)
        key = position_key(cb, o.to_move, cko, o.passes)
        pid = index.get(key)
        if pid is None:
            state['n'] += 1
            pid = f"p{state['n']}"
            positions[pid] = Position(pid, cb, o.to_move, cko, o.passes, o.comment or '', o.result)
            index[key] = pid
        else:
            state['merged'] += 1
            p = positions[pid]
            if o.comment and o.comment not in p.comment.split('\n'):
                p.comment = f'{p.comment}\n{o.comment}' if p.comment else o.comment
            if p.result is None and o.result:
                p.result = o.result
        mapping[oid] = (pid, t)
    for oid in order:
        o = old[oid]
        apid, t_a = mapping[oid]
        a = positions[apid]
        group = automorphisms(a.board, a.ko)
        for e in o.moves:
            if e['to'] not in mapping:
                continue
            bo = old[e['to']]
            x = transform_board(bo.board, t_a)        # 手を打った結果（a の保存向き）
            ko_x = map_ko(bo.ko, t_a)
            if e['kind'] == 'pass':
                s_rep, g = None, 0
            else:
                s_rep, g = rep_point(PERM[t_a][idx(e['r'], e['c'])], group)
            cb, cko, sym = canonical_form(transform_board(x, g), map_ko(ko_x, g))
            bpid = mapping[e['to']][0]
            if positions[bpid].board != cb or positions[bpid].ko != cko:
                continue                               # 記録に矛盾がある手は引き継げない
            r, c = (None, None) if s_rep is None else divmod(s_rep, N)
            if find_move(a, e['kind'], e['color'], r, c) is None:
                a.moves.append({'kind': e['kind'], 'color': e['color'], 'r': r, 'c': c,
                                'sym': sym, 'to': bpid})
    return positions, mapping[root_id][0], state['n'] + 1, mapping, state['merged']


def graph_from_record(rec):
    """保存された棋譜 rec から局面グラフを作る。
    向きをそろえていない旧形式（手順ツリー、または古い局面形式）は、読み込み時に
    対称を同一視した局面グラフへ変換する。
    戻り値: dict(positions, root_id, next_id, path, views, line, line_views, merged)"""
    path = list(rec.get('path') or [])
    line = list(rec.get('line') or [])
    if 'positions' in rec and rec.get('canonical'):
        return dict(positions={pid: Position.from_dict(d) for pid, d in rec['positions'].items()},
                    root_id=rec['root_id'], next_id=rec['next_id'],
                    path=path, views=list(rec.get('views') or []),
                    line=line, line_views=list(rec.get('line_views') or []), merged=0)
    merged = 0
    if 'positions' in rec:
        old = {pid: Position.from_dict(d) for pid, d in rec['positions'].items()}
        old_root = rec['root_id']
    else:
        old, old_root, _, merged = convert_legacy_record(rec)
    positions, root_id, next_id, mapping, merged2 = canonicalize_positions(old, old_root)

    def convert(ids):
        if not all(i in mapping for i in ids):
            return [], []
        # 旧の盤の向き（そのまま表示していた）は、新しい保存向きに INV[t] を掛けたもの
        return [mapping[i][0] for i in ids], [INV[mapping[i][1]] for i in ids]

    path, views = convert(path)
    line, line_views = convert(line)
    return dict(positions=positions, root_id=root_id, next_id=next_id, path=path, views=views,
                line=line, line_views=line_views, merged=merged + merged2)


# ---------------------------------------------------------------------------
# 記録済みの終局情報から求める「最善手順での結果」
# ---------------------------------------------------------------------------
BIG = 1000.0   # 目数のない決着（中押し等）を表す大きな値


def result_value(result):
    """終局記録を『黒から見た目数差』にする（黒勝ち=正、白勝ち=負、持碁=0）。
    中押し・時間切れなど目数のない決着は ±BIG。"""
    winner = result.get('winner')
    if winner == 'draw':
        return 0.0
    sign = 1.0 if winner == 'B' else -1.0
    if result.get('method', 'score') != 'score':
        return sign * BIG
    try:
        return sign * float(result.get('margin') or 0)
    except ValueError:
        return sign * BIG


def position_value(positions, pid, memo, visiting=None):
    """局面 pid から、記録済みの手だけをたどって双方が最善を尽くした場合の結果
    （黒から見た目数差）を返す。黒番なら最大、白番なら最小を選ぶ。
    終局記録のある局面はそこで確定。記録の先に終局情報がなければ None。"""
    if pid in memo:
        return memo[pid]
    pos = positions[pid]
    if pos.result:
        value = result_value(pos.result)
    else:
        visiting = visiting if visiting is not None else set()
        if pid in visiting:          # パス合戦などの循環はたどらない
            return None
        visiting.add(pid)
        vals = [position_value(positions, m['to'], memo, visiting) for m in pos.moves]
        visiting.discard(pid)
        vals = [v for v in vals if v is not None]
        if not vals:
            value = None
        else:
            value = max(vals) if pos.to_move == BLACK else min(vals)
    memo[pid] = value
    return value


def count_results(positions, pid):
    """局面 pid から記録済みの手をたどって到達できる終局記録（結果の付いた局面）の数。
    結果の付いた局面は終点として扱い、その先はたどらない（最善手順の計算と同じ扱い）。"""
    seen, stack, n = set(), [pid], 0
    while stack:
        p = stack.pop()
        if p in seen:
            continue
        seen.add(p)
        pos = positions[p]
        if pos.result:
            n += 1
        else:
            stack.extend(m['to'] for m in pos.moves)
    return n


COLOR_WIN = '#29b6f6'       # 手番側にとって勝ち（水色）
COLOR_LOSE = '#e53935'      # 手番側にとって負け（赤）
COLOR_EVEN = '#6b6558'      # 持碁・終局記録なし
COLOR_TEXT_SHADOW = '#1a1712'


def is_win_for(value, to_move):
    """結果（黒から見た目数差）が、手番側 to_move にとって勝ちか。"""
    return value > 0 if to_move == BLACK else value < 0


def value_color(value, to_move):
    """手番側 to_move から見た勝ち（水色）・負け（赤）の色。持碁・記録なしは灰色。"""
    if value is None or value == 0:
        return COLOR_EVEN
    return COLOR_WIN if is_win_for(value, to_move) else COLOR_LOSE


def format_value(value, to_move):
    """盤上に出す文字。勝ち負けは色で示すので、目数だけを出す（黒・白の文字は付けない）。
    目数のない決着（中押し等）は手番側から見て『勝』『負』。"""
    if value is None:
        return '？'
    if abs(value) >= BIG:
        return '勝' if is_win_for(value, to_move) else '負'
    if value == 0:
        return '持'
    return _fmt_margin(abs(value))


DEFAULT_KOMI = 6.5      # 目数で終局を記録するときのコミ（白に加算する目数）の初期値


def make_score_result(black, white, komi, note=''):
    """黒・白の（コミを含まない）目数とコミ（白に加算）から、目数の終局記録を作る。
    勝者と目数差は 黒 −（白 ＋ コミ）で決まる。"""
    diff = black - (white + komi)
    winner = 'B' if diff > 0 else ('W' if diff < 0 else 'draw')
    return {
        'winner': winner, 'method': 'score',
        'margin': _fmt_margin(abs(diff)) if winner != 'draw' else '0', 'note': note,
        'black_score': _fmt_margin(black), 'white_score': _fmt_margin(white),
        'komi': _fmt_margin(komi),
    }



class _Var:
    """tk.StringVar の代わり（着手モードの保持用）。"""
    def __init__(self, value=''):
        self._v = value

    def get(self):
        return self._v

    def set(self, v):
        self._v = v


class _ImmediateScheduler:
    """root.after の代わり。画面側が Clock などに差し替える。既定はその場で実行する。"""
    def after(self, ms, fn):
        fn()
        return None

    def after_cancel(self, job):
        pass


class GoModel:
    """棋譜の状態と操作。画面への反映は、次のフックを画面側が差し替えて受け取る。
       on_render(): 状態が変わったので描き直す / on_toast(msg): 短い通知を出す /
       confirm(title, msg, on_yes): 確認を出して、はいなら on_yes() を呼ぶ"""
    score_mode = False       # 計地モード（地を数える）
    _dead = frozenset()      # 計地モードで死に石とみなしている点（保存向き）
    _dead_pid = None         # その死に石の指定が対応している局面ID
    _score = None            # 計地の結果（描画用）
    _batch = False           # True の間は再描画せず、最後にまとめて描く（ランダム着手など）
    _batch_merges = 0        # 一括処理中に既存の局面へ合流した回数
    MAX_RANDOM_MOVES = 999
    AUTOSAVE_DELAY_MS = 600

    def __init__(self, scheduler=None):
        self.root = scheduler or _ImmediateScheduler()
        self.positions = {}        # 局面ID -> Position
        self.index = {}            # position_key -> 局面ID（同一局面の判定用）
        self.root_id = None
        self.path = []             # 現在たどっている手順（開始局面から現在局面までの局面ID）
        self.line = []             # 直近にたどった手順の全体。path はその先頭部分
        self.views = []            # path の各局面を画面に出す向き
        self.line_views = []       # line の各局面の向き
        self.next_id = 1
        self.edit_mode = _Var('normal')
        self._autosave_job = None
        self._autosave_warned = False
        self.score_text = ''
        self.on_render = lambda: None
        self.on_toast = lambda msg: None
        self.confirm = lambda title, msg, on_yes: on_yes()

    # ---- 画面とのやりとり ----
    def toast(self, message):
        self.on_toast(message)

    def render(self):
        if self._batch:
            return
        self._update_score()
        self._schedule_autosave()
        self.on_render()

    def _set_score_text(self, text):
        self.score_text = text

    def _set_score_btn_text(self, text):
        pass

    def start(self):
        """この路数の自動保存があれば続きから、なければ新しい棋譜で始める。続きから始めたら True。"""
        restored = self.load_autosave()
        if not restored:
            self.new_game()
        return restored

    def status(self):
        """画面下の表示用: (手番の文字, 手数の文字, アゲハマの文字)。"""
        cur = self.positions[self.current_id]
        move_no, cap_b, cap_w = self._path_stats()
        text = f'{move_no}手目'
        routes = self._count_incoming(cur.id)
        if routes > 1:
            text += f'（{routes}通り）'
        return ('黒番' if cur.to_move == BLACK else '白番', text, f'アゲハマ　黒 {cap_b}　白 {cap_w}')

    def result_text(self):
        cur = self.positions[self.current_id]
        return format_result_text(cur.result) if cur.result else ''

    # ---- 確認つきの操作 ----
    def delete_current_node(self):
        if len(self.path) < 2:
            self.toast('最初の局面は削除できません')
            return
        self.confirm('確認', 'この手を削除しますか？\n'
                     '（他の手順から到達できなくなった局面と、その先の変化も一緒に削除されます）',
                     self._do_delete_current_node)

    def _do_delete_current_node(self):
        cur_id = self.path.pop()
        self.views.pop()
        parent = self.positions[self.path[-1]]
        parent.moves = [m for m in parent.moves if m['to'] != cur_id]
        self.line, self.line_views = list(self.path), list(self.views)
        self._prune_unreachable()
        self.render()

    def clear_result(self):
        cur = self.positions[self.current_id]
        if not cur.result:
            return

        def do():
            cur.result = None
            self.render()
        self.confirm('確認', 'この局面の勝敗・目数差の記録を削除しますか？', do)

    def set_result(self, result):
        """終局記録ダイアログで決めた結果を、いまの局面に登録する。"""
        self.positions[self.current_id].result = result
        self.render()

    def set_comment(self, text):
        cur = self.positions[self.current_id]
        text = text.strip()
        if cur.comment != text:
            cur.comment = text
            self._schedule_autosave()

    def comment(self):
        return self.positions[self.current_id].comment or ''

    # ---- 手動保存した棋譜 ----
    def saved_records(self):
        store = self._load_store()
        records = [r for r in store['records'] if r.get('size', 9) == N]
        return sorted(records, key=lambda r: r['updated'], reverse=True)

    def save_record(self, name):
        name = (name or '').strip()
        if not name:
            self.toast('棋譜の名前を入力してください')
            return False
        store = self._load_store()
        record = {
            'id': f'rec_{int(time.time() * 1000)}',
            'name': name,
            'updated': time.time(),
            'format': 'positions',
            'canonical': True,
            'size': N,
            'root_id': self.root_id,
            'next_id': self.next_id,
            'positions': {pid: p.to_dict() for pid, p in self.positions.items()},
        }
        store['records'].append(record)
        self._save_store(store)
        self.toast('保存しました')
        return True

    def load_record(self, rec):
        if rec.get('size', 9) != N:
            self.toast(f"この棋譜は{rec.get('size', 9)}路盤です")
            return
        # 旧形式（手順ツリー・向きをそろえていない局面形式）は、同じ局面・対称な局面を統合して変換する
        g = graph_from_record(rec)
        self.positions = g['positions']
        self.index = {p.key: pid for pid, p in self.positions.items()}
        self.root_id = g['root_id']
        self.next_id = g['next_id']
        self.path, self.views = [self.root_id], [0]
        self.line, self.line_views = [self.root_id], [0]
        self.render()
        msg = f"「{rec['name']}」を読み込みました"
        if g['merged']:
            msg += f"（形式を変換: 同じ局面・対称な局面 {g['merged']} 件を統合）"
        self.toast(msg)

    def delete_record(self, rec, after=None):
        def do():
            store = self._load_store()
            store['records'] = [r for r in store['records'] if r['id'] != rec['id']]
            self._save_store(store)
            if after:
                after()
        self.confirm('確認', f"「{rec['name']}」を削除しますか？", do)

    def flush(self):
        """終了前など。保留中の自動保存をすぐ書く。"""
        if self._autosave_job is not None:
            self.root.after_cancel(self._autosave_job)
        self._write_autosave()


    @property
    def current_id(self):
        return self.path[-1]

    def new_game(self):
        self.positions = {}
        self.index = {}
        self.next_id = 1
        rid, _ = self._get_or_add_position([EMPTY] * (N * N), BLACK, None, 0)
        self.root_id = rid
        self.path = [rid]
        self.views = [0]
        self.line = [rid]
        self.line_views = [0]
        self.render()

    def _fresh_id(self):
        pid = f'p{self.next_id}'
        self.next_id += 1
        return pid

    def _get_or_add_position(self, board, to_move, ko, passes):
        """同じ局面が既にあればそれを返し、なければ新しく作る。戻り値は (局面ID, 新規作成したか)。"""
        key = position_key(board, to_move, ko, passes)
        pid = self.index.get(key)
        if pid is not None:
            return pid, False
        pid = self._fresh_id()
        self.positions[pid] = Position(pid, list(board), to_move, ko, passes)
        self.index[key] = pid
        return pid, True

    def next_color_to_play(self):
        return self.positions[self.current_id].to_move

    def _advance(self, cur, kind, color, s, board, ko=None):
        """現在の局面 cur から手を進める。s は手の点（cur の保存向きの index。パスは None）、
        board・ko はその手を打った結果（cur の向き）。
        ・cur 自身が対称なとき、重なる位置の手は同じ手として1つにまとめる
        ・結果の局面は8通りの向きの代表形で記録し、記録済みなら（別の手順・別の向きで
          到達済みでも）その局面に合流する
        ・画面の向きは、打った通りに見えるよう views で持ち越す"""
        group = automorphisms(cur.board, cur.ko)
        s_rep, g = (None, 0) if s is None else rep_point(s, group)
        r_rep, c_rep = (None, None) if s_rep is None else divmod(s_rep, N)
        edge = find_move(cur, kind, color, r_rep, c_rep)
        created = False
        new_edge = edge is None
        if new_edge:
            cb, cko, sym = canonical_form(transform_board(board, g), map_ko(ko, g))
            if kind == 'edit':
                to_move, passes = cur.to_move, 0
            else:
                to_move = WHITE if color == BLACK else BLACK
                passes = min(cur.passes + 1, 2) if kind == 'pass' else 0
            pid, created = self._get_or_add_position(cb, to_move, cko, passes)
            edge = {'kind': kind, 'color': color, 'r': r_rep, 'c': c_rep, 'sym': sym, 'to': pid}
            cur.moves.append(edge)
        # 表示向き: 打った結果（cur の向き）= 代表形に sym の逆変換、g の逆変換を順に掛けたもの
        view = COMP[self.views[-1]][COMP[INV[g]][INV[edge.get('sym', 0)]]]
        self.path.append(edge['to'])
        self.views.append(view)
        # 打った手が直近の手順の続きならそのまま、違う手なら、そこから先を新しい直近の手順にする
        if self.line[:len(self.path)] != self.path or self.line_views[:len(self.views)] != self.views:
            self.line, self.line_views = list(self.path), list(self.views)
        self.render()
        if new_edge and not created:
            if self._batch:
                self._batch_merges += 1
            else:
                self.toast('記録済みの同じ局面に合流しました')

    def play_at(self, r, c):
        """(r, c) は画面に表示されている向きの点。保存向きの点に直してから処理する。"""
        cur = self.positions[self.current_id]
        s = PERM[INV[self.views[-1]]][idx(r, c)]
        sr, sc = divmod(s, N)
        mode = self.edit_mode.get()

        if mode != 'normal':
            edit_color = {'black': BLACK, 'white': WHITE, 'empty': EMPTY}[mode]
            if cur.board[s] == edit_color:
                self.toast('すでにその状態です')
                return
            nb = cur.board[:]
            nb[s] = edit_color
            self._advance(cur, 'edit', edit_color, s, nb)
            return

        color = cur.to_move
        ok, new_board, captured, reason = place_stone(cur.board, sr, sc, color)
        if not ok:
            msg = 'その場所には既に石があります' if reason == 'occupied' else '着手禁止点です（自殺手）'
            self.toast(msg)
            return

        if cur.ko == s:
            self.toast('コウのため、その場所には打てません')
            return

        ko = ko_point_after(new_board, sr, sc, captured)
        self._advance(cur, 'move', color, s, new_board, ko)

    def do_pass(self):
        cur = self.positions[self.current_id]
        self._advance(cur, 'pass', cur.to_move, None, cur.board[:])

    def random_moves(self, count):
        """いまの局面から、手番どおりに交互に、打てる場所へランダムに count 手打つ。"""
        self._auto_moves(count, lambda cur, legal: random.choice(legal), 'ランダムに')

    def least_results_moves(self, count):
        """いまの局面から、手番どおりに交互に、終局数が最少の点へ count 手打つ。"""
        self._auto_moves(count, self._choose_least_results, '終局数が最少の点へ')

    def _choose_least_results(self, cur, legal):
        """候補（打てる点）のうち、その手の先に記録済みの終局の数が最も少ないものを選ぶ。
        まだ記録のない手は終局数 0。同じ数の点が複数あれば、その中からランダムに選ぶ。"""
        group = automorphisms(cur.board, cur.ko)
        best, best_n = [], None
        for cand in legal:
            s_rep = rep_point(cand[0], group)[0]         # 局面の対称で重なる点は同じ手
            edge = find_move(cur, 'move', cur.to_move, s_rep // N, s_rep % N)
            n = count_results(self.positions, edge['to']) if edge else 0
            if best_n is None or n < best_n:
                best, best_n = [cand], n
            elif n == best_n:
                best.append(cand)
        return random.choice(best)

    def _auto_moves(self, count, choose, how):
        """手番どおりに交互に count 手、choose が選んだ点へ打つ（通常の着手と同じく記録され、
        既存の局面には合流する）。打てる場所は、空点・自殺手でない・コウでない点のうち、
        自分の石に囲まれた1点の眼（隙間）を除いたもの。打てる場所がなければパスして続け、
        パスが連続したところで（count 手に達していなくても）終了する。パスも1手に数える。"""
        played = passes_made = 0
        ended = False             # パスが連続して終局した
        self._batch, self._batch_merges = True, 0
        try:
            for _ in range(count):
                cur = self.positions[self.current_id]
                if cur.passes >= 2:            # すでにパスが連続している（終局している）
                    ended = True
                    break
                color = cur.to_move
                legal = []
                for s in range(N * N):
                    if cur.board[s] != EMPTY or s == cur.ko:
                        continue
                    ok, new_board, captured, _ = place_stone(cur.board, s // N, s % N, color)
                    if not ok or is_own_eye(cur.board, s // N, s % N, color):
                        continue                   # 自分の眼を埋める手は候補にしない
                    legal.append((s, new_board, captured))
                if not legal:                      # 打てる場所がなければパス
                    self._advance(cur, 'pass', color, None, cur.board[:])
                    played += 1
                    passes_made += 1
                    if self.positions[self.current_id].passes >= 2:
                        ended = True               # パスが連続した
                        break
                    continue
                s, new_board, captured = choose(cur, legal)
                ko = ko_point_after(new_board, s // N, s % N, captured)
                self._advance(cur, 'move', color, s, new_board, ko)
                played += 1
        finally:
            self._batch = False
        merges, self._batch_merges = self._batch_merges, 0
        self.render()
        if played == 0:
            self.toast('すでにパスが連続しています' if ended else '打てる手がありません')
            return
        msg = f'{how}{played}手打ちました'
        if passes_made:
            msg += f'（うちパス{passes_made}）'
        if ended:
            msg += '。パスが連続したので終了しました'
        elif played >= self.MAX_RANDOM_MOVES:
            msg += f'。手数の上限（{self.MAX_RANDOM_MOVES}手）に達したので止まりました'
        if merges:
            msg += f'（記録済みの局面への合流 {merges} 回）'
        self.toast(msg)

    def _prune_unreachable(self):
        """開始局面から手をたどって到達できない局面を取り除く。"""
        reachable = set()
        stack = [self.root_id]
        while stack:
            pid = stack.pop()
            if pid in reachable:
                continue
            reachable.add(pid)
            stack.extend(m['to'] for m in self.positions[pid].moves)
        for pid in list(self.positions):
            if pid not in reachable:
                del self.positions[pid]
        self.index = {p.key: pid for pid, p in self.positions.items()}

    def step_back(self):
        """↑: 一手戻る。"""
        if len(self.path) > 1:
            self.path.pop()
            self.views.pop()
            self.render()

    def step_forward(self):
        """↓: 一手進む。分岐は考えず、直近にたどった手順（line）に沿って進む。
        直近の手順の終わりでは、記録済みの次の手が1つだけならそれに進む（2つ以上なら進まない）。"""
        n = len(self.path)
        if n < len(self.line) and self.line[:n] == self.path and self.line_views[:n] == self.views:
            self.path.append(self.line[n])
            self.views.append(self.line_views[n])
            self.render()
            return
        # 直近の手順が尽きていても、記録済みの次の手が1つだけなら、その手に進む
        cur = self.positions[self.current_id]
        if len(cur.moves) == 1:
            edge = cur.moves[0]
            # 表示向き: 手の点を（局面自身の対称を使わず）いまの向きのまま見せる
            view = COMP[self.views[-1]][INV[edge.get('sym', 0)]]
            self.path.append(edge['to'])
            self.views.append(view)
            self.line, self.line_views = list(self.path), list(self.views)   # ここからが直近の手順
            self.render()

    def go_to_start(self):
        """記録は消さずに、ゼロ盤面（開始局面）へ1クリックで戻る。"""
        if len(self.path) == 1:
            return
        self.path = [self.root_id]
        self.views = [0]
        self.render()

    def _edge_between(self, a, b):
        for m in self.positions[a].moves:
            if m['to'] == b:
                return m
        return None

    def _displayed_board(self, i=-1):
        """手順の i 番目の局面の盤を、画面に出している向きで返す。"""
        return transform_board(self.positions[self.path[i]].board, self.views[i])

    def _step_point(self, i):
        """手順の i 番目の手（path[i-1]→path[i]）で変化した点（表示向きの (行, 列)）。パスなら None。"""
        edge = self._edge_between(self.path[i - 1], self.path[i])
        if edge is None or edge['kind'] == 'pass':
            return None
        before, after = self._displayed_board(i - 1), self._displayed_board(i)
        for k in range(N * N):
            if edge['kind'] == 'edit':
                if before[k] != after[k]:
                    return divmod(k, N)
            elif before[k] == EMPTY and after[k] == edge['color']:
                return divmod(k, N)
        return None

    def _last_move_point(self):
        """直前の着手で石を置いた点（表示向き）。パス・配置・消去・開始局面なら None。"""
        if len(self.path) < 2:
            return None
        edge = self._edge_between(self.path[-2], self.path[-1])
        if edge is None or edge['kind'] != 'move':
            return None
        return self._step_point(len(self.path) - 1)

    def _path_stats(self):
        """現在の手順に沿った (手数, 黒のアゲハマ, 白のアゲハマ)。
        手数・アゲハマは到達した手順で変わるため、局面ではなく手順から数える。"""
        move_no = cap_b = cap_w = 0
        for a, b in zip(self.path, self.path[1:]):
            mv = self._edge_between(a, b)
            if mv is None or mv['kind'] == 'edit':
                continue
            move_no += 1
            if mv['kind'] == 'move':
                taken = (count_stones(self.positions[a].board) + 1
                         - count_stones(self.positions[b].board))
                if mv['color'] == BLACK:
                    cap_b += taken
                else:
                    cap_w += taken
        return move_no, cap_b, cap_w

    def _count_incoming(self, pid):
        """この局面に直接つながる手の数（2以上なら別の手順からも到達できる局面）。"""
        return sum(1 for p in self.positions.values() for m in p.moves if m['to'] == pid)

    def toggle_score_mode(self):
        self.score_mode = not self.score_mode
        self._set_score_btn_text('計地を終える' if self.score_mode else '地を数える')
        self._dead_pid = None            # 次の描画で、いまの局面の死に石を自動判定する
        self.render()

    def auto_dead(self):
        """いまの局面の死に石を簡易判定し直す。"""
        if not self.score_mode:
            self.score_mode = True
            self._set_score_btn_text('計地を終える')
        cur = self.positions[self.current_id]
        self._dead, self._dead_pid = estimate_dead_stones(cur.board), cur.id
        self.render()

    def clear_dead(self):
        """死に石の指定をすべて外す（計地モードのまま）。"""
        if not self.score_mode:
            return
        self._dead, self._dead_pid = set(), self.current_id
        self.render()

    def toggle_dead_at(self, r, c):
        """表示向きの点 (r, c) の石を含む連の、死に石の指定を切り替える。"""
        cur = self.positions[self.current_id]
        s = PERM[INV[self.views[-1]]][idx(r, c)]
        if cur.board[s] == EMPTY:
            self.toast('石をクリックすると、死石の指定を切り替えます')
            return
        chain = chain_of(cur.board, s)
        self._dead = (set(self._dead) - chain) if s in self._dead else (set(self._dead) | chain)
        self._dead_pid = cur.id
        self.render()

    def _update_score(self):
        """計地モードなら、いまの局面の地を数えて表示用の結果を作る。"""
        if not self.score_mode:
            if self._score is not None:
                self._score = None
                self._set_score_text('')
            return
        cur = self.positions[self.current_id]
        if self._dead_pid != cur.id:                       # 局面が変わったら、その局面で自動判定
            self._dead, self._dead_pid = estimate_dead_stones(cur.board), cur.id
        sc = score_position(cur.board, self._dead)
        _, cap_b, cap_w = self._path_stats()
        tb = sc['terr'][BLACK] + cap_b + sc['dead'][WHITE]
        tw = sc['terr'][WHITE] + cap_w + sc['dead'][BLACK]
        sc.update(total={BLACK: tb, WHITE: tw}, captured={BLACK: cap_b, WHITE: cap_w})
        self._score = sc
        diff = tb - (tw + DEFAULT_KOMI)          # コミ（白6.5目）を加えた差
        lead = f'黒 +{_fmt_margin(diff)}' if diff > 0 else (f'白 +{_fmt_margin(-diff)}' if diff < 0 else '持碁')
        self._set_score_text((
            f"黒 {tb}（地{sc['terr'][BLACK]}＋アゲハマ{cap_b}＋死石{sc['dead'][WHITE]}）　"
            f"白 {tw}（地{sc['terr'][WHITE]}＋アゲハマ{cap_w}＋死石{sc['dead'][BLACK]}）\n"
            f"差: {lead}（コミ白{_fmt_margin(DEFAULT_KOMI)}目・目安）"))

    def _register_score_result(self, cur):
        """計地モードで数えている最中は、ダイアログを出さずに、そのときの黒・白の合計と
        コミ（白に加算、初期値の6.5目）で、いまの局面を終局として登録し、計地モードを終える。"""
        total = self._score['total']
        replaced = cur.result is not None
        note = (cur.result or {}).get('note', '')
        cur.result = make_score_result(total[BLACK], total[WHITE], DEFAULT_KOMI, note)
        self.toggle_score_mode()          # 登録したら計地モードを終える（再描画も行う）
        msg = f'終局を記録しました: {format_result_text(cur.result)}'
        if replaced:
            msg += '（以前の記録を置き換えました）'
        self.toast(msg)

    def _coord_label(self, edge, point):
        """手の表記。point は表示向きの (行, 列)（パスは None）。"""
        if edge['kind'] == 'pass' or point is None:
            return 'パス'
        pt = f"{COLS[point[1]]}{N - point[0]}"
        if edge['kind'] == 'edit':
            return ('消去 ' if edge['color'] == EMPTY else '配置 ') + pt
        return pt

    def _path_steps(self):
        """現在の手順を [(手, 到達した局面, 手の点)] で返す（先頭は (None, 開始局面, None)）。
        手の点は、打った通りの向き（表示向き）の (行, 列)。"""
        steps = [(None, self.positions[self.path[0]], None)]
        for i in range(1, len(self.path)):
            steps.append((self._edge_between(self.path[i - 1], self.path[i]),
                          self.positions[self.path[i]], self._step_point(i)))
        return steps

    def export_text(self):
        steps = self._path_steps()
        lines = []
        move_no = 0
        for edge, pos, point in steps[1:]:
            if edge['kind'] != 'edit':
                move_no += 1
            if edge['kind'] == 'edit':
                color_label = '(配置)'
            else:
                color_label = '黒' if edge['color'] == BLACK else '白'
            mv = f'{move_no}. {color_label} {self._coord_label(edge, point)}'
            if pos.comment:
                mv += f'  ※{pos.comment}'
            lines.append(mv)
        text = '\n'.join(lines) if lines else '（まだ着手がありません）'
        result_pos = next((p for _, p, _pt in reversed(steps) if p.result), None)
        if result_pos:
            text += f'\n\n結果: {format_result_text(result_pos.result)}'
        return text

    def export_sgf(self):
        steps = self._path_steps()
        result_pos = next((p for _, p, _pt in reversed(steps) if p.result), None)
        s = f'(;GM[1]FF[4]CA[UTF-8]SZ[{N}]'
        if result_pos:
            re_val = result_to_sgf(result_pos.result)
            if re_val:
                s += f'RE[{re_val}]'
        s += 'AP[go9-kifu]'
        for edge, pos, point in steps[1:]:
            if edge['kind'] == 'edit':
                continue
            tag = 'B' if edge['color'] == BLACK else 'W'
            if edge['kind'] == 'pass':
                s += f';{tag}[]'
            else:
                s += f';{tag}[{SGF_LETTERS[point[1]]}{SGF_LETTERS[point[0]]}]'
            if pos.comment:
                s += f'C[{pos.comment.replace("]", chr(92) + "]")}]'
        s += ')'
        return s

    @staticmethod
    def _read_json(path):
        try:
            with open(path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            return data if isinstance(data, dict) else None
        except (json.JSONDecodeError, OSError):
            return None

    def _load_store(self):
        """いまの路数の保存ファイルを読む。まだ無ければ、旧名のファイル、さらに以前の
        全路数まとめファイルから、この路数ぶんだけを引き継ぐ（旧いファイルは書き換えない）。"""
        path = data_file(N)
        if os.path.exists(path):
            store = self._read_json(path)
            if store is not None:
                store.setdefault('records', [])
                return store
            return {'records': []}
        old = _interim_data_file(N)
        if os.path.exists(old):
            store = self._read_json(old)
            if store is not None:
                store.setdefault('records', [])
                return store
        legacy = self._read_json(LEGACY_DATA_FILE) if os.path.exists(LEGACY_DATA_FILE) else None
        if legacy is None:
            return {'records': []}
        store = {'records': [r for r in legacy.get('records', []) if r.get('size', 9) == N]}
        auto = legacy.get('autosave', {}).get(str(N))
        if auto:
            store['autosave'] = {str(N): auto}
        return store

    def _save_store(self, store):
        # 自動保存で頻繁に書くので、途中で止まってもファイルが壊れないよう一時ファイル経由で置き換える
        path = data_file(N)
        tmp = path + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(store, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)

    def _schedule_autosave(self):
        """変更のたびに少し待ってから自動保存する（連続操作では最後の1回だけ書く）。"""
        if self._autosave_job is not None:
            self.root.after_cancel(self._autosave_job)
        self._autosave_job = self.root.after(self.AUTOSAVE_DELAY_MS, self._write_autosave)

    def _write_autosave(self):
        """現在の棋譜を、この路数の自動保存として書き込む。手動保存した棋譜の一覧とは別枠。"""
        self._autosave_job = None
        if not self.positions:
            return
        try:
            store = self._load_store()
            store.setdefault('autosave', {})[str(N)] = {
                'format': 'positions',
                'canonical': True,
                'size': N,
                'updated': time.time(),
                'root_id': self.root_id,
                'next_id': self.next_id,
                'path': list(self.path),
                'views': list(self.views),
                'line': list(self.line),
                'line_views': list(self.line_views),
                'positions': {pid: p.to_dict() for pid, p in self.positions.items()},
            }
            self._save_store(store)
        except OSError:
            if not self._autosave_warned:
                self._autosave_warned = True
                self.toast('自動保存に失敗しました')

    def load_autosave(self):
        """この路数の自動保存があれば読み込む（最後にいた局面も復元）。読み込めたら True。"""
        try:
            rec = self._load_store().get('autosave', {}).get(str(N))
            if not rec or rec.get('size', N) != N:
                return False
            g = graph_from_record(rec)
            positions, root_id = g['positions'], g['root_id']
            if root_id not in positions:
                return False
            for p in positions.values():
                if len(p.board) != N * N or any(m['to'] not in positions for m in p.moves):
                    return False
        except (KeyError, TypeError, ValueError, AttributeError, IndexError):
            return False
        self.positions = positions
        self.index = {p.key: pid for pid, p in positions.items()}
        self.root_id = root_id
        self.next_id = g['next_id']

        def route_ok(ids, views):
            return (bool(ids) and len(views) == len(ids) and ids[0] == root_id
                    and all(pid in positions for pid in ids)
                    and all(isinstance(v, int) and 0 <= v < 8 for v in views)
                    and all(self._edge_between(a, b) is not None for a, b in zip(ids, ids[1:])))

        if route_ok(g['path'], g['views']):
            self.path, self.views = g['path'], g['views']
        else:
            self.path, self.views = [root_id], [0]
        n = len(self.path)
        if (route_ok(g['line'], g['line_views']) and g['line'][:n] == self.path
                and g['line_views'][:n] == self.views):
            self.line, self.line_views = g['line'], g['line_views']
        else:
            self.line, self.line_views = list(self.path), list(self.views)
        self.render()
        return True
