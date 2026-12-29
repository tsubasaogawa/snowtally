# 開発の手引き

snowtally のコードを直すときに読む。何をするアプリかと、デプロイの手順は `README.md` に、見た目の決まりは `DESIGN.md` にある。

## 前提

| 道具 | 用途 |
| --- | --- |
| uv | Python と依存の管理。Python 3.14 以上を自動で用意する |
| Terraform 1.16 以上 | デプロイ定義の検査とデプロイ |
| Chrome か chrome-headless-shell | 画面のスクリーンショット |

## ディレクトリ

```text
src/snowtally/
  jma.py        気象庁のページの取得と、降雪量の読み取り
  season.py     冬の範囲、取得する月、日別の系列。地点と平年値の定数
  fetcher.py    ページの組み立てと、S3 に置く Lambda のハンドラ
  page.html     ページのテンプレート
tests/          pytest と、気象庁のページを保存した fixtures
terraform/      デプロイ定義
```

`jma.py` の読み取りと `season.py` は、通信を使わない関数だけでできている。ロジックを足すときはこの 2 つに置き、`fetcher.py` は呼び出すだけにする。そうするとテストが fixtures と日付だけで書ける。

## データの流れ

1. `fetcher.build_page` が `season.months_to_fetch` で、冬の初めから前日の月までの月を決める。前日を基準にするのは、月の 1 日にはその月の表がまだ無く、取りに行くと読み取りが止まるためである
2. `jma.fetch_daily_page` で月ごとのページを取得し、`jma.parse_daily_snowfall` で日ごとの降雪量にする
3. `season.daily_series` が 10/01 からの配列にする
4. `fetcher.render` が `page.html` の `__DATA__` を JSON に置き換える
5. `fetcher.handler` が、できたページを S3 の `index.html` に置く

状態はどこにも持たない。毎回ひと冬ぶんを取り直すので、途中の月だけを取る処理や、前回の値との突き合わせは無い。S3 に置くのは全部の月を読み終えた後の 1 回だけで、途中で失敗すると前のページが残る。

集計と描画は `page.html` の JavaScript が行う。Python は日別の値を渡すだけである。

## 手元で動かす

```bash
PYTHONPATH=src uv run python -m snowtally.fetcher > /tmp/snowtally.html
```

`build_page` だけを呼ぶので、S3 にも AWS の認証情報にも触れない。気象庁へは月の数だけ取りに行く。

## テスト

```bash
uv run pytest
```

テストが見ているのは、ページの読み取り、冬と月の計算、JSON の埋め込み、S3 に置くときの引数である。S3 のクライアントは差し替えているので、実際に置けるかは apply しないと分からない。`page.html` の描画と操作には自動のテストが無く、下の手順で見て確かめる。

fixtures は取得した日の内容に依存し、テストはその値を期待している。既存のファイルは上書きせず、新しい月のページを別の名前で足す。

```bash
curl -s "https://www.data.jma.go.jp/stats/etrn/view/daily_s1.php?prec_no=14&block_no=47412&year=2027&month=1&day=&view=p4" -o tests/fixtures/daily_2027_01.html
```

## 画面を確かめる

`page.html` を直したら、ページを書き出し直し、幅 1280 と 390 でスクリーンショットを撮って見る。`chrome` の部分は、手元の Chrome か chrome-headless-shell のパスに置き換える。

```bash
chrome --headless --no-sandbox --hide-scrollbars --virtual-time-budget=6000 --window-size=1280,1750 --screenshot=shot-1280.png file:///tmp/snowtally.html
chrome --headless --no-sandbox --hide-scrollbars --virtual-time-budget=6000 --window-size=390,2000 --screenshot=shot-390.png file:///tmp/snowtally.html
```

`--virtual-time-budget` は、Web フォントの読み込みを待つために付ける。

通常の表示のほかに、次の 3 つの場合がある。`fetcher.render` に配列を渡して HTML をファイルに書き出すと、気象庁へ取りに行かずに見られる。

| 場合 | 渡す値 | 期待する表示 |
| --- | --- | --- |
| 観測値が無い | `fetcher.render(2026, [])` | 平年の線だけを出し、操作部と 4 行の数値を隠す |
| 500 cm を超える | `fetcher.render(2026, [3] * 212)` | 縦軸が 700 cm まで伸びる |
| うるう年 | `fetcher.render(2027, [3] * 213)` | 最後の日が 2028/04/30 になる |

## 気象庁のページの作りが変わったとき

読み取りは表の列の位置に頼っている。作りが変わると `ValueError` で止まり、Lambda がエラーになる。誤った値でページを作り直すことはせず、前のページが残る。

直す手順は次のとおり。

1. 変わった後のページを fixtures に足す
2. そのページを読むテストを書き、落ちることを確かめる
3. `jma.py` の `CELLS_PER_ROW`、`SNOWFALL_TOTAL_INDEX`、`_parse_value` のうち、該当する所を直す

降雪量の欄に知らない記号が来たときも同じ例外で止まる。記号の意味を気象庁の凡例で確かめてから、`_parse_value` に足す。

## 決まりごと

- **依存を足さない**: Lambda のコードは標準ライブラリと boto3 だけで書く。Terraform が `src` をそのまま zip にするため、ほかのパッケージを import すると Lambda で動かない。足すときは、zip の作り方から変える
- **コメント**: コードから読み取れることは書かない。理由や外部の仕様は docstring に書く
- **時刻**: 日付の判定は `season.today_jst` を通し、日本時間で行う。Lambda の時計は UTC である
- **取得の回数**: 1 回の起動で、冬の初めから前日の月までの月の数だけ気象庁へ取りに行く。最大は 7 回である。起動の回数を増やすときは、気象庁への負荷を考える
- **Lambda のタイムアウト**: 取得 1 回の待ちは 20 秒で、7 回分の 140 秒を超えるよう 180 秒にしてある。片方を変えたら、もう片方も合わせる

## Terraform

```bash
cd terraform
terraform fmt -check
terraform validate
```

`plan` と `apply` には AWS の認証情報が要る。流す前に `README.md` の「デプロイ」と「費用」を読む。
