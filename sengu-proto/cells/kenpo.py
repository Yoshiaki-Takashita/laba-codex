"""日本国憲法の議決の数の定め（56 条 2 項・59 条 1 項と 2 項・96 条 1 項）を、Sengu のセルで書いたもの。

条文（e-Gov・版 321CONSTITUTION_19470503_000000000000000。lawgraph の data/out/kenpo/l0.json と同じ文）：
  56 条 2 項  両議院の議事は、この憲法に特別の定のある場合を除いては、出席議員の過半数でこれを決し、
              可否同数のときは、議長の決するところによる。
  59 条 1 項  法律案は、この憲法に特別の定のある場合を除いては、両議院で可決したとき法律となる。
  59 条 2 項  衆議院で可決し、参議院でこれと異なつた議決をした法律案は、衆議院で出席議員の三分の二以上の多数で
              再び可決したときは、法律となる。
  96 条 1 項  この憲法の改正は、各議院の総議員の三分の二以上の賛成で、国会が、これを発議し、国民に提案してその承認を
              経なければならない。この承認には、特別の国民投票又は国会の定める選挙の際行はれる投票において、
              その過半数の賛成を必要とする。

要件と効果は条文の文言だけから書く（判例・学説・解釈・国会法などの法律は入れない）。

文言から直すときに選んだこと（保守者の確認が要る点。条文に書いてあることではない）：
  - 「過半数」は「半分を超える」（2 × 賛成 > 母数）。「三分の二以上」は 3 × 賛成 ≥ 2 × 母数。
  - 56 条 2 項の「出席議員の過半数」の母数は出席議員の数そのもの（賛成・反対・棄権の数え方は条文に無い）。
    ここでは、出席議員を「賛成」「それ以外」に分けて、賛成と出席の数だけを受け取る。可否同数は「賛成 × 2 ＝ 出席」とした。
  - 96 条 1 項後段の「その過半数」の母数（投票総数か有効投票か、賛成と反対の和か）は文言からは決まらない。
    このセルは母数を引数（denominator）で受け取り、何を母数にするかは外の約束にした（法律〔国民投票法〕の定めは入れない）。
  - 56 条 1 項（総議員の三分の一以上の出席＝定足数）は、59 条 2 項の再可決の前提として、出席の数の検査に入れた。
  - 「この憲法に特別の定のある場合を除いては」は、このセルでは「特則の有無」の真偽値で受け取る（どの条が特則かは lawgraph の L1：
    56 条 2 項・59 条 1 項の scope「この憲法」の辺）。
"""
from sengu import cell, law


@cell
def majority(yes: int, base: int) -> bool:
    """過半数：yes が base の半分を超える。

    >>> majority(3, 5)
    True
    >>> majority(2, 4)
    False
    """
    assert 0 <= yes <= base
    return 2 * yes > base


@cell
def two_thirds(yes: int, base: int) -> bool:
    """三分の二以上。

    >>> two_thirds(2, 3)
    True
    >>> two_thirds(5, 8)
    False
    """
    assert 0 <= yes <= base
    return 3 * yes >= 2 * base


@cell
def quorum_56_1(present: int, total_members: int) -> bool:
    """56 条 1 項：総議員の三分の一以上の出席。

    >>> quorum_56_1(155, 465)
    True
    >>> quorum_56_1(154, 465)
    False
    """
    assert 0 <= present <= total_members
    return 3 * present >= total_members


@cell
def decided_56_2(yes: int, present: int, chair_says_yes: bool) -> bool:
    """56 条 2 項（特則の無い場合）：出席議員の過半数で可決。可否同数のときは議長が決める。

    >>> decided_56_2(3, 5, False)
    True
    >>> decided_56_2(2, 4, True)
    True
    >>> decided_56_2(2, 4, False)
    False
    """
    assert 0 <= yes <= present
    if 2 * yes == present:
        return chair_says_yes
    return majority(yes, present)


@cell
def becomes_law_59(passed_lower: bool, passed_upper: bool, re_yes: int, re_present: int, lower_total: int, special_rule: bool) -> bool:
    """59 条 1 項・2 項：法律案が法律となるか。

    special_rule＝この憲法に特別の定のある場合（このセルは扱わず False を返す。外で特則の条を当てる）。
    re_yes・re_present＝衆議院の再可決の賛成と出席（再可決しないときは 0, 0）。

    >>> becomes_law_59(True, True, 0, 0, 465, False)
    True
    >>> becomes_law_59(True, False, 310, 465, 465, False)
    True
    >>> becomes_law_59(True, False, 309, 465, 465, False)
    False
    """
    assert 0 <= re_yes <= re_present <= lower_total
    if special_rule:
        return False
    if passed_lower and passed_upper:
        return True
    return passed_lower and (not passed_upper) and quorum_56_1(re_present, lower_total) and re_present > 0 \
        and two_thirds(re_yes, re_present)


@cell
def amendment_96(lower_yes: int, lower_total: int, upper_yes: int, upper_total: int, vote_yes: int, denominator: int) -> bool:
    """96 条 1 項：憲法の改正が承認まで至るか（各議院の総議員の三分の二以上の賛成で発議し、投票でその過半数の賛成）。

    denominator＝国民の投票の「その過半数」の母数（何を数えるかは外の約束。上の説明文）。

    >>> amendment_96(310, 465, 166, 248, 51, 100)
    True
    >>> amendment_96(309, 465, 166, 248, 51, 100)
    False
    >>> amendment_96(310, 465, 166, 248, 50, 100)
    False
    """
    assert 0 <= lower_yes <= lower_total and 0 <= upper_yes <= upper_total and 0 <= vote_yes <= denominator
    return two_thirds(lower_yes, lower_total) and two_thirds(upper_yes, upper_total) and majority(vote_yes, denominator)


# ---------- 法則（条文の文言から言えること） ----------

@law
def two_thirds_implies_majority(yes: int, base: int) -> bool:
    """母数が 1 以上なら、三分の二以上は過半数でもある。"""
    assert 0 <= yes <= base and base >= 1
    return not two_thirds(yes, base) or majority(yes, base)


@law
def tie_goes_to_chair(half: int, chair: bool) -> bool:
    """可否同数（賛成 × 2 ＝ 出席）のときは、結果は議長の決めたとおり。"""
    assert half >= 0
    return decided_56_2(half, 2 * half, chair) == chair


@law
def clear_majority_ignores_chair(yes: int, present: int) -> bool:
    """可否同数でなければ、議長の意向で結果は変わらない。"""
    assert 0 <= yes <= present and 2 * yes != present
    return decided_56_2(yes, present, True) == decided_56_2(yes, present, False)


@law
def both_houses_suffice(re_yes: int, re_present: int, lower_total: int) -> bool:
    """両議院で可決すれば（特則なし）、再可決の数によらず法律となる（59 条 1 項）。"""
    assert 0 <= re_yes <= re_present <= lower_total
    return becomes_law_59(True, True, re_yes, re_present, lower_total, False)


@law
def lower_house_first(passed_upper: bool, re_yes: int, re_present: int, lower_total: int) -> bool:
    """衆議院で可決していなければ、法律とならない（59 条 1 項・2 項のどちらにも当たらない）。"""
    assert 0 <= re_yes <= re_present <= lower_total
    return not becomes_law_59(False, passed_upper, re_yes, re_present, lower_total, False)


@law
def override_needs_two_thirds(re_yes: int, re_present: int, lower_total: int) -> bool:
    """参議院が異なる議決をしたとき、法律となるなら、再可決は出席の三分の二以上で、定足数もある。"""
    assert 0 <= re_yes <= re_present <= lower_total
    return not becomes_law_59(True, False, re_yes, re_present, lower_total, False) \
        or (two_thirds(re_yes, re_present) and quorum_56_1(re_present, lower_total))


@law
def amendment_needs_each_house(lower_yes: int, lower_total: int, upper_yes: int, upper_total: int, vote_yes: int, denominator: int) -> bool:
    """改正が承認まで至るなら、各議院でそれぞれ総議員の三分の二以上、かつ投票で過半数。"""
    assert 0 <= lower_yes <= lower_total and 0 <= upper_yes <= upper_total and 0 <= vote_yes <= denominator
    return not amendment_96(lower_yes, lower_total, upper_yes, upper_total, vote_yes, denominator) \
        or (3 * lower_yes >= 2 * lower_total and 3 * upper_yes >= 2 * upper_total and 2 * vote_yes > denominator)


@law
def amendment_monotone_in_votes(lower_yes: int, lower_total: int, upper_yes: int, upper_total: int, v1: int, v2: int, denominator: int) -> bool:
    """国民の賛成が増えて、承認が失われることはない。"""
    assert 0 <= lower_yes <= lower_total and 0 <= upper_yes <= upper_total and 0 <= v1 <= v2 <= denominator
    return not amendment_96(lower_yes, lower_total, upper_yes, upper_total, v1, denominator) \
        or amendment_96(lower_yes, lower_total, upper_yes, upper_total, v2, denominator)
