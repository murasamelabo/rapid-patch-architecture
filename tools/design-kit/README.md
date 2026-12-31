# 設計キット

AI と人が、ヒアリングから構成案と評価までを進めるための道具である。決まりに従って決められることを計算し、書き忘れと矛盾を見つける。外部のパッケージは要らない。Python 3.9 以降で動く。

ふだんは、AI が [設計](../../skills/rapid-patch-design/SKILL.md) と [評価](../../skills/rapid-patch-review/SKILL.md) のスキルから呼ぶ。人が直接使ってもよい。

| コマンド | すること |
|---|---|
| `kit.py questions [answers.yaml]` | まだ答えのない質問を、理由と選択肢つきで出す |
| `kit.py check answers.yaml` | 答えの形と矛盾を確かめる |
| `kit.py propose answers.yaml --out <フォルダー>` | 構成案、構成図、`rapid-patch.yaml`、`policy/` を書き出す |
| `evaluate.py start <フォルダー> --out review.md` | 準拠検証を行い、評価の作業表を作る |
| `evaluate.py finish review.md` | 空の欄と、根拠のない判定を見つける |

## 試す

会議室の予約サイトの例から、構成案を作る。

```bash
python3 tools/design-kit/kit.py propose tools/design-kit/examples/reservation-site.yaml --out /tmp/room-booking
```

`/tmp/room-booking/proposal.md` と `architecture.svg` を開く。

## 決め方

| 決めること | もとにする答え |
|---|---|
| コアか補助か | そこだけが止まったとき、主な目的を果たせるか |
| 適用の方法 | 新旧の版を同時に動かせるか。分からなければ、動かせないものとして扱う |
| プロファイル | 部分の数と、データの重要度 |
| 足す部品 | サインインがあれば認証プロキシ、利用者のファイルを開くならサンドボックス |
| 代わりの方法 | 満たせない条件ごとに、[アプリを合わせきれない場合](../../README.md#アプリを合わせきれない場合) から選ぶ |

答えのない項目は初期値で組み立て、構成案の「確かめていないこと」に必ず書く。

## テスト

```bash
python3 -m unittest discover -s tools/design-kit/tests
```
