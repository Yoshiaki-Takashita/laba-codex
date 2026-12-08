# -*- coding: utf-8 -*-
"""lawgraph の検査（ネットワークを使わない）。1 つでも落ちたら終了コード 1。

  python3 tools/lawgraph/check.py                 # targets.json の全部の範囲（会社法の試作・日本国憲法）
  python3 tools/lawgraph/check.py --target kenpo  # 1 つの範囲だけ

範囲ごとに下の 1〜7 を走らせる（注記は basis_revision の法令 ID で範囲に振り分ける）。concepts.json がある範囲では、
 8. 概念の語の出どころ：表記が L0 の本文のその位置にそのままある

 1. スキーマ（schema/*.schema.json。小さな自前の検証器：type・required・properties・additionalProperties・enum・const・pattern・items・minItems・$ref）
 2. ID の一意（L0 の節点・L1 の辺・読み替え・注記）
 3. 参照が全部解決する（status = resolved。委任の candidates だけは許し、数を出す）・行き先が実在する（L0 か構造の索引）
 4. 読み替えの「A」が、対象の条文（locus）に必ずある（展開で 1 回以上置き換わる）
 5. 再実行同一（build を 2 回、一時フォルダに走らせ、data/out とバイト単位で同じ）
 6. ゴールデン（tests/golden.json：人が読んで決めた正解）
 7. 注記（L2〜L6）：about の ID が実在・出典が 1 つ以上で sources にある・判例は courts.go.jp の URL と照合の記録・
    span_text が L0 の本文にある（C3 の主張の機械照合）・自分の言葉の欄の長さ・queue は claims に混ぜない
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import lawgraph_lib as L  # noqa: E402

FAILS: list = []
NOTES: list = []


def fail(msg: str) -> None:
    FAILS.append(msg)


def load(p: str) -> dict:
    with open(p, encoding='utf-8') as f:
        return json.load(f)


# ---------- 1. 小さなスキーマ検証器（JSON Schema の部分集合） ----------
def validate(x, sch: dict, root: dict, path: str = '$') -> list:
    errs = []
    if '$ref' in sch:
        ref = sch['$ref']
        node = root
        for k in ref.lstrip('#/').split('/'):
            node = node[k]
        return validate(x, node, root, path)
    if 'const' in sch and x != sch['const']:
        errs.append('%s: const %r' % (path, sch['const']))
    if 'enum' in sch and x not in sch['enum']:
        errs.append('%s: %r は %r のどれでもない' % (path, x, sch['enum']))
    t = sch.get('type')
    if t is not None:
        ts = t if isinstance(t, list) else [t]
        ok = any((tt == 'object' and isinstance(x, dict)) or (tt == 'array' and isinstance(x, list)) or
                 (tt == 'string' and isinstance(x, str)) or (tt == 'integer' and isinstance(x, int) and not isinstance(x, bool)) or
                 (tt == 'number' and isinstance(x, (int, float)) and not isinstance(x, bool)) or (tt == 'boolean' and isinstance(x, bool)) or
                 (tt == 'null' and x is None) for tt in ts)
        if not ok:
            return errs + ['%s: 型が %s でない' % (path, t)]
    if isinstance(x, str) and 'pattern' in sch and not re.search(sch['pattern'], x):
        errs.append('%s: %r が型 %s に合わない' % (path, x[:60], sch['pattern']))
    if isinstance(x, dict):
        for k in sch.get('required', []):
            if k not in x:
                errs.append('%s: %s が無い' % (path, k))
        props = sch.get('properties', {})
        for k, v in x.items():
            if k in props:
                errs += validate(v, props[k], root, path + '.' + k)
            elif sch.get('additionalProperties') is False:
                errs.append('%s: 知らない欄 %s' % (path, k))
            elif isinstance(sch.get('additionalProperties'), dict):
                errs += validate(v, sch['additionalProperties'], root, path + '.' + k)
    if isinstance(x, list):
        if 'minItems' in sch and len(x) < sch['minItems']:
            errs.append('%s: 要素が %d 未満' % (path, sch['minItems']))
        if 'items' in sch:
            for i, v in enumerate(x):
                errs += validate(v, sch['items'], root, '%s[%d]' % (path, i))
    return errs


def check_schema(name: str, data: dict) -> None:
    sch = load(os.path.join(HERE, 'schema', name))
    errs = validate(data, sch, sch)
    for e in errs[:10]:
        fail('スキーマ %s：%s' % (name, e))
    NOTES.append('スキーマ %s：誤り %d' % (name, len(errs)))


def uniq(label: str, ids: list) -> None:
    seen, dup = set(), set()
    for i in ids:
        (dup if i in seen else seen).add(i)
    if dup:
        fail('%s の ID が重複：%s' % (label, sorted(dup)[:5]))
    NOTES.append('%s の ID：%d 件・重複 %d' % (label, len(ids), len(dup)))


def check_target(name: str, tg: dict) -> None:
    OUT = os.path.join(HERE, tg['out'])
    l0, l1, df = load(os.path.join(OUT, 'l0.json')), load(os.path.join(OUT, 'l1.json')), load(os.path.join(OUT, 'defs.json'))
    st = load(os.path.join(HERE, tg['snapshot'], 'struct.json'))
    annot_dir = os.path.join(HERE, 'data', 'annot')
    annots = [load(os.path.join(annot_dir, f)) for f in sorted(os.listdir(annot_dir)) if f.endswith('.json')]
    annots = [a for a in annots if a['basis_revision'].split('_')[0] == tg['law']]
    outs = ['l0.json', 'l1.json', 'defs.json'] + (['concepts.json'] if os.path.exists(os.path.join(OUT, 'concepts.json')) else [])
    nodes = {n['id']: n for n in l0['nodes']}

    # 1
    check_schema('l0.schema.json', l0)
    check_schema('l1.schema.json', l1)
    for a in annots:
        check_schema('annot.schema.json', a)
    # 2
    uniq('L0 節点', [n['id'] for n in l0['nodes']])
    uniq('L1 辺', [e['id'] for e in l1['edges']])
    uniq('読み替え', [y['id'] for y in l1['yomikae']])
    uniq('注記', [c['id'] for a in annots for c in a['claims']] + [q['id'] for a in annots for q in a['queue']])
    # 3
    def exists(tid: str) -> bool:
        base = tid.split('#')[0]
        if base in nodes:
            return True
        s = L.split_id(tid)
        if not s:
            return False
        t = {'law': s['law'], 'art': s['art'], 'para': int(s['p']) if s['p'] else None, 'item': s['i'], 'part': s['part']}
        return L.exists_in_struct(t, st['struct']) is True
    cnt: dict = {}
    for e in l1['edges']:
        cnt[e['status']] = cnt.get(e['status'], 0) + 1
        if e['status'] == 'candidates' and e['kind'] == 'delegation':
            continue
        if e['status'] != 'resolved':
            fail('参照が解決しない：%s「%s」(%s)' % (e['from'], e['surface'], e['status']))
            continue
        if e['kind'] != 'delegation':
            if not e['targets']:
                fail('行き先が空：%s「%s」' % (e['from'], e['surface']))
            for t in e['targets']:
                if not exists(t):
                    fail('行き先が実在しない：%s「%s」→ %s' % (e['from'], e['surface'], t))
    heur = [e for e in l1['edges'] if e['confidence'] == 'heuristic' and e['kind'] != 'delegation']
    NOTES.append('確度 heuristic の参照（人の確認に回す）：%d 件 %s' % (len(heur), ['%s「%s」' % (e['from'].split('/', 1)[1], e['surface']) for e in heur]))
    NOTES.append('参照の状態：%s（candidates は委任先が逆引きで決まらなかったもの）' % json.dumps(cnt, ensure_ascii=False, sort_keys=True))
    # 4
    for x in l1['expansions']:
        if x['status'] == 'expanded' and x.get('unapplied_yomikae'):
            fail('読み替えが当たらない：%s %s' % (x['id'], x['unapplied_yomikae']))
    applied = {s['yomikae'] for x in l1['expansions'] for v in x['views'] for s in v['substitutions'] if s['count'] > 0}
    for y in l1['yomikae']:
        if y['id'] not in applied:
            fail('読み替えの「%s」が対象 %s に無い' % (y['from_text'], y['locus']))
    NOTES.append('読み替え：%d 組・すべて対象の本文に当たった＝%s' % (len(l1['yomikae']), all(y['id'] in applied for y in l1['yomikae'])))
    # 5
    hashes = []
    for _ in range(2):
        d = tempfile.mkdtemp(prefix='lawgraph-check-')
        subprocess.run([sys.executable, os.path.join(HERE, 'build.py'), d, '--target', name], check=True, stdout=subprocess.DEVNULL)
        h = {}
        for f in outs:
            with open(os.path.join(d, f), 'rb') as fh:
                h[f] = hashlib.sha256(fh.read()).hexdigest()
            os.remove(os.path.join(d, f))
        os.rmdir(d)
        hashes.append(h)
    cur = {}
    for f in outs:
        with open(os.path.join(OUT, f), 'rb') as fh:
            cur[f] = hashlib.sha256(fh.read()).hexdigest()
    if not (hashes[0] == hashes[1] == cur):
        fail('再実行同一でない：%s / %s / data/out %s' % (hashes[0], hashes[1], cur))
    NOTES.append('再実行同一：2 回の build と data/out の sha256 が一致＝%s（l1.json %s…）' % (hashes[0] == hashes[1] == cur, cur['l1.json'][:12]))
    # 6
    g = load(os.path.join(HERE, tg['golden']))
    ab = g['abbrev']
    X = lambda s: (ab[s.split('/', 1)[0]] + '/' + s.split('/', 1)[1]) if s.split('/', 1)[0] in ab and '/' in s else ab.get(s, s)
    ok = 0
    for ge in g['edges']:
        want = [X(t) for t in ge['targets']]
        hit = [e for e in l1['edges'] if e['from'] == X(ge['from']) and e['surface'] == ge['surface'] and e['targets'] == want
               and ('relation' not in ge or e['relation'] == ge['relation'])
               and ('alternatives' not in ge or e.get('alternatives') == [X(t) for t in ge['alternatives']])
               and ('confidence' not in ge or e['confidence'] == ge['confidence'])]
        if hit:
            ok += 1
        else:
            got = [(e['targets'], e['relation']) for e in l1['edges'] if e['from'] == X(ge['from']) and e['surface'] == ge['surface']]
            fail('ゴールデン不一致：%s「%s」期待 %s %s／出力 %s' % (ge['from'], ge['surface'], ge['targets'], ge.get('relation', ''), got))
    for gd in g['delegations']:
        hit = [e for e in l1['edges'] if e['from'] == X(gd['from']) and e['kind'] == 'delegation' and e.get('delegate_to') == gd['delegate_to']]
        ok += 1 if hit else 0
        if not hit:
            fail('ゴールデン不一致（委任）：%s' % gd['from'])
    for gx in g['expansions']:
        views = [v for x in l1['expansions'] if x['target'] == X(gx['target']) and x['edge'].startswith('ref:' + X(gx['via']) + ':') for v in x['views'] if v['node'] == X(gx['node'])]
        if views and gx['contains'] in views[0]['text_as_read'] and gx['not_contains'] not in views[0]['text_as_read']:
            ok += 1
        else:
            fail('ゴールデン不一致（展開）：%s via %s' % (gx['target'], gx['via']))
    for gd in g['defs']:
        hit = [d for d in df['defs'] if d['term'] == gd['term'] and d['defined_at'] == X(gd['defined_at']) and d['scope'] == X(gd['scope'])]
        ok += 1 if hit else 0
        if not hit:
            fail('ゴールデン不一致（定義語）：%s' % gd['term'])
    for f, want in g['canonical_sha256'].items():
        if f == 'note':
            continue
        o = load(os.path.join(OUT, f))
        h = hashlib.sha256(json.dumps(o, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode('utf-8')).hexdigest()
        if h != want:
            fail('正準形の sha256 がゴールデンと違う：%s（出力を変えたなら、確かめてから tests/golden.json を直す）' % f)
        else:
            ok += 1
    total = len([f for f in g['canonical_sha256'] if f != 'note']) + len(g['edges']) + len(g['delegations']) + len(g['expansions']) + len(g['defs'])
    NOTES.append('ゴールデン：%d / %d 一致' % (ok, total))
    # 7
    for a in annots:
        if a['basis_revision'] != l0['revision']['revision_id']:
            NOTES.append('注記の基準の版 %s が L0 の版 %s と違う（版が進んだ：注記の見直しが要る）' % (a['basis_revision'], l0['revision']['revision_id']))
        srcs = a['sources']
        for sid, s in srcs.items():
            if s['type'] == 'case':
                if not s['url'].startswith('https://www.courts.go.jp/') or not s.get('verified_via') or not s.get('case_number'):
                    fail('判例の出典に courts.go.jp の URL・事件番号・照合の記録が無い：%s' % sid)
            if s['type'] == 'statute' and s.get('ref') and not exists(s['ref']) and L.split_id(s['ref']) and L.split_id(s['ref'])['art']:
                fail('法令の出典の条が構造の索引に無い：%s %s' % (sid, s['ref']))
            if s['type'] == 'doctrine' and (not s.get('proponents') or not s.get('bibliography')):
                fail('学説の出典に提唱者・書誌が無い：%s' % sid)
        span_checked = span_total = 0
        for c in a['claims']:
            for sid in c['sources']:
                if sid not in srcs:
                    fail('注記 %s の出典 %s が sources に無い' % (c['id'], sid))
            for t in c['about']:
                if not exists(t):
                    fail('注記 %s の about %s が実在しない' % (c['id'], t))
            # span_text：L0 にある節点なら本文に必ずある
            def walk(o):
                if isinstance(o, dict):
                    if 'span_text' in o and 'anchor' in o:
                        yield o
                    for v in o.values():
                        yield from walk(v)
                elif isinstance(o, list):
                    for v in o:
                        yield from walk(v)
            for sp in walk(c['body']):
                span_total += 1
                n = nodes.get(sp['anchor'])
                if n is None:
                    continue
                span_checked += 1
                if sp['span_text'] not in n['text']:
                    fail('注記 %s：span_text「%s」が %s の本文に無い' % (c['id'], sp['span_text'], sp['anchor']))
            for key in ('norm_own_words', 'distinction', 'structure_note'):
                v = c['body'].get(key)
                if isinstance(v, str) and len(v) > 200:
                    fail('注記 %s の %s が長すぎる（200 字まで。要旨・文献の写しを避ける）' % (c['id'], key))
            if c['layer'] == 'L4' and c['kind'] == 'case_norm' and not any(srcs.get(s, {}).get('type') == 'case' for s in c['sources']):
                fail('判例の規範の注記 %s に判例の出典が無い' % c['id'])
        NOTES.append('注記：claims %d・queue %d（queue は LABA に出さない）・span_text %d のうち L0 で照合 %d' % (len(a['claims']), len(a['queue']), span_total, span_checked))
    # 8
    if 'concepts.json' in outs:
        cc = load(os.path.join(OUT, 'concepts.json'))
        bad = 0
        for o in cc['occurrences']:
            n = nodes.get(o['node'])
            ss = [s for s in (n or {}).get('sentences', []) if s['n'] == o['sentence']]
            if not ss or ss[0]['text'][o['start']:o['end']] != o['surface']:
                bad += 1
                fail('概念の語の出どころが本文に無い：%s' % o['id'])
        kinds: dict = {}
        for o in cc['occurrences']:
            kinds[o['kind']] = kinds.get(o['kind'], 0) + 1
        NOTES.append('概念の語：%d 語の型・出どころ %d 件 %s・本文と食い違い %d' % (len(cc['terms']), len(cc['occurrences']), json.dumps(kinds, ensure_ascii=False, sort_keys=True), bad))


def main() -> None:
    targets = load(os.path.join(HERE, 'targets.json'))
    args = sys.argv[1:]
    names = sorted(targets['targets'], key=lambda k: (k != targets['default'], k))
    if '--target' in args:
        names = [args[args.index('--target') + 1]]
    for name in names:
        t = targets['targets'][name]
        NOTES.clear()
        nf = len(FAILS)
        check_target(name, t)
        print('【%s】%s' % (name, t['title']))
        for n in NOTES:
            print('・' + n)
        print('→ %s\n' % ('合格' if len(FAILS) == nf else '不合格 %d 件' % (len(FAILS) - nf)))
    if FAILS:
        print('\n不合格 %d 件' % len(FAILS))
        for f in FAILS:
            print('  ✗ ' + f)
        sys.exit(1)
    print('\n合格')


if __name__ == '__main__':
    main()
