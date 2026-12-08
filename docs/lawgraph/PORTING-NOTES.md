# lawgraph の移植メモ（Python → 別のチャットで作っている「自己修復性・変動性をもった Python 類似の言語」）

所有者の追加の条件（2026-12-07）：あとで lawgraph をその言語に移す。いまは Python で作れるところまで作る。
言語の仕様はここでは分からないので、決め打ちせず「必要な能力」として書く。設計の全体は `LAWGRAPH-DESIGN-2026-12.md`。

## 1. 方針：データとスキーマが主役、コードは薄い変換層

- **言語に依存しないもの（そのまま持っていく）**
  - データ：`tools/lawgraph/data/snapshot/`（入力）・`data/out/`（出力）・`data/annot/`（L2〜L6 の注記）
  - 形：`tools/lawgraph/schema/*.schema.json`（JSON Schema 2020-12 の部分集合）
  - 規則：`tools/lawgraph/rules/l1-rules.json`（参照の型・列挙の接続詞・関係の判定・読み替えの型・定義語の型・法令名・委任先の候補・枝番の隣の規則）
  - 正解：`tools/lawgraph/tests/golden.json`（人が読んで決めた正解 37 件と、出力の正準形の sha256 3 つ）
- 範囲の表：`tools/lawgraph/targets.json`（範囲ごとの法令 ID・snapshot・出力・規則の表の並び・正解。既定は会社法）。日本国憲法（2026-12-08）は `rules/l1-rules.kenpo.json` を基の表に重ねる（重ね方は `lawgraph_lib.load_rules` の説明。基の表は変えない）。憲法の出力は `data/out/kenpo/`（l0・l1・defs に加えて `concepts.json`＝概念の語の出どころ）、正解は `tests/golden.kenpo.json`
- **移すもの（薄い層）**：`lawgraph_lib.py`（444 行）・`build.py`（369 行）・`check.py`（275 行）・`fetch_egov.py`（143 行。ネットワーク）。標準ライブラリだけ（`re`・`json`・`xml.etree`・`hashlib`・`urllib`）。メタクラス・デコレータ・動的な import・numpy は使っていない。
- **副作用の境界**：ネットワークは `fetch_egov.py` だけ。ファイルの読み書きは各スクリプトの `main()` と `load()` だけ。それ以外の関数は入力から出力を返す（例外：§3 の `Ctx`）。

## 2. データ形式の仕様（要約。正は schema と rules）

| ファイル | 中身 | 形 |
|---|---|---|
| `snapshot/417AC0000000086.sel.xml` | e-Gov の標準法令 XML から抜いた条（`<Pick Path="Part:2:第二編　株式会社|…" Role="main|extra"><Article …>`） | XML（e-Gov の要素名のまま） |
| `snapshot/struct.json` | `{"struct": {法令ID: {条: [[号の番号…], ただし書の有無 0/1] の並び}}, "order": {法令ID: [条番号…]}}`（本則だけ） | JSON |
| `snapshot/meta.json` | 法令の版（`revision_id` など）と、下位法令の逆引き `reverse_cites`（`{art, para, caption, cites: ["法第二百一条第五項"…], says_delegated}`） | JSON |
| `out/l0.json` | 節点（法令・構造・条・項・号）。`schema/l0.schema.json` | JSON |
| `out/l1.json` | 辺・読み替え・展開・委任の逆引きの表。`schema/l1.schema.json` | JSON |
| `out/defs.json` | 定義語・範囲・使われる節点 | JSON |
| `annot/*.annot.json` | L2〜L6 の主張・出典・queue。`schema/annot.schema.json` | JSON |

ID の文法（正規表現）：
```
法令      jplaw:[0-9A-Z]{15}
構造      <法令>(/(part|ch|sec|subsec|div)[0-9_]+)*
前文      <法令>/preamble(/p[0-9]+)?        （憲法。条ではないので split_id は null を返す。build は前文の段落を「条なし」の文脈で読む）
条項号    <法令>/a[0-9_]+(/p[0-9]+(/i[0-9_]+)?)?
文の部分  #(proviso|main|pillar|first|second)
版        <ID>@[0-9]{8}
```
条番号は「条の三」を `_3` で、並べ順は `_` で区切った整数の組（`art_key`）。

出力の正準形：キーを Unicode の符号位置の順に並べ、区切りの空白なし（`,` と `:`）、非 ASCII をエスケープしない UTF-8。この形の sha256 が `tests/golden.json` の `canonical_sha256` と一致すれば、出力は全部同じ（字下げつきのファイルのバイトは言語の JSON 書き出しで変わりうるので、比べるのは正準形）。いまの値：l0 `797ecdc0…`・l1 `4fe45546…`・defs `b437fed1…`。

## 3. 関数の契約（入力・出力・前提）

### lawgraph_lib.py

| 関数 | 入力 | 出力 | 契約 |
|---|---|---|---|
| `kanji_to_int(s)` | 漢数字（〇零一〜九・十百千）か算用数字の文字列 | 整数／無効なら null | 「二百十三」→213、「千五十」→1050、「十」→10。位取りの「二〇」型は扱わない（注：`tools/legal-index/law-index-core.js` の `kanjiToInt` は「二〇」型と「元」も読む。違いがある） |
| `num_with_no(main, subs)` | 主の漢数字と「の」の後の漢数字の並び | `"213_3"` | 純 |
| `node_id(law, art, p, i, sub, part)` 他 | ID の部品 | ID 文字列 | 純。`split_id` と往復で一致 |
| `art_key(a)` | `"213_3"` | `(213, 3)` | 純。条の並べ順 |
| `load_rules(path)` | 規則の表のパス | dict | 境界（読み込み） |
| `compile_patterns(rules, law_names)` | 規則・法令名の並び | 正規表現の並び（表の順） | 純。`{NUM}` などの断片を最大 4 段まで埋める。名前つきの組は Python の `(?P<x>…)` |
| `_scan(rxs, text)` | 正規表現の並び・文 | 当たりの列 | 純。左から。同じ位置なら長いほう、同じ長さなら表の先のほう。重ならない |
| `quoted_spans(text)` | 文 | `[(start, end)]` | 純。「」の入れ子を数える。最外の範囲だけ |
| `paren_spans(text)` | 文 | `[{start,end,depth}]` | 純。（）の入れ子。`start,end` の順に並べる |
| `Ctx` | 法令・条・項・号 | 状態 | **唯一の可変の状態**。`last`（直前の参照）・`last_art`（直前に「条」の字で引いた条）・`last_law`（直前の他法令）。移植では「状態を受け取り、新しい状態を返す」畳み込み（fold）にするとよい |
| `parse_refs(text, ctx, law_names, struct, order, rules)` | 文・文脈・法令名→ID・構造の索引・条の並び・規則 | 参照の列（`start,end,surface,kind,targets[{law,art,para,item,part,each}],status,method,confidence,alternatives?`） | 文脈 `ctx` を更新する（上記）。「」の中は飛ばす。範囲は展開して返す。決まらないものは `status: unresolved`（推測で埋めない） |
| `expand_range(a, b, struct, order)` | 範囲の両端 | 展開した並び／null | 純。同じ水準（号・項・条）だけ |
| `normalize_target(t, struct)` | 行き先 | 行き先 | 純。1 項だけの条の「第N号」は第 1 項の号に |
| `exists_in_struct(t, struct)` | 行き先 | true／false／null（その法令の索引が無い） | 純 |

### build.py

| 関数 | 契約 |
|---|---|
| `build_l0(root, meta)` | XML の木→節点の表（ID→節点）。同じ ID が違う中身で 2 回出たら止める |
| `build_l1(nodes, struct, order, meta)` | 節点→辺・読み替え・委任の逆引き。項ごとに新しい `Ctx` を作り、項の文→各号の文の順に `parse_refs` を通す |
| `classify(sent_text, end, rules)` | 参照の群の後ろの文字→関係。規則の表の上から順に最初に当たったもの |
| `yomikae_pairs(text, refs)` | 文→読み替えの組（2 つの型）。locus は「中」の直前の参照の群 |
| `substitute(text, subs)` | 同時の置き換え（置き換えた文字は再び置き換えない・長い語を先に）。`(新しい文, 各語の回数)` |
| `expand(nodes, edges, yomikae)` | 準用・読み替え適用の辺→対象の各項・各号の読み替え後の文 |
| `defs(nodes)` | 定義語（2 つの型）と範囲と使われる節点 |
| `main()` | 境界。出力はキーを並べ、時刻や乱数を入れない |

### check.py

`validate(x, schema, root)` は JSON Schema の部分集合（type・required・properties・additionalProperties・enum・const・pattern・items・minItems・$ref）。移植先に JSON Schema の検証器があればそれに置き換えてよい（部分集合の範囲で結果が同じこと）。

## 4. 不変条件（移植後も必ず守る）

1. **参照が全部解決する**：`status` は `resolved` だけ。例外は委任（`kind: delegation`）の `candidates`。行き先の ID は L0 か構造の索引に実在する。
2. **ID の一意**：節点・辺・読み替え・注記の ID はそれぞれ重複しない。
3. **再実行同一**：同じ snapshot・rules からは、正準形が同じ出力。時刻・乱数・辞書の順序に依存しない（辞書を回すときは必ず並べる）。
4. **読み替えはすべて当たる**：読み替えの「A」は、対象の条文（locus とその下の号）に 1 回以上ある。
5. **推測で埋めない**：決まらないものは `unresolved`／`candidates`／`heuristic`＋`alternatives`／注記の `queue`。
6. **注記の出典**：主張は出典 1 つ以上。判例は courts.go.jp の URL・事件番号・照合の記録。学説は提唱者と書誌。`span_text` は L0 の本文にある。queue は LABA に出さない。

## 5. テストの期待値（ゴールデン）

- `tests/golden.json`：参照 28・委任 4・読み替えの展開 2・定義語 3・正準形の sha256 3。
- 移植の合格：移植先で `build` → `check` を走らせ、`check.py` と同じ検査がすべて合格し、正準形の sha256 が 3 つとも一致すること。sha256 が合わないときは、ゴールデンの個別の項目のどれが違うかで原因を絞る（参照の解決・関係の判定・読み替え・定義語）。
- 落ちることの確かめ（Python 版で確認済み）：`data/out/l1.json` の行き先を存在しない項に変え、状態を unresolved にすると、検査は「行き先が実在しない」「参照が解決しない」「再実行同一でない」で落ちた。移植先でも同じ壊し方で落ちることを確かめる。

## 6. 移植先の言語に必要な能力（決め打ちしない）

- Unicode の文字列（日本語）と、名前つきの組・後読み否定（`(?<![…])`）・先読み否定（`(?!…)`）のある正規表現。無ければ、規則の表の型を小さな字句解析器に置き換える（その場合も表の `id` ごとに同じ当たり方をすること）。
- XML の読み込み（要素・属性・テキストの連結）。`fetch` の段だけ。
- JSON の読み書き（キーの順序を指定できる書き出し）と sha256。
- 整数の組の比較（条の並べ順）。
- HTTP の GET（`fetch` の段だけ。境界に閉じ込める）。
- 状態の受け渡し（`Ctx` の畳み込み）。

## 7. 「自己修復」を活かせそうな所（案）

| 起きること | いまの Python 版の振る舞い | 自己修復の案（必要な能力） |
|---|---|---|
| **改正で参照が壊れる**（条の削除・繰り下げ・枝番の挿入で「前条」の行き先が変わる） | 新しい版で build すると、`unresolved` や `heuristic`（枝番の隣）が増え、検査で落ちる | 前の版の辺と新しい版の辺を ID で突き合わせ、行き先が消えた辺について①改正法令の改め文（「第二百三条を第二百三条の二とし…」）から対応表を作る ②本文の類似度で移った先を探す ③候補を `alternatives` に入れて人の確認へ。**自動で行き先を書き換えて合格にはしない**（確度を下げて残す）。能力：版の差分・類似度・候補の提示 |
| **解釈の出典が消える・変わる**（courts.go.jp の URL が変わる、判例の書誌の訂正） | 注記の検査は URL の形と照合の記録を見るだけ。リンク切れは見ていない | 定期の照合（Laba の case_verify_citation 相当）で `no_match` になったら、同じ日・同じ事件番号の候補から自動で探し直し、見つかれば `verified_via` に経緯を書いて差し替え、見つからなければ主張を queue に戻す（LABA から外れる）。能力：外部の照合の呼び出し・注記の状態の遷移 |
| **法令の版が進む**（毎月の改正） | `basis_revision` と L0 の版が違うと検査が注記を出す | L0 を作り直し、注記の `span_text` がまだ本文にある主張は `basis_revision` を進め、無くなった主張だけを `review.status: needs_review`（新設）にする。能力：版の追従・部分の再確認 |
| **規則の表の穴**（新しい書き方の参照） | `unresolved` として出る | 落ちた参照の表記を集め、規則の表への追加案（型と正解の例）を作る。採用は人が決め、採用したらゴールデンに例を足す。能力：失敗の集計・規則の提案 |
| **読み替えが当たらない**（改正で読み替えの元の語が消えた） | 検査で落ちる | 読み替える側・読み替えられる側のどちらが改正されたかを版の差分で見て、どちらの改正漏れかの候補を出す（法令の側の誤りの可能性も含めて人へ） |

自己修復の決まり（どの案にも共通）：**直した結果は、元の値・直した理由・確度を残す**（黙って書き換えない）。確度は下がる方向にだけ自動で動かし、上げる（reviewed にする）のは人。

## 8. まだ移植の準備ができていない所

- `Ctx` が可変（§3）。畳み込みに直すのは移植のときでよい（Python 版で直すと出力が変わらないことの確かめが要る）。
- `build.py` の `build_l1` は長い（約 90 行）。移植のときに「1 文を処理する関数」と「項を処理する関数」に分けるとよい。
- 正規表現の名前つきの組は Python の書き方（`(?P<x>…)`）で表に入っている。ECMAScript などに移すときは `(?<x>…)` に直す（表の注に書いた）。
