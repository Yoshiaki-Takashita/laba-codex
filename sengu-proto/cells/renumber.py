"""改正で条・項の番号が動くときの、参照の補正を、Sengu のセルで書いたもの（整数の写像）。

条の番号は「本体 × 1000 ＋ 枝番」の整数（第二百十三条の三 → 213003）。
  - 繰り下げ（at 条の後ろに k 条を入れ、at より後の条を k ずつ繰り下げる）：shift_insert
  - 削る（at 条を削り、後ろを 1 つずつ繰り上げる）：shift_delete（削った条への参照は 0＝行き先なし）
  - 枝番で入れる（第二百十三条の二を入れる）ときは、ほかの番号は動かない（写像は恒等。セルは要らない）
参照 (条, 項, 号) の補正は shift_ref（条の繰り下げ）と shift_para（ある条の中の項の繰り下げ）。

これは「改正法の改め文をどう読むか」を書いたものではない。改め文から (at, k) を取り出すのは Sengu の外の仕事。
"""
from sengu import cell, law


@cell
def shift_insert(n: int, at: int, k: int) -> int:
    """at 条より後ろの条を k 条ずつ繰り下げる（枝番は保つ）。

    >>> shift_insert(213000, 212000, 1)
    214000
    >>> shift_insert(213003, 212000, 2)
    215003
    >>> shift_insert(212000, 212000, 1)
    212000
    """
    assert n >= 1000 and at >= 0 and k >= 0
    if n // 1000 > at // 1000:
        return n + k * 1000
    return n


@cell
def shift_delete(n: int, at: int) -> int:
    """at 条（枝番なし）を削り、後ろを 1 条ずつ繰り上げる。削った条（その枝番の条を含む）は 0。

    >>> shift_delete(214000, 213000)
    213000
    >>> shift_delete(213002, 213000)
    0
    """
    assert n >= 1000 and at >= 1000 and at % 1000 == 0
    if n // 1000 == at // 1000:
        return 0
    if n // 1000 > at // 1000:
        return n - 1000
    return n


@cell
def shift_ref(ref: tuple[int, int, int], at: int, k: int) -> tuple[int, int, int]:
    """参照 (条, 項, 号) の条を、繰り下げに合わせて直す（項と号はそのまま）。"""
    assert ref[0] >= 1000 and ref[1] >= 0 and ref[2] >= 0 and at >= 0 and k >= 0
    return (shift_insert(ref[0], at, k), ref[1], ref[2])


@cell
def shift_para(ref: tuple[int, int, int], art: int, at: int, k: int) -> tuple[int, int, int]:
    """条 art の中で、at 項より後ろの項を k 項ずつ繰り下げる（ほかの条への参照は動かさない）。"""
    assert ref[0] >= 1000 and ref[1] >= 0 and ref[2] >= 0 and art >= 1000 and at >= 0 and k >= 0
    if ref[0] == art and ref[1] > at:
        return (ref[0], ref[1] + k, ref[2])
    return ref


@cell
def ref_before(a: tuple[int, int, int], b: tuple[int, int, int]) -> bool:
    """参照の並び（条 → 項 → 号の辞書順）で a が b より前か。"""
    return a[0] < b[0] or (a[0] == b[0] and (a[1] < b[1] or (a[1] == b[1] and a[2] < b[2])))


# ---------- 法則 ----------

@law
def insert_keeps_order(a: int, b: int, at: int, k: int) -> bool:
    """繰り下げは、条の順序を保つ（a < b なら、直した後も a < b）。"""
    assert 1000 <= a < b and at >= 0 and k >= 0
    return shift_insert(a, at, k) < shift_insert(b, at, k)


@law
def insert_keeps_branch(n: int, at: int, k: int) -> bool:
    """繰り下げは、枝番を変えない。"""
    assert n >= 1000 and at >= 0 and k >= 0
    return shift_insert(n, at, k) % 1000 == n % 1000


@law
def insert_leaves_the_front(n: int, at: int, k: int) -> bool:
    """at 条以前の条は動かない。"""
    assert n >= 1000 and at >= 0 and k >= 0
    return n // 1000 > at // 1000 or shift_insert(n, at, k) == n


@law
def insert_never_lands_in_the_gap(n: int, at: int, k: int) -> bool:
    """繰り下げた条が、新しく入れた条（at+1〜at+k）の番号と重ならない。"""
    assert n >= 1000 and at >= 0 and at % 1000 == 0 and k >= 0
    m = shift_insert(n, at, k) // 1000
    return m <= at // 1000 or m > at // 1000 + k


@law
def delete_keeps_order_of_survivors(a: int, b: int, at: int) -> bool:
    """削った後も、残った条の順序は保たれる。"""
    assert 1000 <= a < b and at >= 1000 and at % 1000 == 0
    x, y = shift_delete(a, at), shift_delete(b, at)
    return x == 0 or y == 0 or x < y


@law
def delete_undoes_insert(n: int, at: int) -> bool:
    """at 条の後ろに 1 条を入れてから、その入れた条を削ると、元の番号に戻る。"""
    assert n >= 1000 and at >= 1000 and at % 1000 == 0
    return shift_delete(shift_insert(n, at, 1), at + 1000) == n


@law
def shift_ref_keeps_order(a: tuple[int, int, int], b: tuple[int, int, int], at: int, k: int) -> bool:
    """参照の並びは、条の繰り下げの後も保たれる。"""
    assert a[0] >= 1000 and a[1] >= 0 and a[2] >= 0 and b[0] >= 1000 and b[1] >= 0 and b[2] >= 0 and at >= 0 and k >= 0
    return not ref_before(a, b) or ref_before(shift_ref(a, at, k), shift_ref(b, at, k))


@law
def shift_para_keeps_order(a: tuple[int, int, int], b: tuple[int, int, int], art: int, at: int, k: int) -> bool:
    """参照の並びは、項の繰り下げの後も保たれる。"""
    assert a[0] >= 1000 and a[1] >= 0 and a[2] >= 0 and b[0] >= 1000 and b[1] >= 0 and b[2] >= 0
    assert art >= 1000 and at >= 0 and k >= 0
    return not ref_before(a, b) or ref_before(shift_para(a, art, at, k), shift_para(b, art, at, k))
