# -*- coding: utf-8 -*-
"""スナップショット（data/snapshot/）から L0（条文の本文と構造）・L1（参照・準用・読み替え・委任）と
定義語の種（L3 の自動部分）を作る。ネットワークは使わない。同じ入力からは同じ出力（時刻・乱数を入れない）。

  python3 tools/lawgraph/build.py [出力先＝tools/lawgraph/data/out]
  python3 tools/lawgraph/build.py [出力先] --target kenpo      # 範囲は targets.json（既定は会社法の試作）

範囲が concept_terms（概念の語の表）を持つとき（憲法）は、concepts.json（概念の語の出どころ）も書く。

出力：l0.json（節点）・l1.json（参照の辺・読み替え・準用の展開）・defs.json（定義語と使われ方）
形式は tools/lawgraph/schema/*.schema.json、考え方は docs/lawgraph/LAWGRAPH-DESIGN-2026-12.md。
"""
import json
import os
import re
import sys
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import lawgraph_lib as L  # noqa: E402

TARGETS = json.load(open(os.path.join(HERE, 'targets.json'), encoding='utf-8'))
SNAP = RULES = MAIN = SCOPE = OUT = None


def configure(target: 'str | None' = None) -> dict:
    """範囲（targets.json）を選び、法令 ID・スナップショット・規則の表（基の表＋追加の表）を決める。"""
    global SNAP, RULES, MAIN, SCOPE, OUT
    name = target or TARGETS['default']
    if name not in TARGETS['targets']:
        raise SystemExit('知らない範囲：%s（targets.json）' % name)
    t = TARGETS['targets'][name]
    SNAP = os.path.join(HERE, t['snapshot'])
    OUT = os.path.join(HERE, t['out'])
    RULES = L.load_rules(os.path.join(HERE, t['rules'][0]), [os.path.join(HERE, r) for r in t['rules'][1:]])
    MAIN = t['law']
    SCOPE = RULES['scope_words']
    return t


configure()
TAGS = {'Part': 'part', 'Chapter': 'ch', 'Section': 'sec', 'Subsection': 'subsec', 'Division': 'div'}
TYPES = {'Part': 'part', 'Chapter': 'chapter', 'Section': 'section', 'Subsection': 'subsection', 'Division': 'division'}


def txt(el: 'ET.Element | None') -> str:
    return re.sub(r'\s+', '', ''.join(el.itertext())) if el is not None else ''


def sentences_of(container: ET.Element, col: 'int | None' = None) -> list:
    out = []
    for s in container.iter('Sentence'):
        out.append({'n': len(out) + 1, 'function': s.get('Function') or None, 'column': col, 'text': txt(s)})
    return out


def load() -> tuple:
    root = ET.parse(os.path.join(SNAP, MAIN + '.sel.xml')).getroot()
    st = json.load(open(os.path.join(SNAP, 'struct.json'), encoding='utf-8'))
    meta = json.load(open(os.path.join(SNAP, 'meta.json'), encoding='utf-8'))
    return root, st['struct'], st['order'], meta


def build_l0(root: ET.Element, meta: dict) -> tuple:
    lawinfo = meta['laws'][MAIN]
    rev = {'revision_id': lawinfo['revision_id'], 'enforced': lawinfo['amendment_enforcement_date'],
           'amendment_law_id': lawinfo['amendment_law_id'], 'amendment_law_num': lawinfo['amendment_law_num']}
    src = {'provider': 'e-Gov 法令 API v2', 'url': 'https://laws.e-gov.go.jp/law/' + MAIN, 'license': meta['license'],
           'houritsu_path': 'laws/act/417/417AC0000000086.md（Kohei-Wada/houritsu。revision_id は同じ形）'}
    nodes = {}

    def add(n):
        n['expr_id'] = n['id'] + '@' + rev['revision_id'].split('_')[1]
        if n['id'] in nodes:
            if nodes[n['id']] != n:
                raise SystemExit('ID の衝突：' + n['id'])
            return
        nodes[n['id']] = n

    add({'id': L.law_id(MAIN), 'type': 'law', 'label': lawinfo['title'], 'law_num': lawinfo['law_num'], 'parent': None, 'revision': rev, 'source': src})
    pre = root.find('Preamble')
    if pre is not None:  # 前文（憲法）：<法令>/preamble/p<段落>。条ではないので条の ID の文法の外に置く
        prid = L.law_id(MAIN) + '/preamble'
        add({'id': prid, 'type': 'preamble', 'label': '前文', 'parent': L.law_id(MAIN)})
        for p in pre.findall('Paragraph'):
            pn = int(p.get('Num'))
            sents = sentences_of(p.find('ParagraphSentence'))
            for s in sents:
                s['parens'] = L.paren_spans(s['text'])
            add({'id': '%s/p%d' % (prid, pn), 'type': 'paragraph', 'num': str(pn), 'parent': prid, 'sentences': sents,
                 'text': ''.join(s['text'] for s in sents)})
    for pick in root.findall('Pick'):
        parent = L.law_id(MAIN)
        for seg in pick.get('Path').split('|'):
            tag, num, title = seg.split(':', 2)
            nid = parent + '/' + TAGS[tag] + num
            add({'id': nid, 'type': TYPES[tag], 'num': num, 'label': title, 'parent': parent})
            parent = nid
        a = pick.find('Article')
        an = a.get('Num')
        aid = L.art_id(MAIN, an)
        add({'id': aid, 'type': 'article', 'num': an, 'label': a.findtext('ArticleTitle'), 'caption': (a.findtext('ArticleCaption') or '').strip() or None,
             'parent': parent, 'role': pick.get('Role')})
        for p in a.findall('Paragraph'):
            pn = int(p.get('Num'))
            pid = L.para_id(MAIN, an, pn)
            sents = sentences_of(p.find('ParagraphSentence'))
            for s in sents:
                s['parens'] = L.paren_spans(s['text'])
            add({'id': pid, 'type': 'paragraph', 'num': str(pn), 'parent': aid, 'sentences': sents,
                 'text': ''.join(s['text'] for s in sents)})
            for it in p.findall('Item'):
                inum = it.get('Num')
                iid = L.item_id(MAIN, an, pn, inum)
                isent = it.find('ItemSentence')
                cols = isent.findall('Column')
                ss = []
                if cols:
                    for ci, c in enumerate(cols, 1):
                        for s in sentences_of(c, ci):
                            ss.append(s)
                else:
                    ss = sentences_of(isent)
                for k, s in enumerate(ss, 1):
                    s['n'] = k
                    s['parens'] = L.paren_spans(s['text'])
                add({'id': iid, 'type': 'item', 'num': inum, 'label': it.findtext('ItemTitle'), 'parent': pid, 'sentences': ss,
                     'text': '　'.join(s['text'] for s in ss)})
    return nodes, rev


def scope_id(nodes: dict, at: str, scope: str) -> 'str | None':
    want = SCOPE[scope]
    n = nodes.get(at)
    while n is not None:
        if n['type'] == want:
            return n['id']
        n = nodes.get(n['parent']) if n.get('parent') else None
    return None


def expand_each(t: dict, struct: dict) -> 'list | None':
    """「第一項各号」→ その項の号の ID の並び。"""
    s = struct.get(t['law'], {}).get(t.get('art'))
    if not s or not t.get('para') or t['para'] > len(s):
        return None
    return [dict(t, item=i, each=None) for i in s[t['para'] - 1][0]]


def classify(sent_text: str, end: int, rules: dict) -> str:
    """参照の群の後ろの文字で、関係（準用・適用除外・特則・読み替え適用…）を決める。規則は rules の relation_rules（上から順）。"""
    after = sent_text[end:]
    if rules.get('relation_skip_leading_paren'):
        after = re.sub(r'^（[^（）]*(?:（[^（）]*）[^（）]*)*）', '', after)  # 直後のかっこ書きは飛ばす
    for rr in rules['relation_rules']:
        if rr['after'] and not re.match(rr['after'], after):
            continue
        if rr.get('sentence_after_has') and rr['sentence_after_has'] not in after:
            continue
        return rr['relation']
    return 'mention'


def yomikae_pairs(text: str, refs: list) -> list:
    """読み替えの組を拾う。型は 2 つ（規則は rules/l1-rules.json の yomikae）：
      X中「A」とあるのは、「B」と、「A2」とあるのは「B2」と…（直前の X を引き継ぐ）
      X中「A」とあり、Y中「A2」とあり、並びにZ中「A3」とあるのは、「B」（まとめて同じ B）
    locus は「中」の直前の参照の群（「前条第三項及び第二百六条の二第一項中」は 2 つ）。"""
    qs = L.quoted_spans(text)
    pairs, pending, locus, i = [], [], None, 0

    def locus_before(qstart):
        before = text[:qstart]
        if not before.endswith('中'):
            return None
        grp = [r for r in refs if r['end'] == len(before) - 1]
        if not grp:
            return None
        return [r for r in refs if r['group'] == grp[0]['group']]

    while i < len(qs):
        a = qs[i]
        lb = locus_before(a[0])
        if lb is not None:
            locus = lb
        after = text[a[1]:]
        m_is = re.match(r'とあるのは、?', after)
        m_ari = re.match(r'とあり、(?:並びに|及び)?', after)
        if m_is and i + 1 < len(qs) and qs[i + 1][0] == a[1] + m_is.end():
            b = qs[i + 1]
            to = text[b[0] + 1:b[1] - 1]
            for (loc, frm) in pending + [(locus, text[a[0] + 1:a[1] - 1])]:
                pairs.append({'from_text': frm, 'to_text': to, 'locus_refs': [r['id'] for r in loc] if loc else [],
                              'locus': sorted({t for r in (loc or []) for t in r['targets']})})
            pending = []
            i += 2
        elif m_ari:
            pending.append((locus, text[a[0] + 1:a[1] - 1]))
            i += 1
        else:
            i += 1
    return pairs


def substitute(text: str, subs: list) -> tuple:
    """同時の置き換え（置き換えた後の文字をもう一度置き換えない）。長い語を先に当てる。返す：(新しい文, 各語の回数)"""
    order = sorted(range(len(subs)), key=lambda k: -len(subs[k][0]))
    counts = [0] * len(subs)
    out, pos = [], 0
    while pos < len(text):
        for k in order:
            f = subs[k][0]
            if f and text.startswith(f, pos):
                out.append(subs[k][1])
                counts[k] += 1
                pos += len(f)
                break
        else:
            out.append(text[pos])
            pos += 1
    return ''.join(out), counts


def build_l1(nodes: dict, struct: dict, order: dict, meta: dict) -> tuple:
    law_names = {k: v['law_id'] for k, v in RULES['law_names'].items()}
    edges, yomikae_all = [], []
    ord_rows = []
    for oid, o in sorted(meta['ordinances'].items()):
        for row in o['reverse_cites']:
            for c in row['cites']:
                ctx = L.Ctx(oid, row['art'], int(row['para']))
                for r in L.parse_refs(c, ctx, RULES['self_law_alias_in_ordinances'], struct, order, RULES):
                    for t in r['targets']:
                        ord_rows.append({'ord': oid, 'ord_title': o['title'], 'art': row['art'], 'para': row['para'], 'caption': row['caption'],
                                         'target': L.target_to_id(L.normalize_target(t, struct)), 'says_delegated': row['says_delegated']})
    for nid in sorted(nodes, key=lambda x: x):
        n = nodes[nid]
        if n['type'] != 'paragraph':
            continue
        sid = L.split_id(nid) or {'art': None, 'p': nid.rsplit('/p', 1)[1]}  # 前文の段落は条を持たない
        ctx = L.Ctx(MAIN, sid['art'], int(sid['p']))
        units = [(nid, n)] + [(cid, nodes[cid]) for cid in sorted((k for k in nodes if nodes[k].get('parent') == nid), key=lambda k: L.art_key(nodes[k]['num']))]
        for uid, u in units:
            ctx.item = u['num'] if u['type'] == 'item' else None
            for s in u['sentences']:
                refs = L.parse_refs(s['text'], ctx, law_names, struct, order, RULES)
                gnum, prev = 0, None
                for k, r in enumerate(refs):
                    if prev is None or not (re.match(RULES['conjunction'], s['text'][prev['end']:r['start']]) or s['text'][prev['end']:r['start']] == ''):
                        gnum += 1
                    r['group'] = gnum
                    prev = r
                    r['id'] = 'ref:%s:s%d:%d' % (uid, s['n'], r['start'])
                    r['from'] = uid
                    r['sentence'] = s['n']
                    tids, exists = [], []
                    if r['kind'] == 'scope':
                        sc = scope_id(nodes, uid, r['scope'])
                        if sc is None and r['scope'] in ('節', '款', '章', '編'):
                            r['status'] = 'unresolved'
                        tids = [sc] if sc else []
                        exists = [True] if sc else []
                    elif r['kind'] == 'delegation':
                        hits = [o for o in ord_rows if o['says_delegated'] and (o['target'] == uid or o['target'] == L.para_id(MAIN, sid['art'], int(sid['p'])) and u['type'] == 'paragraph')]
                        if u['type'] == 'item':
                            hits = [o for o in ord_rows if o['says_delegated'] and o['target'] in (uid, nid)]
                        auth_ok = [o for o in hits if o['ord'] in RULES['delegation_authorities'].get(r['authority'], {}).get('candidates', [])]
                        r['delegate_to'] = sorted({'jplaw:%s/a%s/p%s' % (o['ord'], o['art'], o['para']) for o in auth_ok})
                        named = RULES.get('named_delegation', {}).get(r['authority'])
                        if named:
                            r['delegate_to'] = [L.law_id(named['law_id'])]
                            r['status'] = 'resolved'
                            r['confidence'] = 'certain'
                            r['method'] = '委任先の法令が名前で書かれている（rules の named_delegation）'
                        elif r['delegate_to']:
                            r['status'] = 'resolved'
                            r['method'] = '下位法令の条がこの規定を引いて「…で定める」と書いている（逆引き）'
                        else:
                            r['delegate_to'] = []
                        tids = []
                    else:
                        tt = []
                        for t in r['targets']:
                            t = L.normalize_target(t, struct)
                            if t.get('each'):
                                ex = expand_each(t, struct)
                                if ex is None:
                                    r['status'] = 'unresolved'
                                    continue
                                tt.extend(ex)
                            else:
                                tt.append(t)
                        for t in tt:
                            tids.append(L.target_to_id(t))
                            exists.append(L.exists_in_struct(t, struct) if t.get('art') else False)
                        if r['status'] == 'resolved' and (not tids or not all(e is True for e in exists)):
                            r['status'] = 'unresolved' if any(e is False for e in exists) or not tids else 'unverified'
                    if r.get('alt_targets'):
                        r['alternatives'] = [L.target_to_id(L.normalize_target(t, struct)) for t in r.pop('alt_targets')]
                    r['targets'] = tids
                    r['in_snapshot'] = [t.split('#')[0] in nodes for t in tids]
                    r['relation'] = None
                for r in refs:
                    last = max(x['end'] for x in refs if x['group'] == r['group'])
                    r['relation'] = classify(s['text'], last, RULES) if r['kind'] not in ('scope', 'delegation', 'self-items') else r['kind']
                pairs = yomikae_pairs(s['text'], refs)
                for pi, p in enumerate(pairs):
                    p['id'] = 'yomikae:%s:s%d:%d' % (uid, s['n'], pi)
                    p['in'] = uid
                    p['sentence'] = s['n']
                    p['kind'] = 'junyo' if '準用' in u['text'] else 'modified_application'
                    yomikae_all.append(p)
                for r in refs:
                    r.pop('group', None)
                    edges.append(r)
    return edges, yomikae_all, ord_rows


def expand(nodes: dict, edges: list, yomikae: list) -> list:
    """準用・読み替え適用の展開：対象の条文に読み替えを当てた「読み替え後の文」を作る（当てられないものは unapplied に残す）。"""
    out = []
    for e in edges:
        if e['relation'] not in ('junyo', 'modified_application'):
            continue
        here = [y for y in yomikae if y['in'] == e['from'] and y['kind'] == e['relation']]
        for t in e['targets']:
            base = t.split('#')[0]
            paras = [k for k in sorted(nodes) if k == base or k.startswith(base + '/')]
            paras = [k for k in paras if nodes[k]['type'] in ('paragraph', 'item')]
            if not paras:
                out.append({'id': 'expand:%s->%s' % (e['id'], t), 'edge': e['id'], 'relation': e['relation'], 'target': t, 'status': 'target_not_in_snapshot', 'views': []})
                continue
            views, applied = [], set()
            for k in paras:
                text = nodes[k]['text']
                mine = [y for y in here if any(k == l or k.startswith(l + '/') for l in y['locus'])]
                new, cnt = substitute(text, [(y['from_text'], y['to_text']) for y in mine])
                for y, c in zip(mine, cnt):
                    if c:
                        applied.add(y['id'])
                views.append({'node': k, 'text_as_read': new, 'substitutions': [{'yomikae': y['id'], 'count': c} for y, c in zip(mine, cnt)]})
            unapplied = sorted(y['id'] for y in here if y['id'] not in applied and any(l == t or l.startswith(t + '/') or t.startswith(l) for l in y['locus']))
            out.append({'id': 'expand:%s->%s' % (e['id'], t), 'edge': e['id'], 'relation': e['relation'], 'target': t, 'status': 'expanded',
                        'views': views, 'unapplied_yomikae': unapplied,
                        'implicit_readings': '不明（条文に書かれていない「当然の読み替え」は自動では作らない。L5 で人が確かめて足す）'})
    return out


def defs(nodes: dict) -> list:
    """定義語：「以下…「X」という」と「X（…をいう。…）」。範囲（この節など）と、範囲の中で使っている節点。"""
    out = []
    pats = {p['id']: p for p in RULES['definition_patterns']}
    rx_a, rx_b = re.compile(pats['iwu']['pattern']), re.compile(pats['wo_iu']['pattern'])
    for nid in sorted(nodes):
        n = nodes[nid]
        for s in n.get('sentences') or []:
            for m in rx_a.finditer(s['text']):
                sc = m.group('scopeword')
                out.append({'term': m.group('term'), 'defined_at': nid, 'sentence': s['n'], 'pattern': 'iwu',
                            'scope_word': sc or (m.group('otherscope') or '以下（範囲の語なし）'), 'scope': scope_id(nodes, nid, sc[2:]) if sc else None,
                            'confidence': pats['iwu']['confidence_with_scope'] if sc else pats['iwu']['confidence_without_scope']})
            for m in rx_b.finditer(s['text']):
                sc = m.group('scopeword')
                out.append({'term': m.group('term'), 'defined_at': nid, 'sentence': s['n'], 'pattern': 'wo_iu',
                            'meaning_text': m.group('meaning'), 'scope_word': sc, 'scope': scope_id(nodes, nid, sc[2:]) if sc else nid,
                            'confidence': pats['wo_iu']['confidence']})
    for d in out:
        sc = d['scope']
        d['used_in'] = sorted(k for k in nodes if nodes[k].get('text') and d['term'] in nodes[k]['text'] and k != d['defined_at']
                              and (sc is None or k.startswith(sc + '/') or k == sc or _within(nodes, k, sc)))
        d['id'] = 'def:%s:%s' % (d['defined_at'], d['term'])
    return out


def concepts(nodes: dict) -> list:
    """概念の語の出どころ（rules の concept_terms。憲法の「公共の福祉」「〜に反する」など）。表記の一致だけで、意味は決めない。"""
    out = []
    for c in RULES.get('concept_terms', []):
        rx = re.compile(c['pattern'])
        for nid in sorted(nodes):
            for s in nodes[nid].get('sentences') or []:
                for m in rx.finditer(s['text']):
                    o = {'id': 'concept:%s:%s:s%d:%d' % (c['id'], nid, s['n'], m.start()), 'concept': c['id'], 'kind': c['kind'],
                         'node': nid, 'sentence': s['n'], 'start': m.start(), 'end': m.end(), 'surface': m.group(0)}
                    if 'obj' in rx.groupindex:
                        ob = m.group('obj')
                        o['object_surface'] = ob
                        o['object_resolution'] = 'unresolved（指示語の先は自動では決めない）' if re.match(r'(?:これ|それ|その|この)', ob) else 'surface_only（表記のまま。概念との対応は L3 で人が確かめる）'
                    out.append(o)
    return out


def _within(nodes: dict, k: str, sc: str) -> bool:
    n = nodes.get(k)
    while n is not None:
        if n['id'] == sc:
            return True
        n = nodes.get(n['parent']) if n.get('parent') else None
    return False


def main() -> None:
    args = sys.argv[1:]
    target = None
    if '--target' in args:
        k = args.index('--target')
        target = args[k + 1]
        del args[k:k + 2]
    configure(target)
    out_dir = args[0] if args else OUT
    os.makedirs(out_dir, exist_ok=True)
    root, struct, order, meta = load()
    nodes, rev = build_l0(root, meta)
    edges, yom, ord_rows = build_l1(nodes, struct, order, meta)
    ex = expand(nodes, edges, yom)
    dd = defs(nodes)
    dump = lambda name, obj: json.dump(obj, open(os.path.join(out_dir, name), 'w', encoding='utf-8'), ensure_ascii=False, indent=1, sort_keys=True)
    dump('l0.json', {'schema': 'lawgraph/l0@0.1', 'law': L.law_id(MAIN), 'revision': rev, 'nodes': [nodes[k] for k in sorted(nodes)]})
    dump('l1.json', {'schema': 'lawgraph/l1@0.1', 'revision': rev, 'edges': sorted(edges, key=lambda e: e['id']), 'yomikae': yom, 'expansions': ex,
                     'reverse_delegation_index': sorted(ord_rows, key=lambda o: (o['ord'], L.art_key(o['art']), o['para'], o['target']))})
    dump('defs.json', {'schema': 'lawgraph/defs@0.1', 'revision': rev, 'defs': dd})
    if RULES.get('concept_terms'):
        cc = concepts(nodes)
        dump('concepts.json', {'schema': 'lawgraph/concepts@0.1', 'revision': rev, 'law': L.law_id(MAIN),
                               'terms': RULES['concept_terms'], 'occurrences': cc})
    st = {}
    for e in edges:
        st[e['status']] = st.get(e['status'], 0) + 1
    print('nodes', len(nodes), 'edges', len(edges), st, 'yomikae', len(yom), 'expansions', len(ex), 'defs', len(dd))


if __name__ == '__main__':
    main()
