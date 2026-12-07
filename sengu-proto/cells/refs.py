"""参照の解決（「前項」「同条」など）を、Sengu のセルで書いたもの（lawgraph の L1・rules/l1-rules.json の rel_article・rel_paragraph・rel_item の一部）。

Sengu の文字列の定数は英数字と記号だけ（日本語の字を書けない）。だから、次の 2 つの工夫をしている。
  - 「前項」などの語は、Sengu の外（lawgraph の正規表現の層）で ASCII の札（prev_para など）に直してから渡す。
  - 漢数字の読み取り（kan_num）は、字の表（"〇一二三四五六七八九" と "十百千"）を引数で受け取る。
    だから法則が言えるのは「渡された表について」まで。表が正しいことは、Sengu の外の約束。

条の番号は「本体 × 1000 ＋ 枝番」の整数（第二百十三条の三 → 213003）。「の二の三」のような二重の枝番は扱わない。
位置は (条, 項, 号)。0 は「指定なし」。
"""
from sengu import cell, law

REL = {"prev_art": 1, "next_art": 2, "same_art": 3, "prev_para": 4, "next_para": 5, "same_para": 6,
       "prev_item": 7, "next_item": 8, "same_item": 9}


@cell
def rel_kind(tag: str) -> int:
    """札の種類の番号（知らない札は 0）。

    >>> rel_kind("prev_para")
    4
    >>> rel_kind("zenko")
    0
    """
    return REL.get(tag, 0)


@cell
def resolve_local(tag: str, cur: tuple[int, int, int], last: tuple[int, int, int], nparas: int, nitems: int) -> tuple[int, int, int, bool]:
    """前項・次項・同項・前号・次号・同号・同条を (条, 項, 号, 解決したか) に直す。前条は prev_article（次条はこの試作では書いていない）。

    cur＝いまの (条, 項, 号)、last＝直前に引いた (条, 項, 号)、nparas＝いまの条の項の数、nitems＝いまの項の号の数。

    >>> resolve_local("prev_para", (212000, 2, 0), (0, 0, 0), 2, 0)
    (212000, 1, 0, True)
    >>> resolve_local("prev_para", (212000, 1, 0), (0, 0, 0), 2, 0)
    (0, 0, 0, False)
    >>> resolve_local("same_art", (213000, 1, 0), (209000, 1, 0), 1, 0)
    (209000, 0, 0, True)
    """
    assert cur[0] >= 1 and 1 <= cur[1] <= nparas and 0 <= cur[2] <= nitems
    assert last[0] >= 0 and last[1] >= 0 and last[2] >= 0
    k = rel_kind(tag)
    if k == 3:
        if last[0] >= 1:
            return (last[0], 0, 0, True)
        return (0, 0, 0, False)
    if k == 4:
        if cur[1] >= 2:
            return (cur[0], cur[1] - 1, 0, True)
        return (0, 0, 0, False)
    if k == 5:
        if cur[1] + 1 <= nparas:
            return (cur[0], cur[1] + 1, 0, True)
        return (0, 0, 0, False)
    if k == 6:
        if last[0] >= 1 and last[1] >= 1:
            return (last[0], last[1], 0, True)
        return (0, 0, 0, False)
    if k == 7:
        if cur[2] >= 2:
            return (cur[0], cur[1], cur[2] - 1, True)
        return (0, 0, 0, False)
    if k == 8:
        if cur[2] >= 1 and cur[2] + 1 <= nitems:
            return (cur[0], cur[1], cur[2] + 1, True)
        return (0, 0, 0, False)
    if k == 9:
        if last[0] >= 1 and last[1] >= 1 and last[2] >= 1:
            return (last[0], last[1], last[2], True)
        return (0, 0, 0, False)
    return (0, 0, 0, False)


@cell
def increasing(order: list[int]) -> bool:
    """条の並びが、狭義に増えているか。"""
    if len(order) < 2:
        return True
    return order[0] < order[1] and increasing(order[1:])


@cell
def prev_article(order: list[int], cur: int) -> int:
    """前条：条の並び order の中で cur の 1 つ前（無ければ 0）。

    >>> prev_article([211000, 212000, 213000, 213002, 213003], 213002)
    213000
    >>> prev_article([211000, 212000], 211000)
    0
    """
    if len(order) < 2:
        return 0
    if order[1] == cur:
        return order[0]
    return prev_article(order[1:], cur)


@cell
def index_of(ch: str, table: str) -> int:
    """1 文字 ch が表 table の何番目か（無ければ -1）。

    >>> index_of("3", "0123456789")
    3
    >>> index_of("x", "0123456789")
    -1
    """
    assert len(ch) == 1
    if len(table) == 0:
        return -1
    if table[0] == ch:
        return 0
    i = index_of(ch, table[1:])
    if i < 0:
        return -1
    return i + 1


@cell
def kan_num(s: str, digits: str, units: str, total: int, pending: int) -> int:
    """漢数字（千まで）を整数に。digits＝"〇一二三四五六七八九"、units＝"十百千" を渡す。読めない字があれば -1。

    呼ぶときは total = 0, pending = 0。ASCII の代わりの表で試せる（digits="0123456789", units="abc"）：
    >>> kan_num("2b1a3", "0123456789", "abc", 0, 0)
    213
    >>> kan_num("a", "0123456789", "abc", 0, 0)
    10
    >>> kan_num("2x", "0123456789", "abc", 0, 0)
    -1
    """
    assert len(digits) == 10 and len(units) == 3 and total >= 0 and 0 <= pending <= 9
    if len(s) == 0:
        return total + pending
    d = index_of(s[0], digits)
    if d >= 0:
        return kan_num(s[1:], digits, units, total, d)
    u = index_of(s[0], units)
    if u == 0:
        return kan_num(s[1:], digits, units, total + max(pending, 1) * 10, 0)
    if u == 1:
        return kan_num(s[1:], digits, units, total + max(pending, 1) * 100, 0)
    if u == 2:
        return kan_num(s[1:], digits, units, total + max(pending, 1) * 1000, 0)
    return -1


# ---------- 法則 ----------

@law
def resolved_numbers_are_positive(tag: str, cur: tuple[int, int, int], last: tuple[int, int, int], nparas: int, nitems: int) -> bool:
    """解決したなら、条は正の整数・項と号は 0 以上（0＝指定なし）。"""
    assert cur[0] >= 1 and 1 <= cur[1] <= nparas and 0 <= cur[2] <= nitems
    assert last[0] >= 0 and last[1] >= 0 and last[2] >= 0
    r = resolve_local(tag, cur, last, nparas, nitems)
    return not r[3] or (r[0] >= 1 and r[1] >= 0 and r[2] >= 0)


@law
def prev_para_is_smaller(cur: tuple[int, int, int], last: tuple[int, int, int], nparas: int, nitems: int) -> bool:
    """「前項」は、同じ条の、いまの項より小さい項（1 以上）。1 項の中の「前項」は解決しない。"""
    assert cur[0] >= 1 and 1 <= cur[1] <= nparas and 0 <= cur[2] <= nitems
    assert last[0] >= 0 and last[1] >= 0 and last[2] >= 0
    r = resolve_local("prev_para", cur, last, nparas, nitems)
    return (r[3] and r[0] == cur[0] and 1 <= r[1] < cur[1]) or (not r[3] and cur[1] == 1)


@law
def next_para_stays_inside(cur: tuple[int, int, int], last: tuple[int, int, int], nparas: int, nitems: int) -> bool:
    """「次項」は、いまの項より大きく、項の数を超えない。"""
    assert cur[0] >= 1 and 1 <= cur[1] <= nparas and 0 <= cur[2] <= nitems
    assert last[0] >= 0 and last[1] >= 0 and last[2] >= 0
    r = resolve_local("next_para", cur, last, nparas, nitems)
    return not r[3] or (r[0] == cur[0] and cur[1] < r[1] <= nparas)


@law
def same_art_is_the_last_article(cur: tuple[int, int, int], last: tuple[int, int, int], nparas: int, nitems: int) -> bool:
    """「同条」は、直前に引いた条（引いていなければ解決しない）。"""
    assert cur[0] >= 1 and 1 <= cur[1] <= nparas and 0 <= cur[2] <= nitems
    assert last[0] >= 0 and last[1] >= 0 and last[2] >= 0
    r = resolve_local("same_art", cur, last, nparas, nitems)
    return (r[3] and r[0] == last[0]) or (not r[3] and last[0] == 0)


@law
def unknown_tag_never_resolves(tag: str, cur: tuple[int, int, int], last: tuple[int, int, int], nparas: int, nitems: int) -> bool:
    """知らない札は、決して解決しない（推測で埋めない）。"""
    assert cur[0] >= 1 and 1 <= cur[1] <= nparas and 0 <= cur[2] <= nitems
    assert last[0] >= 0 and last[1] >= 0 and last[2] >= 0
    return rel_kind(tag) != 0 or not resolve_local(tag, cur, last, nparas, nitems)[3]


@law
def prev_article_is_earlier(order: list[int], cur: int) -> bool:
    """「前条」は、並びが増えているなら、いまの条より小さい（無ければ 0）。"""
    assert increasing(order)
    p = prev_article(order, cur)
    return p == 0 or p < cur or not (cur in order)


@law
def index_in_range(ch: str, table: str) -> bool:
    """表の中の位置か、-1（無い）。"""
    assert len(ch) == 1
    return -1 <= index_of(ch, table) < len(table)


@law
def index_points_at_ch(ch: str, table: str) -> bool:
    """見つけた位置には、その字がある。"""
    assert len(ch) == 1
    i = index_of(ch, table)
    if len(table) == 0:
        return i == -1
    return i < 0 or table[i] == ch


@law
def kan_num_is_never_below_minus_one(s: str, digits: str, units: str, total: int, pending: int) -> bool:
    """読み取りの結果は -1（読めない）か 0 以上（補題：index_in_range）。"""
    assert len(digits) == 10 and len(units) == 3 and total >= 0 and 0 <= pending <= 9
    if len(s) == 0:
        return kan_num(s, digits, units, total, pending) >= -1
    return index_in_range(s[0], digits) and kan_num(s, digits, units, total, pending) >= -1
