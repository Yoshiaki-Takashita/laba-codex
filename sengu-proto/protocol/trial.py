"""Sengu × lawgraph の試作を、最初から最後まで走らせる（作る側。z3 を使う）。

    PYTHONPATH=<pylibs>:<aegis-x>/sengu python3 trial.py <作業の置き場（/dev/shm の下）> <laba-codex の道>

作業の置き場に、台帳・束・検証の結果を書く。鍵は、この実行の中でメモリに作るだけ（ファイルに書かない。公開鍵だけを書く）。
最後に、要約（summary.json）を作業の置き場に書く。リポジトリへは、人（または担当）が要るものだけを写す。
"""
import copy
import hashlib
import json
import os
import re
import subprocess
import sys
import time

from sengu import checker, derive, evidence, guard, laws, ledger, mend, proofs, runtime, sym

WORK, REPO = sys.argv[1], sys.argv[2]
PROTO = os.path.join(REPO, "sengu-proto")
CELLS = os.path.join(PROTO, "cells")
REV1 = "417AC0000000086_20260812_508AC0000000064"          # e-Gov の版（lawgraph の basis_revision と同じ）
REV2 = "TEST-FICTIONAL-REVISION-0001"                     # 架空の版（試験のためだけ。実在の改正ではない）
LAW = "jplaw:417AC0000000086"
SUMMARY = {"版": REV1, "架空の版": REV2}
os.makedirs(WORK, exist_ok=True)


def read(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


def dump(name, obj):
    with open(os.path.join(WORK, name), "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1, sort_keys=True)
        f.write("\n")
    return os.path.join(WORK, name)


def prove(src, label, timeout=10.0):
    res = checker.check(src)
    assert res.ok, res.rejects
    t0 = time.time()
    vs = laws.prove_all(res.cells, src, timeout=timeout)
    b = proofs.bundle(res.cells, src, vs, (), timeout=timeout, name=label)
    rows = [{"法則": v.name, "判定": v.status, "秒": round(v.seconds, 2), "反例": v.counterexample if v.status == laws.REFUTED else None,
             "根拠": v.note} for v in vs]
    return res.cells, b, rows, round(time.time() - t0, 1)


def register(led, cells, names, rev, about):
    """保守者の承認：セルの正準形を、条文の版と条項の ID つきで登録する。"""
    for n in names:
        led.append("承認", {"セル": n, "ハッシュ": derive.digest(cells[n]), "版": rev, "条項": about,
                          "根拠": "保守者が、セルの直し方（説明文に書いた選択）と法則を読んで承認した（この試作では、試験の手順が保守者の鍵で署名）"})
        led.append("正準形の登録", {"セル": n, "種類": "cell", "ハッシュ": derive.digest(cells[n]), "版": rev, "条項": about})


def alb(claim, about, rev, name, src, args, b, led, variants={}):
    cells = checker.check(src).cells
    out = runtime.observe(runtime.load(src)[name], tuple(args))
    return {"形式": "laba-alb/v0", "主張": {"claim": claim, "about": about, "版": rev},
            "セル": {"名前": name, "ソース": src, "ソースの sha256": hashlib.sha256(src.encode()).hexdigest(),
                    "正準形": derive.digest(cells[name])},
            "評価": {"入力": list(args), "出力": out[1] if out[0] == "値" else out[0]},
            "証明の束": b, "台帳": copy.deepcopy(led.records), "台帳の先頭": list(led.head()),
            "変種": [{"セル": cn, "ハッシュ": e["ハッシュ"], "ソース": e["ソース"]} for cn, es in variants.items() for e in es]}


def verify_in_other_process(path, pub):
    """別のプロセスで、ソルバー無しで確かめる（z3 を読み込めないようにした確認役）。"""
    env = dict(os.environ)
    t0 = time.time()
    p = subprocess.run([sys.executable, os.path.join(PROTO, "protocol", "alb_verify.py"), path, pub, "--json"],
                       capture_output=True, text=True, env=env)
    r = json.loads(p.stdout.strip().splitlines()[-1]) if p.stdout.strip() else {"判定": "失敗", "stderr": p.stderr[-800:]}
    r["プロセスの秒（起動を含む）"] = round(time.time() - t0, 2)
    r["終了コード"] = p.returncode
    if len(r.get("問題", [])) > 4:
        r["問題"] = r["問題"][:4] + [f"…ほか {len(r['問題']) - 4} 件"]
    return r


def plain_confirm(src_path, bundle_path):
    """Sengu の素の `確認`（署名の無い束だけを読む）。"""
    p = subprocess.run([sys.executable, "-m", "sengu", "確認", src_path, bundle_path], capture_output=True, text=True)
    return {"終了コード": p.returncode, "出力": p.stdout.strip().splitlines()[-1] if p.stdout.strip() else p.stderr[-300:]}


# ---------------------------------------------------------------- 0. 鍵と台帳
keys = ledger.Keys.generate()
led = ledger.Ledger.create(keys, {"用途": "LABA lawgraph × Sengu の試作（鍵はこの実行の中だけ）", "法令": LAW})
pub = keys.public()
dump("public-keys.json", pub)
VKEY = keys.derive_key()

# ---------------------------------------------------------------- 1. 3 つのセルを証明し、作成者が台帳に写す
srcs = {n: read(os.path.join(CELLS, n + ".py")) for n in ("k212", "refs", "renumber")}
cells, bundles = {}, {}
SUMMARY["証明"] = {}
for n, src in srcs.items():
    cells[n], bundles[n], rows, secs = prove(src, n + ".py")
    dump(f"{n}.bundle.json", bundles[n])
    wrote, skipped = proofs.write_bundle(led, cells[n], src, bundles[n])
    SUMMARY["証明"][n] = {"法則": rows, "秒": secs, "台帳に写した": wrote, "写さなかった": skipped}

# ---------------------------------------------------------------- 2. 保守者の承認（k212 と renumber だけ。refs は AI の下書きのまま）
A212 = f"{LAW}/a212/p1/i1"
register(led, cells["k212"], ["colluded", "liable_212_1_1", "diff_amount", "amount_212_1_1"], REV1, A212)
register(led, cells["renumber"], ["shift_insert", "shift_delete", "shift_ref", "shift_para", "ref_before"], REV1, LAW)

# ---------------------------------------------------------------- 3. 変種（作成者が導出・採用の規則で採否）と、番人の突き合わせ
pool = evidence.build_pool(cells["k212"], VKEY, want=3, ledger=led, seal_key=keys.seal_key())
SUMMARY["変種"] = {n: {"採用": len(v), "ハッシュ": [e["ハッシュ"][:16] for e in v],
                      "証人": [{k: e["証人"][k] for k in ("再生", "決定", "網羅", "標本")} for e in v]}
                  for n, v in pool["変種"].items()}
SUMMARY["変種の却下"] = len(pool["却下"])
dump("k212.pool.json", pool)
# 変種の 1 つを、実際の形として見せる
SUMMARY["変種の見本"] = {"diff_amount": pool["変種"]["diff_amount"][0]["ソース"] if pool["変種"]["diff_amount"] else None,
                       "amount_212_1_1": pool["変種"]["amount_212_1_1"][0]["ソース"] if pool["変種"]["amount_212_1_1"] else None}

g = guard.Guard(srcs["k212"], pool, VKEY, crosscheck=1.0, records=led.records, log=led)
answers = set()
for gen in range(6):
    g.epoch(gen)
    answers.add(g.call("amount_212_1_1", True, True, False, False, True, True, 60, 100))
before_fault = {"答え": sorted(answers), "出来事": list(g.events)}
for f in g._forms["diff_amount"][1:]:                       # 故障の注入（試験のため）：変種を「払込金額を返す」形に壊す
    f.fn = lambda paid_price, fair_value: paid_price
answers = []
for gen in range(6, 14):
    g.epoch(gen)
    answers.append(g.call("amount_212_1_1", True, True, False, False, True, True, 60, 100))
SUMMARY["番人"] = {"故障の前": before_fault, "故障の後の答え": answers,
                  "食い違いの出来事": [e for e in g.events if "食い違い" in str(e)][:4],
                  "状態": {k: {kk: (vv[:16] if isinstance(vv, str) else vv) for kk, vv in v.items()} for k, v in g.status().items()},
                  "台帳の番人の記録": sum(1 for r in led.records if r["kid"] == "番人")}

# ---------------------------------------------------------------- 4. 束（ALB）を作り、別のプロセスでソルバー無しで確かめる
args = [True, True, False, False, True, True, 60, 100]
good = alb("L2:a212-p1-i1", A212, REV1, "amount_212_1_1", srcs["k212"], args, bundles["k212"], led, pool["変種"])
good_p = dump("alb-k212-good.json", good)
SUMMARY["束"] = {"k212（承認済み）": verify_in_other_process(good_p, pub["保守者"])}
r_alb = alb("L1:resolve_local", f"{LAW}/a212/p2", REV1, "resolve_local", srcs["refs"],
            ["prev_para", (212000, 2, 0), (0, 0, 0), 2, 0], bundles["refs"], led)
SUMMARY["束"]["refs.resolve_local（未承認）"] = verify_in_other_process(dump("alb-refs-unreviewed.json", r_alb), pub["保守者"])
p_alb = alb("L1:prev_article", f"{LAW}/a213", REV1, "prev_article", srcs["refs"],
            [[211000, 212000, 213000, 213002, 213003], 213002], bundles["refs"], led)
SUMMARY["束"]["refs.prev_article（証明が限定）"] = verify_in_other_process(dump("alb-refs-bounded.json", p_alb), pub["保守者"])
n_alb = alb("L1:renumber", LAW, REV1, "shift_insert", srcs["renumber"], [213003, 212000, 1], bundles["renumber"], led)
SUMMARY["束"]["renumber.shift_insert（承認済み）"] = verify_in_other_process(dump("alb-renumber.json", n_alb), pub["保守者"])

# ---------------------------------------------------------------- 5. 改ざん：どれも落ちるか
tam = {}
t = copy.deepcopy(good); t["評価"]["出力"] = 100
tam["出力を 40→100 に"] = verify_in_other_process(dump("tamper-output.json", t), pub["保守者"])
t = copy.deepcopy(good); t["セル"]["ソース"] = t["セル"]["ソース"].replace("return max(fair_value - paid_price, 0)", "return fair_value")
t["セル"]["ソースの sha256"] = hashlib.sha256(t["セル"]["ソース"].encode()).hexdigest()
tam["セルの本体を書き換え（ハッシュも付け直す）"] = verify_in_other_process(dump("tamper-source.json", t), pub["保守者"])
t = copy.deepcopy(good)
i = next(k for k, r in enumerate(t["台帳"]) if r["type"] == "承認")
t["台帳"][i]["open"]["版"] = REV2
tam["台帳の承認の版を書き換え"] = verify_in_other_process(dump("tamper-ledger.json", t), pub["保守者"])
t = copy.deepcopy(good)
t["台帳"] = [r for r in t["台帳"] if not (r["type"] in ("承認", "正準形の登録") and r["open"].get("セル") == "amount_212_1_1")]
tam["承認の記録を抜く"] = verify_in_other_process(dump("tamper-drop.json", t), pub["保守者"])
evil = ledger.Keys.generate()                               # 鍵を丸ごと替えて、台帳を作り直す（攻撃者）
el = ledger.Ledger.create(evil, {"用途": "なりすまし"})
proofs.write_bundle(el, cells["k212"], srcs["k212"], bundles["k212"])
register(el, cells["k212"], ["amount_212_1_1"], REV1, A212)
t = copy.deepcopy(good); t["台帳"] = el.records
tam["別の鍵で台帳を丸ごと作り直す"] = verify_in_other_process(dump("tamper-rekey.json", t), pub["保守者"])
t = copy.deepcopy(good)
bad_v = next(v for v in t["変種"] if v["セル"] == "diff_amount")
bad_form = derive.from_source(cells["k212"], "diff_amount", bad_v["ソース"].replace("max(fair_value - paid_price,", "max(paid_price,"))
assert derive.digest(bad_form) != bad_v["ハッシュ"]
bad_v["ソース"], bad_v["ハッシュ"] = derive.source(bad_form), derive.digest(bad_form)
tam["変種を、同値でない形に差し替える（ハッシュも付け直す）"] = verify_in_other_process(dump("tamper-variant.json", t), pub["保守者"])
SUMMARY["改ざん"] = tam

# ---------------------------------------------------------------- 6. 誤った改正：法則が反例を出し、補修と承認で直る
wrong_src = srcs["k212"].replace("return max(fair_value - paid_price, 0)", "return paid_price")
assert wrong_src != srcs["k212"]
wrong_path = os.path.join(WORK, "k212_wrong.py")
with open(wrong_path, "w", encoding="utf-8") as f:
    f.write(wrong_src)
wcells, wb, wrows, _ = prove(wrong_src, "k212_wrong.py")
wb_path = dump("k212_wrong.bundle.json", wb)
proofs.write_bundle(led, wcells, wrong_src, wb)               # 作成者が、反例の記録も署名して残す
wrong = {"法則": [r for r in wrows if r["判定"] != "証明"]}
w_alb = alb("L2:a212-p1-i1", A212, REV2, "amount_212_1_1", wrong_src, args, wb, led)
wrong["束の確認"] = verify_in_other_process(dump("alb-k212-wrong.json", w_alb), pub["保守者"])
# 署名の無い束だけを書き換えた場合：素の `確認` は通ってしまうが、ALB の確認は、署名つきの台帳と突き合わせて落とす
fake = copy.deepcopy(wb)
for o in fake["法則"]:
    o["判定"] = "証明"
fake_path = dump("k212_wrong.fake.bundle.json", fake)
wrong["束だけ書き換え：素の確認"] = plain_confirm(wrong_path, fake_path)
t = copy.deepcopy(w_alb); t["証明の束"] = fake
wrong["束だけ書き換え：ALB の確認"] = verify_in_other_process(dump("tamper-unsigned-bundle.json", t), pub["保守者"])
# 補修：本体が「失われた」ものとして、法則と例から作り直す
t0 = time.time()
p = mend.synthesize(wcells, "diff_amount", seconds=120)
mend_res = {"提案": None}
if p is not None:
    mend_res = {"提案": p.source, "式の大きさ": p.size, "試した数": p.tried, "秒": round(time.time() - t0, 1),
                "法則": [[v.name, v.status] for v in p.verdicts],
                "元の正準形との同値（試験のために比べる。補修は元を読まない）": sym.equiv(cells["k212"], "diff_amount", p.cell)[0]}
    fixed_src = mend.approve(wcells, p, led)                  # 保守者の署名で、提案を正準形に
    fcells, fb, frows, _ = prove(fixed_src, "k212_fixed.py")
    proofs.write_bundle(led, fcells, fixed_src, fb)
    register(led, fcells, ["diff_amount", "amount_212_1_1"], REV2, A212)   # 新しい版で、保守者が確認し直す
    f_alb = alb("L2:a212-p1-i1", A212, REV2, "amount_212_1_1", fixed_src, args, fb, led)
    mend_res["直した後の法則"] = sorted({r["判定"] for r in frows})
    mend_res["直した後の束の確認"] = verify_in_other_process(dump("alb-k212-fixed.json", f_alb), pub["保守者"])
wrong["補修"] = mend_res
SUMMARY["誤った改正"] = wrong

# 補修の限界：法則が弱いと、元と違う関数が出る
weak = {}
base = srcs["k212"]
drop_law = base[base.index("@law\ndef effect_fills_the_gap"):base.index("@law\ndef full_requirements_give_the_effect")]
for label, s in (("effect_fills_the_gap を外す（例は残す）", base.replace(drop_law, "")),
                 ("effect_fills_the_gap と diff_amount の例を外す", re.sub(r"\n    >>> diff_amount\([^\n]*\n    \d+", "", base.replace(drop_law, "")))):
    c2 = checker.check(s).cells
    q = mend.synthesize(c2, "diff_amount", seconds=120)
    weak[label] = {"提案": q.source if q else None,
                   "元との同値": sym.equiv(cells["k212"], "diff_amount", q.cell)[0] if q else None}
SUMMARY["補修の限界"] = weak

# 補修できないセル（理由つき）
SUMMARY["補修できないセル"] = {n: (mend.synthesize(cells["k212"], n, seconds=20) is None) for n in ("colluded", "liable_212_1_1", "amount_212_1_1")}

# ---------------------------------------------------------------- 7. lawgraph のデータとの突き合わせ
l0 = json.load(open(os.path.join(REPO, "tools/lawgraph/data/out/l0.json"), encoding="utf-8"))
l1 = json.load(open(os.path.join(REPO, "tools/lawgraph/data/out/l1.json"), encoding="utf-8"))
nodes = l0["nodes"] if isinstance(l0, dict) and "nodes" in l0 else l0
RX = re.compile(r"^jplaw:417AC0000000086/a(\d+)(?:_(\d+))?(?:/p(\d+))?(?:/i(\d+))?")


def key(i):
    m = RX.match(i or "")
    if not m:
        return None
    return (int(m.group(1)) * 1000 + int(m.group(2) or 0), int(m.group(3) or 0), int(m.group(4) or 0))


nparas, nitems = {}, {}
for n in nodes:
    k = key(n.get("id"))
    if k and n.get("type") == "paragraph":
        nparas[k[0]] = max(nparas.get(k[0], 0), k[1])
    if k and n.get("type") == "item":
        nitems[(k[0], k[1])] = max(nitems.get((k[0], k[1]), 0), k[2])
rpy = runtime.load(srcs["refs"])
TAGS = {"前項": "prev_para", "次項": "next_para", "前号": "prev_item", "次号": "next_item"}
cmp = {"比べた": 0, "一致": 0, "食い違い": []}
for e in l1["edges"]:
    s = e.get("surface", "")
    tag = next((TAGS[w] for w in TAGS if s.startswith(w)), None)
    cur = key(e.get("from"))
    if tag is None or cur is None or e.get("status") != "resolved" or not e.get("targets"):
        continue
    if cur[1] == 0:
        cur = (cur[0], 1, cur[2])                              # 項の無い条は 1 項として扱う（lawgraph の L0 と同じ）
    r = rpy["resolve_local"](tag, cur, (0, 0, 0), max(nparas.get(cur[0], 1), cur[1]), max(nitems.get((cur[0], cur[1]), 0), cur[2]))
    want = key(e["targets"][0])
    got = (r[0], r[1], r[2]) if r[3] else None
    cmp["比べた"] += 1
    # Sengu の側は「前項」の部分だけを解く。続く「第二号」などは lawgraph の側の仕事なので、項までで比べる
    if got is not None and want is not None and got[0] == want[0] and got[1] == want[1] and (tag in ("prev_para", "next_para") or got[2] == want[2]):
        cmp["一致"] += 1
    else:
        cmp["食い違い"].append({"surface": s, "from": e.get("from"), "sengu": got, "lawgraph": e["targets"][0]})
SUMMARY["lawgraph の L1 との突き合わせ"] = cmp

npy = runtime.load(srcs["renumber"])
arts = sorted({key(t)[0] for e in l1["edges"] for t in e.get("targets", []) if key(t)} | {key(n["id"])[0] for n in nodes if key(n.get("id"))})
moved = [npy["shift_insert"](a, 212000, 1) for a in arts]
SUMMARY["繰り下げの試し（架空：212 条の後に 1 条を入れる）"] = {
    "条の数": len(arts), "動いた条": sum(1 for a, b in zip(arts, moved) if a != b),
    "順序を保った": all(x < y for x, y in zip(moved, moved[1:])), "例": [[a, b] for a, b in zip(arts, moved)][-5:]}

# ---------------------------------------------------------------- 8. 台帳の検証・lawgraph への取り込みの案
SUMMARY["台帳"] = {"記録の数": len(led.records), "検証": ledger.verify(led.records, maintainer=pub["保守者"]),
                  "役割ごと": {r: sum(1 for x in led.records if x["kid"] == r) for r in ("保守者", "作成者", "番人")},
                  "先頭": list(led.head())}
with open(os.path.join(WORK, "ledger.jsonl"), "w", encoding="utf-8") as f:
    f.write(led.dumps())
dump("summary.json", SUMMARY)
print(json.dumps({k: SUMMARY[k] for k in ("束", "改ざん")}, ensure_ascii=False, indent=1)[:6000])
