# 開発の手引き

snowtally のコードを修正するときに参照する。全体の構成、データの流れ、障害時の挙動は [ARCHITECTURE.md](ARCHITECTURE.md) にある。アプリの概要とデプロイ手順は [README.md](README.md)、見た目の仕様は [DESIGN.md](DESIGN.md) を参照する。

## 前提

| 道具 | 用途 |
| --- | --- |
| uv | Python と依存関係の管理。Python 3.14 以上を自動で用意する |
| Chrome か chrome-headless-shell | 画面のスクリーンショット |

`jma.py` の読み取り、および `season.py` と `monthly.py` の処理は、通信なしでテストできる。破損した JSON はエラーになるため、内容を確認して修正するか、対象ファイルを削除して再取得する。

## 手元で動かす

```bash
EXA_API_KEY="..." PYTHONPATH=src uv run python -m snowtally.fetcher > /tmp/snowtally.html
```

`EXA_API_KEY` は不要なら省略できる。その場合はニュース検索をせず、既存の検索状態を維持する。シェル履歴やコードにキーを残さないよう、ローカルではプロセス固有の環境変数として渡す。

デフォルトの保存先は `data/` で、実行するとリポジトリ内の JSON が更新される。別の保存先を使う場合は `--data-dir /tmp/snowtally-data`、全月を取り直す場合は `--refresh-all` を付ける。書き出した HTML はブラウザで開ける。

## テスト

```bash
uv run pytest
```

テストでは、次の内容を検証する。

- 月別データの再利用、更新、失敗時の挙動
- ページの読み取り
- 冬と月の計算
- JSON の安全な埋め込み
- 注釈対象の検出、連続日の統合、保存、キャッシュ検証・統合
- ニュース検索アダプター基盤、媒体優先度による絞り込み、URL 検証、エラー時の継続

ネットワークや Pages のデプロイは伴わない。消化率の描画とスライダー連動は Chrome または Chromium が利用できる場合に自動テストする。ブラウザが見つからない場合は、そのテストをスキップする。画面全体は下の手順で目視確認する。

`tests/fixtures` の HTML は、2026/12/29 に取得した気象庁のページである。fixtures は取得した日の内容に依存し、テストはその値を期待している。既存のファイルは上書きせず、新しい月のページは別の名前で追加する。

```bash
curl -s "https://www.data.jma.go.jp/stats/etrn/view/daily_s1.php?prec_no=14&block_no=47412&year=2027&month=1&day=&view=p4" -o tests/fixtures/daily_2027_01.html
```

## 画面を確かめる

`page.html`、`page.css`、`page.js`、`snow.js` を修正したら、ページを書き出し直し、幅 1280px と 390px でスクリーンショットを撮って確認する。`chrome` の部分は、手元の Chrome か chrome-headless-shell のパスに置き換える。

```bash
chrome --headless --no-sandbox --hide-scrollbars --virtual-time-budget=6000 --window-size=1280,1750 --screenshot=shot-1280.png file:///tmp/snowtally.html
chrome --headless --no-sandbox --hide-scrollbars --virtual-time-budget=6000 --window-size=390,2000 --screenshot=shot-390.png file:///tmp/snowtally.html
```

`--virtual-time-budget` は、Web フォントの読み込みを待つために付ける。

通常の表示のほかに、次の 3 つのケースを確認する。`fetcher.render` に配列を渡して HTML をファイルに書き出すと、気象庁から取得せずに確認できる。

| ケース | 渡す値 | 期待する表示 |
| --- | --- | --- |
| 観測値がない | `fetcher.render(2026, [])` | 平年の線だけを表示し、操作部、4 行の数値、消化率を隠す |
| 500 cm を超える | `fetcher.render(2026, [3] * 212)` | 縦軸が 700 cm まで伸びる |
| うるう年 | `fetcher.render(2027, [3] * 213)` | 最後の日が 2028/04/30 になる |

消化率は 390px では数値欄の下、1280px では右に表示される。ページ表示時に一度だけ「推移のグラフ → 消化率の横棒 → 終了時演出」の二段階アニメーションが実行され、終了後にフラットな表示へ戻ることを確認する。「最初から再生」ボタンは従来の同期再生で動き、終了時演出が再発火しないことも確かめる。スライダーを動かすと自動再生が即座に停止し、日付、数値、棒、100% の基準線が更新されることを確認する。100% 未満、100%、100% 超と観測値なしの場合に加え、ダークモード、強制カラー、動きを減らす設定でも表示を確認する。

月別表は初期状態で閉じていることを確認する。`Tab` キーで「月別の値」にフォーカスを移し、`Enter` または `Space` で開閉できることも確かめる。開いた表は、幅 390px で横スクロールできることを確認する。

## 気象庁のページの構造が変わったとき

読み取りは表の列の位置に依存している。構造が変わると `ValueError` で停止し、Actions がエラーになる。誤った値でページを作り直すことはせず、公開中のページが残る。

修正手順は次のとおり。

1. 変更後のページを fixtures に追加する
2. そのページを読み込むテストを書き、失敗することを確認する
3. `jma.py` の `CELLS_PER_ROW`、`SNOWFALL_TOTAL_INDEX`、`_parse_value` のうち、該当箇所を修正する

降雪量の欄に未知の記号が現れた場合も同じ例外で停止する。記号の意味を気象庁の凡例で確認してから、`_parse_value` に追加する。

## 決まりごと

- **依存関係を追加しない**：ページ生成と Exa への通信は Python の標準ライブラリだけで動く。依存関係を追加するときは Actions の実行環境も変更する
- **コメント**：コードから読み取れることは書かない。理由や外部の仕様は docstring に書く
- **時刻**：日付の判定は `season.today_jst` を使い、日本時間で行う
- **取得回数とタイムアウト**：起動回数を増やすときは気象庁への負荷を考慮する。上限や定期実行の仕様は [ARCHITECTURE.md](ARCHITECTURE.md) にある
