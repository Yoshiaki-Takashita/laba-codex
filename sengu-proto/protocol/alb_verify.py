"""検証つき根拠の束（Attested Legal Bundle・仮称 ALB）を、ソルバー無しで確かめる側。

    python3 alb_verify.py <束.json> <信頼する保守者の公開鍵（16 進）> [--json]

z3 を読み込めないようにしてから動く（sys.modules["z3"] = None）。使う Sengu の部品は、検査器・正準形・膜・証明の記録の読み方・
台帳の署名の確かめだけ（Sengu 本体は PYTHONPATH で参照する。この試作は Sengu のコードを写していない）。

確かめること（どれか 1 つでも欠ければ「不合格」。署名と証明は合っていても、保守者の承認が無ければ「未確認」）：
  V1 セル  束のソースが検査器に通り、ハッシュが合い、名指しのセルの正準形が束の値と同じ。
  V2 台帳  連鎖・署名・役割の分離が合い、最初の記録の保守者の鍵が、信頼する鍵と同じ（丸ごとの書き直しの検出）。
  V3 証明  （反例なら「不合格」・限定／決まらず／古い／無いなら「証明不足」）そのセルを（直接・間接に）呼ぶ法則が、署名つきの台帳の上で、いまの対象について「証明」の仲間。
           署名の無い証明の束が、台帳と食い違っていないか（束だけを書き換えた場合の検出）。
  V4 承認  台帳に、保守者の署名で、このセルの正準形が登録され（最新の登録）、その登録の「版」が束の条文の版と同じ。
  V5 評価  入力を正準形で計算し直して、束の出力と同じ。台帳で採用された変種（N 版）でも同じ答えになる。
"""
import hashlib
import json
import sys
import time

sys.modules["z3"] = None                     # ソルバーを読み込めないようにする（読み込もうとすれば ImportError）

from sengu import canon, checker, derive, ledger, proofs, runtime  # noqa: E402

FORMAT = "laba-alb/v0"


def _laws_over(cells, name):
    """セル name を、直接・間接に呼ぶ法則の名前。"""
    return sorted(c.name for c in cells.values() if c.kind == "law" and c.origin is None and name in proofs.callees(cells, c.name))


def verify(b, maintainer):
    t0 = time.perf_counter()
    bad, notes, weak = [], [], []
    if b.get("形式") != FORMAT:
        return {"判定": "不合格", "問題": [f"形式が {FORMAT} でない"], "秒": 0.0}
    cell_part, claim = b["セル"], b["主張"]
    name, src = cell_part["名前"], cell_part["ソース"]
    # V1
    if hashlib.sha256(src.encode("utf-8")).hexdigest() != cell_part.get("ソースの sha256"):
        bad.append("V1 ソースのハッシュが合わない")
    res = checker.check(src)
    if not res.ok:
        return {"判定": "不合格", "問題": bad + ["V1 ソースが検査器に通らない"], "秒": time.perf_counter() - t0}
    cells = res.cells
    if name not in cells or canon.digest(cells[name]) != cell_part.get("正準形"):
        bad.append("V1 セルの正準形が束の値と違う（ソースが書き換えられた）")
    # V2
    recs = b.get("台帳", [])
    for seq, kind, why in ledger.verify(recs, maintainer=maintainer):
        bad.append(f"V2 台帳 {seq}［{kind}］{why}")
    # V3
    signed = [r for r in recs if r.get("type") == proofs.KIND and r.get("kid") == "作成者"]
    st = proofs.standing(cells, signed)
    over = _laws_over(cells, name)
    if not over:
        bad.append("V3 このセルを呼ぶ法則が 1 つも無い（証明の主張が無い）")
    for law in over:
        where, status = st.get(law, ("無い", None))
        if where == "反例":
            bad.append(f"V3 法則 {law}：署名つきの台帳の上で「反例」")
        elif where != "あり":
            weak.append(f"V3 法則 {law}：署名つきの台帳の上で「{where}」" + (f"（{status}）" if status else ""))
    unsigned = {o["法則"]: (o["対象"], o["判定"]) for o in b.get("証明の束", {}).get("法則", [])}
    for law in over:
        sig = [r["open"] for r in signed if r["open"].get("法則") == law and r["open"].get("対象") == proofs.subject(cells, law)]
        if law in unsigned and sig and (unsigned[law][0], unsigned[law][1]) != (sig[-1]["対象"], sig[-1]["判定"]):
            bad.append(f"V3 法則 {law}：署名の無い証明の束（{unsigned[law][1]}）が、署名つきの台帳（{sig[-1]['判定']}）と食い違う")
    # V4
    regs = [r["open"] for r in recs if r.get("type") == "正準形の登録" and r["open"].get("セル") == name]
    approved = bool(regs) and regs[-1].get("ハッシュ") == cell_part.get("正準形")
    with_rev = [o for o in regs if o.get("ハッシュ") == cell_part.get("正準形") and o.get("版") == claim.get("版")]
    if approved and not with_rev:
        notes.append("V4 保守者の登録はあるが、条文の版が束の版と違う（または版の記載が無い）")
    approved = approved and bool(with_rev)
    if not regs:
        notes.append("V4 保守者の登録が無い（AI の下書きのまま）")
    elif not approved and regs[-1].get("ハッシュ") != cell_part.get("正準形"):
        notes.append("V4 保守者が登録した正準形と、束のセルが違う")
    # V5
    ev = b.get("評価")
    if ev is not None:
        types = cells[name].types
        inputs = tuple(_arg(x, types[a]) for x, a in zip(ev["入力"], cells[name].args))
        py = runtime.load(src)
        got = runtime.observe(py[name], inputs)
        if got[0] != "値" or not runtime.same_value(got[1], _arg(ev["出力"], cells[name].ret)):
            bad.append(f"V5 正準形で計算し直すと {got}（束の出力 {ev['出力']}）")
        live, reach = ledger.adopted(recs), set(proofs.callees(cells, name))
        n_ok = 0
        for v in b.get("変種", []):
            cn = v.get("セル", name)
            if cn not in reach:
                continue
            if v["ハッシュ"] not in live.get(cn, set()):
                bad.append(f"V5 変種 {cn}:{v['ハッシュ'][:12]} は台帳で採用されていない")
                continue
            form = derive.from_source(cells, cn, v["ソース"])
            if derive.digest(form) != v["ハッシュ"]:
                bad.append(f"V5 変種 {cn}:{v['ハッシュ'][:12]} のハッシュが合わない")
                continue
            pv = runtime.load(derive.module_source(cells, {cn: form}))
            g2 = runtime.observe(pv[name], inputs)
            if g2 != got:
                bad.append(f"V5 変種 {cn}:{v['ハッシュ'][:12]} を使うと答えが {g2}（正準形は {got}）")
            else:
                n_ok += 1
        notes.append(f"V5 N 版：正準形と、台帳で採用された変種 {n_ok} 通り（呼ぶセルの変種を含む）が同じ答え")
    verdict = "不合格" if bad else ("証明不足" if weak else ("確認済み" if approved else "未確認"))
    return {"判定": verdict, "問題": bad + weak, "注記": notes, "法則": over, "セル": name, "主張": claim,
            "z3 を読み込んだか": "z3" in sys.modules and sys.modules["z3"] is not None, "秒": round(time.perf_counter() - t0, 4)}


def _arg(x, t):
    """JSON の値を、セルの型に合わせて直す（組は tuple、リストは list）。"""
    if isinstance(t, tuple) and isinstance(x, list):
        return tuple(_arg(e, u) for e, u in zip(x, t))
    return x


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8") as f:
        b = json.load(f)
    out = verify(b, sys.argv[2])
    if "--json" in sys.argv:
        print(json.dumps(out, ensure_ascii=False))
    else:
        print(f"判定：{out['判定']}（{out['秒']} 秒・z3 を読み込んだか：{out.get('z3 を読み込んだか')}）")
        for x in out.get("問題", []) + out.get("注記", []):
            print("  " + x)
    sys.exit({"確認済み": 0, "未確認": 1, "証明不足": 3}.get(out["判定"], 2))
