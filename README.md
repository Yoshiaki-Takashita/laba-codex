# laba-codex

日本の法令を、条文の本文だけでなく「参照・要件と効果・概念・解釈・類推・射程」まで、機械が読める論理体系（法令グラフ）として持つためのデータとツール。LABA / ReportKiller（GNOTO の法学ノート・レポート機能）が根拠づけに使うための**知識の層**で、Laba 拡張機能（laba-plugin）とは別のシステムです。

- 設計：[docs/lawgraph/LAWGRAPH-DESIGN-2026-12.md](docs/lawgraph/LAWGRAPH-DESIGN-2026-12.md)
- 他の言語への移植用の仕様：[docs/lawgraph/PORTING-NOTES.md](docs/lawgraph/PORTING-NOTES.md)
- ツール：`tools/lawgraph/`（`python3 tools/lawgraph/check.py` で全部の範囲を検査。範囲の表は `tools/lawgraph/targets.json`）

## 現状（2026-12-08）
| 範囲 | L0（本文と構造）・L1（参照）＝自動生成 | L2〜L6（出典と確度つきの見本） |
|---|---|---|
| 会社法 199〜213 条の 3（＋準用の試験用 220・293 条） | 節点 186・参照 275（解決 272・委任先が決まらない 3）・読み替え 10 組 | claims 11・queue 4 |
| **日本国憲法**（前文 4 段落と全 103 条・11 章） | 節点 297・参照 73（解決 38・「法律でこれを定める」などの委任先が決まらない 35）・概念の語の出どころ 47（公共の福祉・〜に反する・保障する など） | 9・13・14・21・25・29 条の claims 13（判例 6 件は裁判所ウェブサイトで照合済み）・queue 11（学説はすべて queue） |

- 憲法の取り込み：`python3 tools/lawgraph/fetch_egov.py --target kenpo` → `python3 tools/lawgraph/build.py --target kenpo`（出力は `tools/lawgraph/data/out/kenpo/`）。憲法に固有の規則は `rules/l1-rules.kenpo.json`（前文・「但書」・「この憲法」・縦書きの「左の」・法律への委任・「前条第一項の規定を準用する」・「第三十三条の場合を除いては」・概念の語の表）。基の表 `rules/l1-rules.json` は変えていない（会社法の出力はバイト単位で前と同じ）。
- Sengu の試作：`sengu-proto/cells/kenpo.py`（56 条・59 条・96 条の議決の数。法則 8 つを証明）。

## 方針
- 各項目に**出典と確度**を付ける。出典の無い解釈は `queue` に置き、根拠として使わない。分からないことは「不明」。
- 判例は事件番号・書誌・出典 URL と、自分の言葉での要旨の骨子だけ。学説は説の名前・主張の骨子・提唱者と文献の書誌だけ。教科書・コンメンタール・論文の文章は複製しない。
- 解釈の層（L2〜L6）は**未確認を含む**。確認済みの印があるものだけを通常の根拠として扱う。

## ライセンス（決定・2026-12-08）
- コード：MIT（[LICENSE](LICENSE)。著作権者は「laba-codex contributors」）
- 注記データ（L2〜L6・`tools/lawgraph/data/annot/`）・文書：CC BY 4.0
- e-Gov 由来のデータ（L0・L1 とその入力）：公共データ利用規約（第 1.0 版・PDL1.0。政府標準利用規約の後継で CC BY 4.0 と互換）に従う
- どのディレクトリがどの許諾か・出典の書き方・判例と学説の扱いは [LICENSE-DATA.md](LICENSE-DATA.md)

経緯：2026-12 の試作のときは「未決（案：コード MIT・注記データ CC BY 4.0・e-Gov 由来は政府標準利用規約）」としていた。所有者が「任せます」と言ったので（2026-12-08）、案のとおりに決めた。案の「政府標準利用規約」は、e-Gov がいま示す公共データ利用規約（PDL1.0。2024-07-05 制定）に置き換わっているので、その名で書いた（中身の方向は同じ）。

## 元
Kohei-Wada/houritsu（改正履歴の git 化）などを参考にし、解釈・学説・類推・射程の層を足す試み。
