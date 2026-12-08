# sengu-proto：lawgraph の規則を Sengu で書く試作（2026-12）

結果と考察は [docs/lawgraph/SENGU-TRIAL-2026-12.md](../docs/lawgraph/SENGU-TRIAL-2026-12.md)。

Sengu（遷宮・仮称）は、AEGIS-X の中にある「Python の部分集合＋型と定義域の検査＋法則の Z3 による証明＋変種＋補修＋署名つきの台帳」の言語。
ここには **Sengu で書いたセル（.py）と、それを使う小さな道具と、実行の結果** だけを置く。**Sengu 本体のコードは写していない**（`PYTHONPATH` で参照する）。

| 道 | 中身 |
|---|---|
| `cells/k212.py` | 会社法 212 条 1 項 1 号の要件と効果（純関数）と法則 11 |
| `cells/refs.py` | 「前項」「同条」などの解決・前条・漢数字の読み取り（字の表を引数で受け取る）と法則 9 |
| `cells/kenpo.py` | 日本国憲法 56 条 2 項・59 条 1 項と 2 項・96 条 1 項の議決の数（過半数・三分の二以上・定足数・可否同数）と法則 8（2026-12-08） |
| `cells/renumber.py` | 改正の繰り下げ・削りによる参照の補正（整数の写像）と法則 8 |
| `protocol/alb_verify.py` | 検証つき根拠の束（ALB・仮称）を、**ソルバー無し**で確かめる側（z3 を読み込めなくしてから動く） |
| `protocol/trial.py` | 試作の全部を走らせる側（証明・台帳・承認・変種と番人・改ざん・誤った改正と補修・lawgraph との突き合わせ） |
| `protocol/to_lawgraph.py` | ALB の確認の結果を、lawgraph の注記（claims）に重ねる案（確度と review の写し方） |
| `results/kenpo.bundle.json` | `kenpo.py` の証明の束（署名なし。`python3 -m sengu 確認 sengu-proto/cells/kenpo.py sengu-proto/results/kenpo.bundle.json` でソルバーなしに確かめられる） |
| `results/` | 実行の結果（要約・証明の束・公開鍵・ALB の見本・lawgraph への重ね合わせの案）。秘密鍵は無い（実行の中のメモリだけ） |

## 走らせ方

ディスクを汚さないように、依存と作業の置き場は `/dev/shm`（RAM）に置く。

```sh
git clone --depth 1 https://github.com/Yoshiaki-Takashita/aegis-x /dev/shm/aegis-x        # Sengu 本体（参照するだけ）
TMPDIR=/dev/shm/tmp pip install --no-cache-dir --target /dev/shm/pylibs z3-solver cryptography
export PYTHONPATH=/dev/shm/pylibs:/dev/shm/aegis-x/sengu PYTHONDONTWRITEBYTECODE=1
python3 -m sengu 検査 sengu-proto/cells/k212.py --記録 /dev/shm/k212.bundle.json     # 1 ファイルずつの検査と証明
python3 -m sengu 検査 sengu-proto/cells/kenpo.py --記録 /dev/shm/kenpo.bundle.json   # 憲法（数秒）
python3 sengu-proto/protocol/trial.py /dev/shm/run .                                    # 全部（refs の証明に 3〜4 分）
python3 sengu-proto/protocol/to_lawgraph.py /dev/shm/run .                              # lawgraph への重ね合わせの案
```

`pip` と `python3` は同じ版（試作は Python 3.13.x・z3-solver 5.5.0・cryptography 51.0.1）。

## 決まりごと

- 要件と効果は**条文の文言だけ**から書く。判例・学説・解釈は入れない。文言から式に直すときに選んだこと（例：「差額」の向き）は、セルの説明文に「保守者の確認が要る点」として書く。
- 試験に使う改正（`TEST-FICTIONAL-REVISION-0001`）は**架空**。実在の改正ではない。
- 鍵はすべて試験用で、実行ごとにメモリの中で作り、捨てる。公開鍵だけを `results/public-keys.json` に残す。
