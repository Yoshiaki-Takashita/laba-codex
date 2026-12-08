# -*- coding: utf-8 -*-
"""lawgraph の共通部品（依存なし・Python 3.9 以上）。

- 漢数字 → 数（「二百十三条の三」→ "213_3"）
- ID の組み立て（e-Gov の法令 ID ＋ 条・項・号。設計は docs/lawgraph/LAWGRAPH-DESIGN-2026-12.md の 4 章）
- 条文の文の中の参照（「第百九十九条第一項第二号」「前項」「同条」「民法第九十三条第一項ただし書」…）を
  文脈（いまの条・項・号、直前の参照）で解決する小さな解析器

決まり：推測で埋めない。解決できない参照は status="unresolved" のまま返し、検査（check.py）で落とす。
"""
import json
import re

KNUM = {'〇': 0, '零': 0, '一': 1, '二': 2, '三': 3, '四': 4, '五': 5, '六': 6, '七': 7, '八': 8, '九': 9}
KUNIT = {'十': 10, '百': 100, '千': 1000}
KCH = '〇零一二三四五六七八九十百千'
NUM = '[' + KCH + ']+'
IROHA = 'イロハニホヘトチリヌルヲワカヨタレソツネナラムウヰノオクヤマケフコエテアサキユメミシヱヒモセス'


def kanji_to_int(s: str) -> 'int | None':
    """「二百十三」→ 213。「千五十」→ 1050。算用数字もそのまま受ける。"""
    if s is None or s == '':
        return None
    if re.fullmatch(r'[0-9]+', s):
        return int(s)
    total, cur = 0, 0
    for ch in s:
        if ch in KNUM:
            cur = KNUM[ch]
        elif ch in KUNIT:
            total += (cur or 1) * KUNIT[ch]
            cur = 0
        else:
            return None
    return total + cur


def num_with_no(main: str, subs: list) -> str:
    """("二百十三", ["三"]) → "213_3"。"""
    parts = [str(kanji_to_int(main))] + [str(kanji_to_int(x)) for x in subs if x]
    return '_'.join(parts)


# ---------------- ID ----------------
def law_id(law: str) -> str:
    return 'jplaw:' + law


def art_id(law: str, art: str) -> str:
    return 'jplaw:%s/a%s' % (law, art)


def para_id(law: str, art: str, p: int) -> str:
    return '%s/p%s' % (art_id(law, art), p)


def item_id(law: str, art: str, p: int, i: str) -> str:
    return '%s/i%s' % (para_id(law, art, p), i)


def node_id(law: str, art: 'str | None' = None, p: 'int | None' = None, i: 'str | None' = None, sub: 'list | None' = None, part: 'str | None' = None) -> str:
    s = 'jplaw:' + law
    if art is not None:
        s += '/a' + str(art)
    if p is not None:
        s += '/p' + str(p)
    if i is not None:
        s += '/i' + str(i)
    if sub:
        s += '/' + '/'.join(sub)
    if part:
        s += '#' + part
    return s


def split_id(nid: str) -> 'dict | None':
    """ID を (law, art, p, i, part) に分ける（部分は None）。"""
    m = re.fullmatch(r'jplaw:([0-9A-Z]+)(?:/a([0-9_]+))?(?:/p([0-9]+))?(?:/i([0-9_]+))?((?:/su[0-9]\.[0-9]+)*)(?:#(\w+))?', nid)
    if not m:
        return None
    return {'law': m.group(1), 'art': m.group(2), 'p': m.group(3), 'i': m.group(4), 'part': m.group(6)}


def art_key(a: str) -> tuple:
    """条番号 "213_3" の並べ順の鍵。"""
    return tuple(int(x) for x in str(a).split('_'))


# ---------------- 参照の解析 ----------------
# 法令名＋（法令番号）は呼び出し側から辞書で渡す（例 {'民法': '129AC0000000089'}）


def load_rules(path: str, overlays: 'tuple | list' = ()) -> dict:
    """規則の表（rules/l1-rules.json）を読む。overlays（法令ごとの追加の表。例 rules/l1-rules.kenpo.json）があれば重ねる。
    重ね方（基の表のファイルは変えない。追加の表にある欄だけ効く）：
      fragments・part_words・scope_words・law_names・delegation_authorities・named_delegation → 辞書を足す（同じ鍵は上書き）
      ref_patterns_replace → 同じ id の型を置き換える（無い id は末尾に足す）
      relation_rules_prepend → relation_rules の先頭に足す（基の規則より先に当てる）
      それ以外の欄（concept_terms など）→ そのまま足す"""
    with open(path, encoding='utf-8') as f:
        rules = json.load(f)
    for op in overlays:
        with open(op, encoding='utf-8') as f:
            ov = json.load(f)
        for k, v in ov.items():
            if k in ('schema', 'note'):
                continue
            if k in ('fragments', 'part_words', 'scope_words', 'law_names', 'delegation_authorities', 'named_delegation'):
                rules[k] = dict(rules.get(k, {}), **v)
            elif k == 'ref_patterns_replace':
                pats = list(rules['ref_patterns'])
                for p in v:
                    ids = [x['id'] for x in pats]
                    if p['id'] in ids:
                        pats[ids.index(p['id'])] = p
                    else:
                        pats.append(p)
                rules['ref_patterns'] = pats
            elif k == 'relation_rules_prepend':
                rules['relation_rules'] = list(v) + list(rules['relation_rules'])
            else:
                rules[k] = v
    return rules


def compile_patterns(rules: dict, law_names: list) -> list:
    """規則の表の ref_patterns を、断片（fragments）を埋めてから正規表現にする。並びは表のとおり。"""
    fr = dict(rules['fragments'])
    names = sorted(law_names, key=len, reverse=True)
    fr['LAWALT'] = '|'.join(re.escape(n) for n in names) if names else '(?!x)x'
    fr['ITEM'] = fr['ITEM'] + '(?P<sub>[' + IROHA + '](?![' + IROHA + 'ー]))?'

    def fill(t: str) -> str:
        for _ in range(4):  # 断片の中の断片（{NUM} など）
            for k, v in fr.items():
                t = t.replace('{' + k + '}', v)
        return t
    return [re.compile(fill(p['pattern'])) for p in rules['ref_patterns']]


def _scan(rxs: list, text: str):
    """複数の型を左から順に当てる。同じ位置なら長いほう、同じ長さなら表の先のほう。重なりは取らない。"""
    pos = 0
    while pos < len(text):
        best = None
        for k, rx in enumerate(rxs):
            m = rx.search(text, pos)
            if m and m.end() > m.start():
                key = (m.start(), -(m.end() - m.start()), k)
                if best is None or key < best[0]:
                    best = (key, m)
        if best is None:
            return
        yield best[1]
        pos = best[1].end()


def quoted_spans(text: str) -> list:
    """「」の範囲（入れ子を数える）。参照の解析ではこの中を飛ばす（読み替えの文言は条文の参照ではない）。"""
    spans, depth, start = [], 0, None
    for i, ch in enumerate(text):
        if ch == '「':
            if depth == 0:
                start = i
            depth += 1
        elif ch == '」' and depth > 0:
            depth -= 1
            if depth == 0:
                spans.append((start, i + 1))
    return spans


def paren_spans(text: str) -> list:
    """かっこ書き（）の範囲と深さ。"""
    out, stack = [], []
    for i, ch in enumerate(text):
        if ch == '（':
            stack.append(i)
        elif ch == '）' and stack:
            s = stack.pop()
            out.append({'start': s, 'end': i + 1, 'depth': len(stack) + 1})
    return sorted(out, key=lambda x: (x['start'], x['end']))


class Ctx:
    """いまの位置と、直前の参照（同条・同項・同号・同法の解決に使う）。"""

    def __init__(self, law: str, art: str, para: 'int | None' = None, item: 'str | None' = None) -> None:
        self.law, self.art, self.para, self.item = law, art, para, item
        self.last = None        # 直前の参照 {'law','art','para','item'}
        self.last_law = None    # 直前の他法令
        self.last_art = None    # 直前に「条」の字で引いた条（同条はこれを指す。「第一項各号」のような項だけの参照は数えない）

    def remember(self, t: dict, surface: str = '') -> None:
        self.last = dict(t)
        if '条' in surface and t.get('art'):
            self.last_art = dict(t)
        if t.get('law') and t['law'] != self.law:
            self.last_law = t['law']


def parse_refs(text: str, ctx: 'Ctx', law_names: dict, struct: dict, order: dict, rules: dict) -> list:
    """文 text の参照を左から順に返す。
    law_names: {法令名: 法令ID}（'法' は本法を指す ― 施行規則などの側で使う）
    struct: {法令ID: {条: [[号の番号...], ただし書の有無] の並び}}（存在の確認に使う）
    order: {法令ID: [条番号の並び]}（前条・次条に使う）
    返す要素：{start,end,surface,kind,targets:[{law,art,para,item,part}],status,method,confidence}
    """
    rxs = compile_patterns(rules, list(law_names.keys()))
    CONJ = re.compile(rules['conjunction'])
    PARTS = rules['part_words']
    q = quoted_spans(text)
    inq = lambda pos: any(a <= pos < b for a, b in q)
    out = []
    prev_end, prev_t = None, None
    last_each = None  # 同じ文で直前に「各号」で引いた項（当該各号の解決に使う）
    for m in _scan(rxs, text):
        if inq(m.start()):
            continue
        g = m.groupdict()
        gap = text[prev_end:m.start()] if prev_end is not None else None
        enum_inherit = prev_t is not None and gap is not None and (CONJ.match(gap) or gap == '')
        is_range_end = prev_t is not None and gap == rules['range_words']['from']
        r = {'start': m.start(), 'end': m.end(), 'surface': m.group(0), 'targets': [], 'status': 'resolved',
             'method': '', 'confidence': 'certain'}
        part = g.get('part')
        part = PARTS.get(part) if part else None
        t = None
        if g.get('lawname') is not None:
            nm = g['lawname']
            if nm == '同法':
                lw = ctx.last_law
                r['method'] = '同法＝直前の他法令'
                if not lw:
                    r['status'] = 'unresolved'
            else:
                lw = law_names[nm]
                r['method'] = '法令名'
            t = {'law': lw, 'art': num_with_no(g['art'], (g['artno'] or '').split('の')[1:]),
                 'para': kanji_to_int(g['para']) if g['para'] else None,
                 'item': num_with_no(g['item'], (g['itemno'] or '').split('の')[1:]) if g['item'] else None}
            r['kind'] = 'external' if lw != ctx.law else 'absolute'
        elif g.get('art') is not None:
            lw = ctx.law
            if enum_inherit or is_range_end:
                lw = prev_t['law']  # 「民法第九十三条…及び第九十四条」の第九十四条は民法
                if lw != ctx.law:
                    r['method'] = '列挙の中で直前の法令を引き継ぐ'
            t = {'law': lw, 'art': num_with_no(g['art'], (g['artno'] or '').split('の')[1:]),
                 'para': kanji_to_int(g['para']) if g['para'] else None,
                 'item': num_with_no(g['item'], (g['itemno'] or '').split('の')[1:]) if g['item'] else None}
            r['kind'] = 'external' if lw != ctx.law else 'absolute'
            r['method'] = r['method'] or '条番号'
        elif g.get('relart'):
            ra = g['relart']
            arts = order.get(ctx.law, [])
            if ra == '同条':
                a = ctx.last_art['art'] if ctx.last_art else None
                lw = ctx.last_art['law'] if ctx.last_art else ctx.law
                r['method'] = '同条＝直前に「条」で引いた条'
            else:
                k = arts.index(ctx.art) if ctx.art in arts else -1
                j = k - 1 if ra == '前条' else k + 1
                a = arts[j] if 0 <= j < len(arts) and k >= 0 else None
                lw = ctx.law
                r['method'] = ra + '＝条の並びで隣'
            if a is None:
                r['status'] = 'unresolved'
            t = {'law': lw, 'art': a, 'para': kanji_to_int(g['para']) if g['para'] else None,
                 'item': num_with_no(g['item'], (g['itemno'] or '').split('の')[1:]) if g['item'] else None}
            r['kind'] = 'relative'
            # 隣が枝番の条（あとから挿入された条）のとき：挿入の際に「前条・次条」が直されなかった可能性がある。
            # 枝番を飛ばした隣を別の候補に持ち、確度を下げて人の確認に回す（rules の branch_number_neighbor）
            if ra in ('前条', '次条') and a and '_' in a and not ('_' in str(ctx.art) and str(ctx.art).split('_')[0] == a.split('_')[0]):
                k = arts.index(ctx.art)
                step = -1 if ra == '前条' else 1
                j = k + step
                while 0 <= j < len(arts) and '_' in arts[j]:
                    j += step
                if 0 <= j < len(arts):
                    r['alt_targets'] = [dict(t, art=arts[j])]
                    r['confidence'] = 'heuristic'
                    r['method'] += '・隣が枝番の条なので、枝番を飛ばした条を別の候補に（人の確認）'
        elif g.get('relpara'):
            rp = g['relpara']
            if rp == '同項':
                if ctx.last and ctx.last.get('para'):
                    t = {'law': ctx.last['law'], 'art': ctx.last['art'], 'para': ctx.last['para']}
                    r['method'] = '同項＝直前の参照の項'
                else:
                    t = {'law': ctx.law, 'art': ctx.art, 'para': None}
                    r['status'] = 'unresolved'
            else:
                p = ctx.para - 1 if rp == '前項' else ctx.para + 1
                t = {'law': ctx.law, 'art': ctx.art, 'para': p}
                r['method'] = rp + '＝項の並びで隣'
            t['item'] = num_with_no(g['item'], (g['itemno'] or '').split('の')[1:]) if g.get('item') else None
            r['kind'] = 'relative'
        elif g.get('multi'):
            mu = g['multi']
            r['kind'] = 'relative'
            if g.get('nart'):
                arts = order.get(ctx.law, [])
                k = arts.index(ctx.art) if ctx.art in arts else -1
                n = kanji_to_int(g['nart'])
                r['targets'] = [{'law': ctx.law, 'art': a, 'para': None, 'item': None} for a in arts[max(0, k - n):k]] if k >= n else []
            elif mu == '前各項':
                r['targets'] = [{'law': ctx.law, 'art': ctx.art, 'para': p, 'item': None} for p in range(1, ctx.para)]
            elif g.get('npara'):
                n = kanji_to_int(g['npara'])
                r['targets'] = [{'law': ctx.law, 'art': ctx.art, 'para': p, 'item': None} for p in range(ctx.para - n, ctx.para)]
            elif mu == '前各号' or g.get('nitem'):
                cur = ctx.item
                if cur is None:
                    r['status'] = 'unresolved'
                    r['method'] = '前各号を項の文で使っている（どの号の前かが決まらない）'
                else:
                    ci = int(str(cur).split('_')[0])
                    lo = 1 if mu == '前各号' else ci - kanji_to_int(g['nitem'])
                    r['targets'] = [{'law': ctx.law, 'art': ctx.art, 'para': ctx.para, 'item': str(i)} for i in range(lo, ci)]
            r['method'] = r['method'] or mu + '＝範囲に展開'
            if r['status'] == 'resolved' and not r['targets']:
                r['status'] = 'unresolved'
            for x in r['targets']:
                x['part'] = None
            out.append(r)
            if r['targets']:
                ctx.remember(r['targets'][-1], r['surface'])
            prev_end, prev_t = m.end(), (r['targets'][-1] if r['targets'] else None)
            continue
        elif g.get('relitem'):
            ri = g['relitem']
            r['kind'] = 'relative'
            if ri == '同号':
                if ctx.last and ctx.last.get('item'):
                    t = dict(ctx.last)
                    r['method'] = '同号＝直前の参照の号'
                else:
                    t = {'law': ctx.law, 'art': ctx.art, 'para': ctx.para, 'item': None}
                    r['status'] = 'unresolved'
            else:
                if ctx.item is None:
                    t = {'law': ctx.law, 'art': ctx.art, 'para': ctx.para, 'item': None}
                    r['status'] = 'unresolved'
                else:
                    ci = int(str(ctx.item).split('_')[0])
                    t = {'law': ctx.law, 'art': ctx.art, 'para': ctx.para, 'item': str(ci - 1 if ri == '前号' else ci + 1)}
                    r['method'] = ri + '＝号の並びで隣'
        elif g.get('para2'):
            base = prev_t if (enum_inherit or is_range_end) and prev_t and prev_t.get('art') else {'law': ctx.law, 'art': ctx.art}
            t = {'law': base['law'], 'art': base['art'], 'para': kanji_to_int(g['para2']),
                 'item': num_with_no(g['item'], (g['itemno'] or '').split('の')[1:]) if g.get('item') else None}
            r['kind'] = 'relative'
            r['method'] = '項だけ＝' + ('列挙の中で直前の条を引き継ぐ' if base is prev_t else 'いまの条')
        elif g.get('item2'):
            base = prev_t if (enum_inherit or is_range_end) and prev_t and prev_t.get('para') else {'law': ctx.law, 'art': ctx.art, 'para': ctx.para}
            t = {'law': base['law'], 'art': base['art'], 'para': base.get('para'),
                 'item': num_with_no(g['item2'], (g['item2no'] or '').split('の')[1:])}
            r['kind'] = 'relative'
            r['method'] = '号だけ＝' + ('列挙の中で直前の項を引き継ぐ' if base is prev_t else 'いまの項')
        elif g.get('selfitems'):
            if g['selfitems'].startswith('当該') and last_each is not None:
                t = {k: last_each.get(k) for k in ('law', 'art', 'para')}
                t['item'], t['each'] = None, True
                r['kind'] = 'relative'
                r['method'] = '当該各号＝同じ文で直前に引いた各号'
            else:
                t = {'law': ctx.law, 'art': ctx.art, 'para': ctx.para, 'item': None, 'each': True}
                r['kind'] = 'self-items'
                r['method'] = 'いまの項の各号'
            last_each = t
        elif g.get('scope'):
            r['kind'] = 'scope'
            r['scope'] = g['scope'][2:]
            r['method'] = 'いまの位置を含む構造（build で ID に直す）'
            out.append(r)
            prev_end, prev_t = None, None
            continue
        elif g.get('deleg'):
            r['kind'] = 'delegation'
            r['authority'] = g['deleg']
            r['status'] = 'candidates'
            r['method'] = '委任先は下位法令の逆引き（build）で決める'
            r['confidence'] = 'heuristic'
            out.append(r)
            prev_end, prev_t = None, None
            continue
        if t is None:
            continue
        if g.get('each'):
            t['each'] = True
            last_each = t
        t['part'] = part
        t.setdefault('item', None)
        # 範囲「XからYまで」：Y に「まで」が続くとき、X〜Y を展開
        if is_range_end and text[m.end():m.end() + len(rules['range_words']['to'])] == rules['range_words']['to'] and out:
            x = out[-1]['targets'][-1] if out[-1]['targets'] else None
            if x:
                rng = expand_range(x, t, struct, order)
                if rng is None:
                    r['status'] = 'unresolved'
                    r['method'] += '・範囲を展開できない'
                else:
                    out[-1]['range_to'] = r['surface']
                    out[-1]['targets'] = rng
                    out[-1]['end'] = m.end() + 2
                    out[-1]['surface'] = text[out[-1]['start']:out[-1]['end']]
                    out[-1]['method'] += '・範囲（から〜まで）を展開'
                    ctx.remember(t, r['surface'])
                    prev_end, prev_t = m.end() + 2, t
                    continue
        r['targets'] = [t]
        if r['status'] == 'resolved':
            ctx.remember(t, r['surface'])
        out.append(r)
        prev_end, prev_t = m.end(), t
    return out


def expand_range(a: dict, b: dict, struct: dict, order: dict) -> 'list | None':
    """a〜b を同じ水準で展開する（条・項・号）。b に無い上の水準は a から引き継ぐ。"""
    law = a['law']
    if b.get('item') and a.get('item') and a.get('para') == b.get('para') and a.get('art') == b.get('art'):
        lo, hi = int(a['item'].split('_')[0]), int(b['item'].split('_')[0])
        return [dict(a, item=str(i)) for i in range(lo, hi + 1)]
    if b.get('para') and a.get('para') and not a.get('item') and not b.get('item') and a.get('art') == b.get('art'):
        return [dict(a, para=p, item=None) for p in range(a['para'], b['para'] + 1)]
    if a.get('art') and b.get('art') and not a.get('para') and not b.get('para'):
        arts = order.get(law)
        if not arts or a['art'] not in arts or b['art'] not in arts:
            return None
        i, j = arts.index(a['art']), arts.index(b['art'])
        return [dict(a, art=x) for x in arts[i:j + 1]]
    return None


def target_to_id(t: dict) -> str:
    sub = None
    return node_id(t['law'], t.get('art'), t.get('para'), t.get('item'), sub, t.get('part'))


def normalize_target(t: dict, struct: dict) -> dict:
    """1 項だけの条で「第二百十条第一号」のように項を省いた号は、第 1 項の号に直す（法令の書き方の慣行）。"""
    s = struct.get(t['law'])
    if s and t.get('art') in s and t.get('item') and not t.get('para') and len(s[t['art']]) == 1:
        t = dict(t, para=1)
    return t


def exists_in_struct(t: dict, struct: dict) -> 'bool | None':
    """struct で存在を確かめる：True／False／None（その法令の構造を持っていない）。"""
    s = struct.get(t['law'])
    if s is None:
        return None
    if not t.get('art'):
        return True
    a = s.get(t['art'])
    if a is None:
        return False
    if t.get('para'):
        if t['para'] > len(a):
            return False
        items, has_proviso = a[t['para'] - 1]
        if t.get('item') and t['item'] not in items:
            return False
        if t.get('part') == 'proviso' and not t.get('item') and not has_proviso:
            return False
    elif t.get('item'):
        return False
    return True
