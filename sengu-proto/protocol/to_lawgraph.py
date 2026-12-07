"""ALB の確認の結果を、lawgraph の注記（claims）に重ねる案を作る（注記のファイルそのものは書き換えない）。

    python3 to_lawgraph.py <trial の作業の置き場> <laba-codex の道>

写し方（案）：
  - 確度（C3〜C0）は「主張の出典の強さ」なので、Sengu の証明では上げない。条文の文言（span_text）が C3 なら C3 のまま。
  - 代わりに、主張に `formal`（形式検証）の欄を足す：
      verified-reviewed   … 法則がすべて証明・台帳の署名が合う・保守者が条文の版つきで承認（＝「確認済み」）
      verified-unreviewed … 法則はすべて証明・署名も合うが、保守者の承認が無い（AI の下書き）
      partial             … 証明が限定・決まらず・古い（証明不足）
      refuted             … 反例がある、または改ざん・署名の不一致（不合格）
  - review（人の確認）との関係：保守者の承認（台帳の「承認」）は、review.status = reviewed の根拠に使える（by＝保守者の鍵の指紋・date＝記録の時刻）。
  - refuted のセルに結びついた計算は、LABA に出さない（C0 と同じ扱い：queue）。主張そのもの（文言の C3）は残る。
"""
import hashlib
import json
import os
import sys

WORK, REPO = sys.argv[1], sys.argv[2]
MAP = {"確認済み": "verified-reviewed", "未確認": "verified-unreviewed", "証明不足": "partial", "不合格": "refuted"}

summary = json.load(open(os.path.join(WORK, "summary.json"), encoding="utf-8"))
pub = json.load(open(os.path.join(WORK, "public-keys.json"), encoding="utf-8"))
annot = json.load(open(os.path.join(REPO, "tools/lawgraph/data/annot/kaisha-199-213_3.annot.json"), encoding="utf-8"))
claims = {c["id"]: c for c in annot["claims"]}
fp = hashlib.sha256(bytes.fromhex(pub["保守者"])).hexdigest()[:16]

rows = []
cases = dict(summary["束"])
cases["k212（誤った改正）"] = summary["誤った改正"]["束の確認"]
if summary["誤った改正"]["補修"].get("直した後の束の確認"):
    cases["k212（補修と承認の後）"] = summary["誤った改正"]["補修"]["直した後の束の確認"]
for label, r in cases.items():
    claim = r.get("主張", {}).get("claim")
    base = claims.get(claim)
    formal = MAP.get(r["判定"], "refuted")
    rows.append({
        "場合": label, "claim": claim, "cell": r.get("セル"), "版": r.get("主張", {}).get("版"),
        "ALB の判定": r["判定"], "formal": formal,
        "confidence（変えない）": base["confidence"] if base else "（lawgraph に対応する claim が無い：L1 の規則のセル）",
        "review の案": ({"status": "reviewed", "by": f"maintainer-key:{fp}", "basis": "Sengu の台帳の承認の記録"}
                       if formal == "verified-reviewed" else (base or {}).get("review", {"status": "unreviewed"})),
        "LABA に出すか": formal in ("verified-reviewed", "verified-unreviewed", "partial"),
        "LABA での書き方": {"verified-reviewed": "計算の根拠として断定してよい（法則：" + "・".join(r.get("法則", [])) + "）",
                         "verified-unreviewed": "計算は機械で検証済みだが、直し方は未確認（V1 相当：断定で書かない）",
                         "partial": "計算は使えるが、法則の一部が証明になっていない（V1 相当）",
                         "refuted": "出さない（queue）"}[formal],
    })
out = {"形式": "lawgraph/formal-overlay@0.1（案）", "注": "注記のファイルは書き換えていない。重ねる欄の案だけ。",
       "保守者の鍵の指紋": fp, "rows": rows}
with open(os.path.join(WORK, "lawgraph-formal-overlay.json"), "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=1)
    f.write("\n")
for r in rows:
    print(f"{r['場合']}: {r['ALB の判定']} → formal={r['formal']}  LABA に出す={r['LABA に出すか']}")
