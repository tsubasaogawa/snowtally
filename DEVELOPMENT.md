# 開発の手引き

snowtally のコードを直すときに読む。何をするアプリかと、デプロイの手順は `README.md` に、見た目の決まりは `DESIGN.md` にある。

## 前提

| 道具 | 用途 |
| --- | --- |
| uv | Python と依存の管理。Python 3.14 以上を自動で用意する |
| Docker | 手元の DynamoDB Local |
| Terraform 1.16 以上 | デプロイ定義の検査とデプロイ |
| Chrome か chrome-headless-shell | 画面のスクリーンショット |

## ディレクトリ

```text
src/snowtally/
  jma.py        気象庁のページの取得と、降雪量の読み取り
  season.py     冬の範囲、取得する月、日別の系列。地点と平年値の定数
  store.py      DynamoDB の読み書き
  fetcher.py    取得用 Lambda のハンドラ
  web.py        表示用 Lambda のハンドラ
  page.html     ページのテンプレート
tests/          pytest と、気象庁のページを保存した fixtures
scripts/        手元で動かすためのサーバー
terraform/      デプロイ定義
```

`jma.py` の読み取りと `season.py` は、通信も DynamoDB も使わない関数だけでできている。ロジックを足すときはこの 2 つに置き、ハンドラは呼び出すだけにする。そうするとテストが fixtures と日付だけで書ける。

## データの流れ

1. `fetcher.handler` が `season.months_to_fetch` で今月と先月を決める
2. `jma.fetch_daily_page` で月ごとのページを取得し、`jma.parse_daily_snowfall` で日ごとの降雪量にする
3. `store.put_snowfall` が `station`、`date`、`snowfall_cm` の項目として書く
4. `web.handler` が今冬の範囲を `store.query_snowfall` で読み、`season.daily_series` で 10/01 からの配列にする
5. `web.render` が `page.html` の `__DATA__` を JSON に置き換えて返す

集計と描画は `page.html` の JavaScript が行う。サーバー側は日別の値を渡すだけである。

## 手元で動かす

起動のコマンドは `README.md` の「手元で動かす」にある。

- `scripts/local_server.py` は `page.html` を起動時に読む。`page.html` を直したら、サーバーを起動し直す
- DynamoDB Local は値をメモリに持つ。コンテナを止めると消えるので、次は `--fetch` を付けて起動する
- 使うポートは、ページが 8000 番、DynamoDB Local が 8001 番である

## テスト

```bash
uv run pytest
```

テストが見ているのは、ページの読み取り、冬と月の計算、JSON の埋め込みである。次の 2 つは自動のテストが無く、手元で動かして確かめる。

- `store.py` と 2 つのハンドラの、DynamoDB を通る経路
- `page.html` の描画と操作

fixtures は取得した日の内容に依存し、テストはその値を期待している。既存のファイルは上書きせず、新しい月のページを別の名前で足す。

```bash
curl -s "https://www.data.jma.go.jp/stats/etrn/view/daily_s1.php?prec_no=14&block_no=47412&year=2027&month=1&day=&view=p4" -o tests/fixtures/daily_2027_01.html
```

## 画面を確かめる

`page.html` を直したら、手元のサーバーを起動し直し、幅 1280 と 390 でスクリーンショットを撮って見る。`chrome` の部分は、手元の Chrome か chrome-headless-shell のパスに置き換える。

```bash
chrome --headless --no-sandbox --hide-scrollbars --virtual-time-budget=6000 --window-size=1280,1750 --screenshot=shot-1280.png http://localhost:8000/
chrome --headless --no-sandbox --hide-scrollbars --virtual-time-budget=6000 --window-size=390,2000 --screenshot=shot-390.png http://localhost:8000/
```

`--virtual-time-budget` は、Web フォントの読み込みを待つために付ける。

通常の表示のほかに、次の 3 つの場合がある。`web.render` に配列を渡して HTML をファイルに書き出すと、DynamoDB 無しで見られる。

| 場合 | 渡す値 | 期待する表示 |
| --- | --- | --- |
| 観測値が無い | `web.render(2026, [])` | 平年の線だけを出し、操作部と 4 行の数値を隠す |
| 500 cm を超える | `web.render(2026, [3] * 212)` | 縦軸が 700 cm まで伸びる |
| うるう年 | `web.render(2027, [3] * 213)` | 最後の日が 2028/04/30 になる |

## 気象庁のページの作りが変わったとき

読み取りは表の列の位置に頼っている。作りが変わると `jma.PageFormatError` で止まり、取得用 Lambda がエラーになる。黙って誤った値を書くことはしない。

直す手順は次のとおり。

1. 変わった後のページを fixtures に足す
2. そのページを読むテストを書き、落ちることを確かめる
3. `jma.py` の `CELLS_PER_ROW`、`SNOWFALL_TOTAL_INDEX`、`_parse_value` のうち、該当する所を直す

降雪量の欄に知らない記号が来たときも同じ例外で止まる。記号の意味を気象庁の凡例で確かめてから、`_parse_value` に足す。

## 決まりごと

- **依存を足さない**: Lambda のコードは標準ライブラリと boto3 だけで書く。Terraform が `src` をそのまま zip にするため、ほかのパッケージを import すると Lambda で動かない。足すときは、zip の作り方から変える
- **コメント**: コードから読み取れることは書かない。理由や外部の仕様は docstring に書く
- **時刻**: 日付の判定は `season.today_jst` を通し、日本時間で行う。Lambda の時計は UTC である
- **地点を足すとき**: DynamoDB のキーは既に地点と日付なので、テーブルは変えずに済む。変えるのは `season.py` の定数と、ページへの値の渡し方である

## Terraform

```bash
cd terraform
terraform fmt -check
terraform validate
```

`plan` と `apply` には AWS の認証情報が要る。流す前に `README.md` の「デプロイ」と「費用」を読む。
