# 開発の手引き

snowtally のコードを直すときに読む。何をするアプリかと、デプロイの手順は `README.md` に、見た目の決まりは `DESIGN.md` にある。

## 前提

| 道具 | 用途 |
| --- | --- |
| uv | Python と依存の管理。Python 3.14 以上を自動で用意する |
| Chrome か chrome-headless-shell | 画面のスクリーンショット |

## ディレクトリ

```text
src/snowtally/
  jma.py        気象庁のページの取得と、降雪量の読み取り
  season.py     冬の範囲、取得する月、日別の系列。平年値の定数
  fetcher.py    月別データの更新とページの組み立て
  monthly.py    月別データの保存形式と検証
  page.html     ページのテンプレート
data/           取得した月別の日別降雪量の JSON
tests/          pytest と、気象庁のページを保存した fixtures
.github/workflows/pages.yml  定期更新と公開
```

`jma.py` の読み取り、`season.py` と `monthly.py` の処理は、通信を使わずテストできる。

## データの流れ

1. `fetcher.build_page` が `season.months_to_fetch` で、冬の初めから前日の月までの月を決める。前日を基準にするのは、月の 1 日にはその月の表がまだ無く、取りに行くと読み取りが止まるためである
2. 保存済みの月別 JSON を検証する。前日の属する月と未保存月は `jma.fetch_daily_page` で取得し、`jma.parse_daily_snowfall` で日ごとの降雪量にする。その他の月は保存済みデータを使う
3. `season.daily_series` が 10/01 からの配列にし、`fetcher.render` が `page.html` の `__DATA__` を JSON に置き換える
4. 取得・解析と HTML の生成がすべて成功したら、変更された月別 JSON を書く
5. Actions が変更された JSON を `main` にコミット・push し、HTML を Pages にデプロイする

月別 JSON は `year`、`month`、日をキー・降雪量 cm を値とする `daily` を持つ。未観測・欠測の日はキーを持たず、降雪なしの日は `0` で保存する。取得した月は丸ごと置き換える。内容が同じ場合はファイルを書き直さない。

過去月の訂正は `--refresh-all` または Actions の手動実行で全月再取得するまで反映されない。5 月 2 日以降は前日が集計対象外なので、欠けた月がなければ取得しない。破損した JSON はエラーになり、黙って読み飛ばさない。確認・修正するか、対象ファイルを削除して再取得する。

取得・解析や HTML 生成が途中で失敗しても月別 JSON は更新しない。Actions の生成または push が失敗するとデプロイせず、前のページが残る。push 後のデプロイ失敗では、リポジトリのデータと公開ページがずれるため再実行する。

集計と描画は `page.html` の JavaScript が行う。Python は日別の値を渡すだけである。

## 手元で動かす

```bash
PYTHONPATH=src uv run python -m snowtally.fetcher > /tmp/snowtally.html
```

デフォルトの保存先は `data/` で、実行するとリポジトリ内の JSON が更新される。別の保存先を使う場合は `--data-dir /tmp/snowtally-data`、全月を取り直す場合は `--refresh-all` を付ける。

## テスト

```bash
uv run pytest
```

テストは月別データの再利用・更新・失敗時の挙動、ページの読み取り、冬と月の計算、JSON の埋め込みを見る。ネットワークや Pages のデプロイは使わない。`page.html` の描画と操作には自動のテストが無く、下の手順で見て確かめる。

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

読み取りは表の列の位置に頼っている。作りが変わると `ValueError` で止まり、Actions がエラーになる。誤った値でページを作り直すことはせず、前のページが残る。

直す手順は次のとおり。

1. 変わった後のページを fixtures に足す
2. そのページを読むテストを書き、落ちることを確かめる
3. `jma.py` の `CELLS_PER_ROW`、`SNOWFALL_TOTAL_INDEX`、`_parse_value` のうち、該当する所を直す

降雪量の欄に知らない記号が来たときも同じ例外で止まる。記号の意味を気象庁の凡例で確かめてから、`_parse_value` に足す。

## 決まりごと

- **依存を足さない**: ページ生成は Python の標準ライブラリだけで動く。依存を足すときは Actions の実行環境も変更する
- **コメント**: コードから読み取れることは書かない。理由や外部の仕様は docstring に書く
- **時刻**: 日付の判定は `season.today_jst` を通し、日本時間で行う。Actions の cron は UTC の `10 3 * 1-5,10-12 *` である
- **取得の回数**: データが揃っていれば通常は 1 回以下、初回や全月再取得では最大 7 回。起動の回数を増やすときは気象庁への負荷を考える
- **タイムアウト**: 取得 1 回の待ちは 20 秒。Actions のジョブは 7 回の取得と生成・公開準備を含めて 10 分で打ち切る
