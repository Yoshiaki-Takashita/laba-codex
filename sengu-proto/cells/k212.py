"""会社法 212 条 1 項 1 号（不公正な払込金額で株式を引き受けた者等の責任）を、Sengu のセルで書いたもの。

条文（e-Gov・版 417AC0000000086_20260812_508AC0000000064）：
  212 条 1 項柱書  募集株式の引受人は、次の各号に掲げる場合には、株式会社に対し、当該各号に定める額を支払う義務を負う。
  同項 1 号        取締役（指名委員会等設置会社にあっては、取締役又は執行役）と通じて著しく不公正な払込金額で
                   募集株式を引き受けた場合　当該払込金額と当該募集株式の公正な価額との差額に相当する金額

lawgraph の対応：claims の L2:a212-p1-i1（要件 R1〜R4・効果）。要件と効果は条文の文言だけから書く（判例・学説・解釈は入れない）。

文言から直すときに選んだこと（保守者の確認が要る点。セルの「直し方」の選択で、条文に書いてあることではない）：
  - 「通じて」「著しく不公正な」は、評価を外で済ませた真偽値として受け取る（このセルは評価しない）。
  - 金額は円の整数。払込金額・公正な価額は 0 以上。
  - 「差額」は、公正な価額が払込金額を上回る分（上回らなければ 0）として計算する。条文は差額の向きを書いていない。
    ここを「払込金額 − 公正な価額」の絶対値と読む余地を、このセルは閉じている（下の法則 effect_zero_when_not_below が、その選択を固定する）。
"""
from sengu import cell, law


@cell
def colluded(with_director: bool, with_executive_officer: bool, nominating_committee_company: bool) -> bool:
    """R2：取締役（指名委員会等設置会社にあっては、取締役又は執行役）と通じたか。

    >>> colluded(True, False, False)
    True
    >>> colluded(False, True, False)
    False
    >>> colluded(False, True, True)
    True
    """
    return with_director or (nominating_committee_company and with_executive_officer)


@cell
def liable_212_1_1(subscriber: bool, with_director: bool, with_executive_officer: bool,
                   nominating_committee_company: bool, grossly_unfair_price: bool, subscribed_at_that_price: bool) -> bool:
    """要件 R1〜R4 がすべてそろうか（R1 引受人・R2 通謀・R3 著しく不公正な払込金額・R4 その払込金額で引き受けた）。"""
    return subscriber and colluded(with_director, with_executive_officer, nominating_committee_company) \
        and grossly_unfair_price and subscribed_at_that_price


@cell
def diff_amount(paid_price: int, fair_value: int) -> int:
    """効果の額：払込金額と公正な価額との差額に相当する金額（公正な価額が上回る分）。

    >>> diff_amount(60, 100)
    40
    >>> diff_amount(100, 100)
    0
    >>> diff_amount(120, 100)
    0
    """
    assert paid_price >= 0 and fair_value >= 0
    return max(fair_value - paid_price, 0)


@cell
def amount_212_1_1(subscriber: bool, with_director: bool, with_executive_officer: bool,
                   nominating_committee_company: bool, grossly_unfair_price: bool, subscribed_at_that_price: bool,
                   paid_price: int, fair_value: int) -> int:
    """株式会社に対して支払う義務を負う額（要件を欠けば 0）。

    >>> amount_212_1_1(True, True, False, False, True, True, 60, 100)
    40
    >>> amount_212_1_1(True, False, True, False, True, True, 60, 100)
    0
    """
    assert paid_price >= 0 and fair_value >= 0
    if liable_212_1_1(subscriber, with_director, with_executive_officer, nominating_committee_company,
                      grossly_unfair_price, subscribed_at_that_price):
        return diff_amount(paid_price, fair_value)
    return 0


# ---------- 法則（条文の文言から言えること） ----------

@law
def director_always_counts(o: bool, n: bool) -> bool:
    """取締役と通じたなら、会社の種類によらず R2 に当たる。"""
    return colluded(True, o, n)


@law
def liable_only_if_all_four(s: bool, d: bool, o: bool, n: bool, u: bool, t: bool) -> bool:
    """責任を負うなら、R1・R3・R4 がそろい、R2 に当たる。"""
    return not liable_212_1_1(s, d, o, n, u, t) or (s and u and t and colluded(d, o, n))

@law
def no_collusion_no_duty(subscriber: bool, unfair: bool, took: bool, paid_price: int, fair_value: int) -> bool:
    """だれとも通じていなければ、額は 0（R2 を欠く）。"""
    assert paid_price >= 0 and fair_value >= 0
    return amount_212_1_1(subscriber, False, False, True, unfair, took, paid_price, fair_value) == 0 \
        and amount_212_1_1(subscriber, False, False, False, unfair, took, paid_price, fair_value) == 0


@law
def officer_counts_only_in_nominating_company(subscriber: bool, unfair: bool, took: bool, paid_price: int, fair_value: int) -> bool:
    """執行役とだけ通じた場合：指名委員会等設置会社でなければ 0（かっこ書きの範囲）。"""
    assert paid_price >= 0 and fair_value >= 0
    return amount_212_1_1(subscriber, False, True, False, unfair, took, paid_price, fair_value) == 0


@law
def each_requirement_is_necessary(d: bool, o: bool, n: bool, paid_price: int, fair_value: int) -> bool:
    """R1・R3・R4 のどれか 1 つを欠けば 0。"""
    assert paid_price >= 0 and fair_value >= 0
    return amount_212_1_1(False, d, o, n, True, True, paid_price, fair_value) == 0 \
        and amount_212_1_1(True, d, o, n, False, True, paid_price, fair_value) == 0 \
        and amount_212_1_1(True, d, o, n, True, False, paid_price, fair_value) == 0


@law
def never_exceeds_the_difference(s: bool, d: bool, o: bool, n: bool, u: bool, t: bool, paid_price: int, fair_value: int) -> bool:
    """額は 0 以上で、払込金額と公正な価額の差額（の大きさ）を超えない。"""
    assert paid_price >= 0 and fair_value >= 0
    a = amount_212_1_1(s, d, o, n, u, t, paid_price, fair_value)
    return 0 <= a <= abs(fair_value - paid_price)


@law
def effect_zero_when_not_below(paid_price: int, fair_value: int) -> bool:
    """払込金額が公正な価額以上なら、差額に相当する金額は 0（直し方の選択を固定する法則）。"""
    assert paid_price >= 0 and fair_value >= 0
    return fair_value > paid_price or diff_amount(paid_price, fair_value) == 0


@law
def effect_fills_the_gap(paid_price: int, fair_value: int) -> bool:
    """払込金額が公正な価額を下回るなら、払込金額に差額を足すと公正な価額になる。"""
    assert paid_price >= 0 and fair_value >= 0
    return fair_value <= paid_price or paid_price + diff_amount(paid_price, fair_value) == fair_value


@law
def full_requirements_give_the_effect(o: bool, n: bool, paid_price: int, fair_value: int) -> bool:
    """取締役と通じて R1〜R4 がそろえば、額は効果のセルの額と同じ。"""
    assert paid_price >= 0 and fair_value >= 0
    return amount_212_1_1(True, True, o, n, True, True, paid_price, fair_value) == diff_amount(paid_price, fair_value)


@law
def monotone_in_fair_value(s: bool, d: bool, o: bool, n: bool, u: bool, t: bool, paid_price: int, f1: int, f2: int) -> bool:
    """公正な価額が高いほど、額は減らない。"""
    assert paid_price >= 0 and 0 <= f1 <= f2
    return amount_212_1_1(s, d, o, n, u, t, paid_price, f1) <= amount_212_1_1(s, d, o, n, u, t, paid_price, f2)


@law
def antitone_in_paid_price(s: bool, d: bool, o: bool, n: bool, u: bool, t: bool, p1: int, p2: int, fair_value: int) -> bool:
    """払込金額が高いほど、額は増えない。"""
    assert 0 <= p1 <= p2 and fair_value >= 0
    return amount_212_1_1(s, d, o, n, u, t, p2, fair_value) <= amount_212_1_1(s, d, o, n, u, t, p1, fair_value)
