# -*- coding: utf-8 -*-
"""e-Gov 法令 API v2 から、試作の範囲の条文と、参照の存在確認に使う「構造の索引」を取り、
tools/lawgraph/data/snapshot/ に小さく保存する（ネットワークを使うのはこのスクリプトだけ）。

  python3 tools/lawgraph/fetch_egov.py [作業用の一時フォルダ]
  python3 tools/lawgraph/fetch_egov.py --target kenpo [作業用の一時フォルダ]   # 日本国憲法（data/snapshot/kenpo/）

- 本体（会社法）：第 199 条〜第 213 条の 3 を、構造（編・章・節・款）の見出しつきで抜き出して保存
  ＋準用の展開の試験用に第 220 条・第 293 条（第 293 条第 5 項が第 220 条を準用する）
- 構造の索引：会社法・民法・金融商品取引法の全条について「項ごとの号の番号・ただし書の有無」（本文は持たない）
- 委任の逆引き：会社法施行規則・会社計算規則・会社法施行令の条のうち、「法第百九十九条〜第二百十三条の三」を引く文の
  位置と引用の表記（本文は持たない）
- 元の XML（数 MB）は一時フォルダに置き、終わったら消す（リポジトリには入れない）。

出典：e-Gov 法令検索（デジタル庁）法令 API v2。利用規約は公共データ利用規約（PDL1.0）。法令の本文は著作権法 13 条により権利の目的とならない。
"""
import json
import os
import re
import shutil
import sys
import tempfile
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
SNAP = os.path.join(HERE, 'data', 'snapshot')
API = 'https://laws.e-gov.go.jp/api/2/law_data/%s?law_full_text_format=xml&response_format=xml'

MAIN = '417AC0000000086'  # 会社法（平成十七年法律第八十六号）
MAIN_RANGE = ('199', '213_3')
EXTRA = ['220', '293']     # 準用の展開の試験用
STRUCT_LAWS = {MAIN: '会社法', '129AC0000000089': '民法', '323AC0000000025': '金融商品取引法'}
ORDINANCES = {'418M60000010012': '会社法施行規則', '418M60000010013': '会社計算規則', '417CO0000000364': '会社法施行令'}


def get(url: str, path: str) -> None:
    req = urllib.request.Request(url, headers={'User-Agent': 'lawgraph-prototype'})
    with urllib.request.urlopen(req, timeout=120) as r, open(path, 'wb') as f:
        shutil.copyfileobj(r, f)


def info(root: ET.Element) -> dict:
    ri = root.find('revision_info')
    g = lambda k: (ri.findtext(k) or '')
    return {'law_id': root.find('law_info').findtext('law_id'), 'law_num': root.find('law_info').findtext('law_num'),
            'title': g('law_title'), 'revision_id': g('law_revision_id'),
            'amendment_enforcement_date': g('amendment_enforcement_date'), 'amendment_law_id': g('amendment_law_id'),
            'amendment_law_num': g('amendment_law_num'), 'amendment_law_title': g('amendment_law_title'),
            'current_revision_status': g('current_revision_status')}


def main_provision(root: ET.Element) -> ET.Element:
    return root.find('law_full_text').find('Law').find('LawBody').find('MainProvision')


def struct_index(root: ET.Element) -> tuple:
    """{条: [[号の番号...], ただし書の有無 0/1] の並び}（本則だけ。附則は除く）。"""
    out, order = {}, []
    for a in main_provision(root).iter('Article'):
        n = a.get('Num')
        ps = []
        for p in a.findall('Paragraph'):
            items = [it.get('Num') for it in p.findall('Item')]
            pv = 1 if any(s.get('Function') == 'proviso' for s in p.find('ParagraphSentence').iter('Sentence')) else 0
            ps.append([items, pv])
        out[n] = ps
        order.append(n)
    return out, order


def compact(el: ET.Element) -> ET.Element:
    """空白だけの text/tail を消して小さくする。"""
    for e in el.iter():
        if e.text is not None and not e.text.strip():
            e.text = None
        if e.tail is not None and not e.tail.strip():
            e.tail = None
    return el


def fetch_kenpo(tmp: str) -> None:
    """日本国憲法：前文と全条（本則）を 1 つの小さな XML に、構造の索引と版を struct.json・meta.json に保存する。
    憲法は条が少ない（103 条・元の XML 約 80 KB）ので、会社法と違って全条を持つ。"""
    lid, name = '321CONSTITUTION', '日本国憲法'
    snap = os.path.join(SNAP, 'kenpo')
    os.makedirs(snap, exist_ok=True)
    path = os.path.join(tmp, lid + '.xml')
    get(API % lid, path)
    root = ET.parse(path).getroot()
    inf = info(root)
    if inf['title'] != name:
        raise SystemExit('法令名が合わない：%s %s != %s' % (lid, inf['title'], name))
    body = root.find('law_full_text').find('Law').find('LawBody')
    mp = body.find('MainProvision')
    parent = {c: p for p in root.iter() for c in p}
    out = ET.Element('LawgraphSnapshot', {'LawId': lid, 'RevisionId': inf['revision_id'], 'Title': inf['title'], 'LawNum': inf['law_num']})
    pre = body.find('Preamble')
    if pre is not None:
        out.append(compact(pre))
    for a in mp.iter('Article'):
        path_el = []
        n = a
        while n in parent and parent[n].tag != 'MainProvision':
            n = parent[n]
            t = [c for c in n if c.tag.endswith('Title')]
            path_el.append('%s:%s:%s' % (n.tag, n.get('Num') or '', (t[0].text or '').strip() if t else ''))
        wrap = ET.SubElement(out, 'Pick', {'Path': '|'.join(reversed(path_el)), 'Role': 'main'})
        wrap.append(compact(a))
    ET.ElementTree(out).write(os.path.join(snap, lid + '.sel.xml'), encoding='utf-8', xml_declaration=True)
    st, order = struct_index(root)
    with open(os.path.join(snap, 'struct.json'), 'w', encoding='utf-8') as f:
        json.dump({'struct': {lid: st}, 'order': {lid: order}}, f, ensure_ascii=False, separators=(',', ':'), sort_keys=True)
    meta = {'source': 'e-Gov 法令 API v2（https://laws.e-gov.go.jp/api/2/）', 'license': '公共データ利用規約（PDL1.0）。法令の本文は著作権法13条により権利の目的とならない',
            'laws': {lid: inf}, 'ordinances': {},
            'notes': ['e-Gov の XML には上諭（公布文）が無いので L0 にも無い', '条に見出し（ArticleCaption）は無い（e-Gov の XML のとおり）']}
    with open(os.path.join(snap, 'meta.json'), 'w', encoding='utf-8') as f:
        json.dump(meta, f, ensure_ascii=False, indent=1, sort_keys=True)
    print('ok', snap)


def main() -> None:
    if len(sys.argv) > 1 and sys.argv[1] == '--target':
        target = sys.argv[2]
        del sys.argv[1:3]
        if target != 'kenpo':
            raise SystemExit('知らない範囲：' + target)
        tmp = sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(prefix='lawgraph-')
        os.makedirs(tmp, exist_ok=True)
        try:
            fetch_kenpo(tmp)
        finally:
            if len(sys.argv) <= 1:
                shutil.rmtree(tmp, ignore_errors=True)
        return
    tmp = sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(prefix='lawgraph-')
    os.makedirs(tmp, exist_ok=True)
    os.makedirs(SNAP, exist_ok=True)
    meta = {'source': 'e-Gov 法令 API v2（https://laws.e-gov.go.jp/api/2/）', 'license': '公共データ利用規約（PDL1.0）。法令の本文は著作権法13条により権利の目的とならない',
            'laws': {}, 'ordinances': {}}
    structs, orders = {}, {}
    try:
        for lid, name in list(STRUCT_LAWS.items()) + list(ORDINANCES.items()):
            path = os.path.join(tmp, lid + '.xml')
            get(API % lid, path)
            root = ET.parse(path).getroot()
            inf = info(root)
            if inf['title'] != name:
                raise SystemExit('法令名が合わない：%s %s != %s' % (lid, inf['title'], name))
            if lid in STRUCT_LAWS:
                meta['laws'][lid] = inf
                structs[lid], orders[lid] = struct_index(root)
            if lid == MAIN:
                mp = main_provision(root)
                parent = {c: p for p in root.iter() for c in p}
                arts = list(mp.iter('Article'))
                nums = [a.get('Num') for a in arts]
                i, j = nums.index(MAIN_RANGE[0]), nums.index(MAIN_RANGE[1])
                pick = arts[i:j + 1] + [arts[nums.index(x)] for x in EXTRA]
                out = ET.Element('LawgraphSnapshot', {'LawId': lid, 'RevisionId': inf['revision_id'], 'Title': inf['title'], 'LawNum': inf['law_num']})
                for a in pick:
                    path_el = []
                    n = a
                    while n in parent and parent[n].tag != 'MainProvision':
                        n = parent[n]
                        t = [c for c in n if c.tag.endswith('Title')]
                        path_el.append('%s:%s:%s' % (n.tag, n.get('Num') or '', (t[0].text or '').strip() if t else ''))
                    wrap = ET.SubElement(out, 'Pick', {'Path': '|'.join(reversed(path_el)), 'Role': 'extra' if a.get('Num') in EXTRA else 'main'})
                    wrap.append(compact(a))
                ET.ElementTree(out).write(os.path.join(SNAP, lid + '.sel.xml'), encoding='utf-8', xml_declaration=True)
            if lid in ORDINANCES:
                # 委任の逆引き：「法第…条」で本法の範囲の条を引く文の位置
                rows = []
                sys.path.insert(0, HERE)
                from lawgraph_lib import kanji_to_int
                rx = re.compile(r'(?<![一-龥ぁ-んァ-ヶ])法第([一二三四五六七八九十百千]+)条((?:の[一二三四五六七八九十]+)*)((?:第[一二三四五六七八九十]+項)?(?:第[一二三四五六七八九十]+号(?:の[一二三四五六七八九十]+)*)?)')
                for a in main_provision(root).iter('Article'):
                    for p in a.findall('Paragraph'):
                        txt = re.sub(r'\s+', '', ''.join(p.find('ParagraphSentence').itertext()) + ''.join(''.join(it.itertext()) for it in p.findall('Item')))
                        hits = sorted(set(m.group(0) for m in rx.finditer(txt) if 199 <= kanji_to_int(m.group(1)) <= 213))
                        if hits:
                            rows.append({'art': a.get('Num'), 'para': p.get('Num'), 'caption': (a.findtext('ArticleCaption') or '').strip(),
                                         'cites': hits, 'says_delegated': bool(re.search(r'(?:法務省令|政令)で定める', txt))})
                meta['ordinances'][lid] = dict(info(root), reverse_cites=rows)
        with open(os.path.join(SNAP, 'struct.json'), 'w', encoding='utf-8') as f:
            json.dump({'struct': structs, 'order': orders}, f, ensure_ascii=False, separators=(',', ':'), sort_keys=True)
        with open(os.path.join(SNAP, 'meta.json'), 'w', encoding='utf-8') as f:
            json.dump(meta, f, ensure_ascii=False, indent=1, sort_keys=True)
        print('ok', SNAP)
    finally:
        if len(sys.argv) <= 1:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__':
    main()
