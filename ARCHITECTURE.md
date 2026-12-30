# アーキテクチャ

snowtally は、気象庁の観測データから札幌の累計降雪量を可視化する静的サイトである。サーバーやデータベースは持たない。GitHub Actions が月別の観測値を `data/YYYY-MM.json` に保存し、Python 標準ライブラリだけで単一の HTML を生成して GitHub Pages に配信する。

```mermaid
flowchart LR
    JMA[気象庁 daily_s1.php] --> fetcher[snowtally.fetcher]
    data[data/YYYY-MM.json] <--> fetcher
    fetcher --> html[_site/index.html]
    html --> pages[GitHub Pages]
    pages --> browser[ブラウザ]
```

運用や公開手順は [README.md](README.md)、修正や検証の手順は [DEVELOPMENT.md](DEVELOPMENT.md)、見た目の仕様は [DESIGN.md](DESIGN.md) を参照する。

## 構成要素と責務

ページ生成は Python 3.14 以上の標準ライブラリのみで動作する。集計と描画は生成された HTML 内の JavaScript が担い、Python は日別値の配列を HTML に埋め込むだけである。

| 要素 | 責務 |
| --- | --- |
| `.github/workflows/pages.yml` | 定期実行と手動実行でページ生成、`data/` のコミット、`main` への push、GitHub Pages へのデプロイを行う |
| `src/snowtally/jma.py` | 気象庁の札幌の日別ページを取得し、日別の降雪量 cm へ変換する |
| `src/snowtally/season.py` | ひと冬の範囲、取得対象の月、10 月 1 日からの日別系列、月別平年値の定数を持つ |
| `src/snowtally/monthly.py` | `data/YYYY-MM.json` のパス解決、読み込み時の検証、保存用 JSON への直列化を行う |
| `src/snowtally/fetcher.py` | 保存済みデータの再利用と再取得を判断し、HTML を組み立て、変更のある月別 JSON だけを書き出す |
| `src/snowtally/page.html` | CSS と JavaScript を含む単一ページのテンプレートで、`__DATA__` を観測データの JSON で置き換える |
| `data/YYYY-MM.json` | 取得した月ごとの日別降雪量を保存する |
| GitHub Pages | 生成した `_site/index.html` を静的配信する |

## データの流れ

実行時の処理は次の 5 段階で進む。

1. `fetcher.build_page` が `season.today_jst` から日本時間の当日を求め、`season.months_to_fetch` でひと冬の初めから前日が属する月までを対象月として列挙する。
2. 対象月ごとに保存済みの `data/YYYY-MM.json` があれば `monthly.read` で検証して読み込む。前日が属する月、未保存の月、および月末日までの値が揃っていない月は、`jma.fetch_daily_page` で取得し、`jma.parse_daily_snowfall` で日別値へ変換する。
3. その他の保存済み月は再取得せずに再利用する。取得した月は丸ごと新しい値で置き換える。
4. `season.daily_series` が月別データを 10 月 1 日から最後の観測日までの配列へ変換し、`fetcher.render` が `page.html` の `__DATA__` を JSON に置換する。
5. 取得、解析、HTML 生成がすべて成功した後にだけ、内容が変化した月別 JSON を書き出す。GitHub Actions ではその変更を `main` にコミットして push し、`_site/index.html` を Pages にデプロイする。

前日を基準にするのは、月の 1 日にはその月の表がまだ気象庁のページに存在しないことがあり、取得すると解析がエラーになるためである。内容が同じ JSON は書き直さず、不要なコミットを避けている。

## 季節定義とデータ形式

**ひと冬**は 10 月から翌年 4 月までの 7 か月である。`season.season_start_year` は 10 月から 12 月ならその年、1 月から 9 月なら前年を冬の開始年として返す。したがって 5 月から 9 月は直前に終わった冬が対象になる。

`data/YYYY-MM.json` は `year`、`month`、`daily` の 3 つのキーを持つ。`daily` は日を表す 10 進文字列をキーとし、降雪量 cm の非負整数を値とするオブジェクトである。

```json
{
  "year": 2026,
  "month": 10,
  "daily": {
    "1": 0,
    "2": 0
  }
}
```

未観測や欠測の日はキーを含めず、降雪なしの日は `0` を保存する。読み込み時の `monthly.read` は、次の 4 点を検証する。

- トップレベルのキーが `year`、`month`、`daily` の 3 つだけであること
- `year` と `month` が整数で、要求された年月と一致すること
- `daily` のキーが月末日までの範囲の 10 進文字列で、前後にゼロや符号を含まないこと
- `daily` の値が 0 以上の整数であること

`fetcher.render` が HTML 内の `__DATA__` に埋め込む JSON は、`startYear`、`months`、`normals`、`daily` の 4 フィールドを持つ。`daily` は 10 月 1 日から最後の観測日までの配列で、間にある欠測の日は `season.daily_series` が `0` で埋める。

平年値は `season.py` の `SAPPORO_MONTHLY_NORMALS_CM` に 1991 年から 2020 年の月別値 `(1, 30, 113, 137, 116, 74, 6)` を保持している。ブラウザ側の `page.html` は各月の平年値を日数で均等に割って累計する。月別平年値の合計は 477 cm であり、気象庁の年値 479 cm とは端数の丸めで 2 cm ずれる。

## 気象庁との連携

`jma.py` は気象庁「過去の気象データ検索」の札幌 (`prec_no=14`、`block_no=47412`) の日別値ページを取得する。表の 1 行を 21 列 (`CELLS_PER_ROW = 21`)、降雪量合計を 18 列目 (`SNOWFALL_TOTAL_INDEX = 17`) として正規表現で抽出する。

観測値の記号は `_parse_value` が次のように解釈する。

| 表記 | 解釈 | 扱い |
| --- | --- | --- |
| 空欄、`×`、`///`、`#` | 未観測、欠測、または疑問値 | 辞書に含めない |
| `--` | 現象なし | `0` |
| 整数 | 降雪量 cm | その整数値 |
| 末尾の `)` または `]` | 準正常値、資料不足値 | 値はそのまま採用する |

表の列数や日数が一致しない場合、または未知の記号が現れた場合は `ValueError` を送出して停止する。誤った値でページや `data/` を上書きしないための設計である。

## 障害時の挙動と整合性

どの段階が失敗したかによって、リポジトリの `data/` と公開中のページの整合性は次のように変わる。

- **取得、解析、HTML 生成の失敗**：月別 JSON はまだ書き出していないため、`data/` も公開中のページも更新されず、直前の状態が残る。
- **破損した JSON**：`monthly.read` が `ValueError` で停止する。黙って読み飛ばしたり上書きしたりはしない。
- **`main` への push の失敗**：ワークフローは強制 push を行わずに失敗する。`deploy` ジョブは `build` の成功に依存するため、公開中のページが残る。
- **push 後の Pages デプロイ失敗**：`data/` は更新済みだが公開中のページは古いままとなり、一時的にずれる。再実行で解消する。

`pages.yml` は `concurrency` の `group: github-pages` と `cancel-in-progress: false` により、更新とデプロイを直列化する。また、push の有無にかかわらず `git ls-remote origin refs/heads/main` と `HEAD` が一致することを検証してからアーティファクトをアップロードする。

## 実行スケジュールと制約

GitHub Actions の定期実行は UTC の `10 3 * 1-5,10-12 *`、すなわち 10 月から 5 月の毎日 12:10 頃 (日本時間) に起動する。Actions の定期実行は遅延したり、実行されなかったりすることがある。

- **取得回数**：保存済みデータが揃っていれば通常は 0 回または 1 回である。10 月 1 日は前日が対象外のため 0 回、5 月 2 日以降は未保存月や未完の月がなければ 0 回になる。初回や未保存月の補完、および `--refresh-all` による全月再取得では最大 7 回取得する。
- **タイムアウト**：取得 1 回あたり 20 秒、Actions の `build` ジョブ全体は 10 分で打ち切る。
- **過去月の訂正**：気象庁が過去月の値を訂正しても、保存済み月は再利用されるため自動では反映されない。手動実行の `refresh_all=true` または `--refresh-all` で取り直す必要がある。
- **季節外の動作**：6 月から 9 月は定期実行せず、最後のページが残る。手動実行は季節外にも行え、実行日に応じた直前の冬のページを生成する。
- **定期実行の無効化**：公開リポジトリで 60 日間アクティビティがないと、GitHub が定期ワークフローを無効にする。
