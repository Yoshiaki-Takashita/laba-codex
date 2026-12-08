# データの使用許諾（LICENSE-DATA）

決めた日：2026-12-08（所有者の「任せます」を受け、README の案のとおりに決めた。経緯は README の「ライセンス」）。
これは使用許諾の説明で、法的助言ではない。

## 1. どのファイルがどの許諾か

| 区分 | 道 | 許諾 |
|---|---|---|
| コード | `tools/lawgraph/*.py`・`sengu-proto/cells/*.py`・`sengu-proto/protocol/*.py` | MIT（[LICENSE](LICENSE)） |
| 規則・形・正解（人が作った表） | `tools/lawgraph/rules/`・`tools/lawgraph/schema/`・`tools/lawgraph/tests/`・`tools/lawgraph/targets.json` | MIT（コードの一部として扱う） |
| 注記データ（L2〜L6） | `tools/lawgraph/data/annot/` | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/deed.ja) |
| e-Gov 由来のデータ（L0・L1 とその入力） | `tools/lawgraph/data/snapshot/`・`tools/lawgraph/data/out/` | 公共データ利用規約（第 1.0 版。PDL1.0）に従う（下の 2） |
| 実行の結果 | `sengu-proto/results/` | CC BY 4.0（中の条文の文言は e-Gov 由来で、下の 2 に従う） |
| 文書 | `README.md`・`docs/` | CC BY 4.0 |

- CC BY 4.0 の表示の例：「laba-codex contributors『laba-codex』注記データ（CC BY 4.0）https://github.com/Yoshiaki-Takashita/laba-codex」。変えたときは、変えたことを書く。
- 注記データ（L2〜L6）は**未確認を含む**（`review.status` が `reviewed` のものだけを通常の根拠にする）。許諾は内容の正しさを保証しない（CC BY 4.0 の無保証の定めのとおり）。

## 2. e-Gov 由来のデータ

- 出典：e-Gov 法令検索（デジタル庁）の法令データ（法令 API v2・https://laws.e-gov.go.jp/）。取った版は各ファイルの `revision`／`meta.json` の `revision_id`。
- 利用の条件：e-Gov のデータは公共データ利用規約（第 1.0 版・https://www.digital.go.jp/resources/open_data/public_data_license_v1.0 ）に従う。同規約は、以前の政府標準利用規約の後継で、CC BY 4.0 と互換と書かれている（2026-12-08 にデジタル庁の規約の本文を確かめた）。
- 法令の本文は、著作権法 13 条 1 号により著作権の目的とならない。
- 出典の書き方（同規約の記載例に合わせる）：
  - そのまま使うとき：「出典：e-Gov 法令検索（https://laws.e-gov.go.jp/law/<法令ID>）、PDL1.0（https://www.digital.go.jp/resources/open_data/public_data_license_v1.0）」
  - 加工したもの（L0 の構造化・L1 の参照の辺・概念の語の出どころなど）を使うとき：上の出典に加えて「laba-codex contributors が e-Gov 法令検索のデータを加工して作成」と書く。
- e-Gov や国が、加工したデータの内容を保証しているかのように書かない。

## 3. 判例・学説の扱い（注記データの中）

- 判例：裁判所ウェブサイト（https://www.courts.go.jp/）の事件番号・裁判所・年月日・事件名・判例集の書誌・URL と、要旨の骨子を**自分の言葉で短く**（検査で 200 字まで）だけ持つ。判示事項・裁判要旨・判決文を写さない（判決は著作権法 13 条 3 号の対象だが、判示事項・裁判要旨は裁判所の編集で、扱いが同じかは不明なので写さない方針）。
- 学説：説の名前・主張の骨子（自分の言葉）・提唱者・文献の書誌だけ。教科書・注釈書（コンメンタール）・論文の文を写さない。提唱者と書誌を確かめていない説は `queue` に置き、骨子も書かない。
- これらの方針は CC BY 4.0 で配る注記データの中身の決まりで、引いた判例・文献そのものの権利を laba-codex が持つわけではない。
