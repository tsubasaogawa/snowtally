# snowtally

札幌の今冬の累計降雪量を、平年値と比較して表示するページである。気象庁の日別値を取り込み、10 月から翌年 4 月までを 1 つの冬として折れ線グラフで描く。

構成やデータの流れ、障害時の挙動は [ARCHITECTURE.md](ARCHITECTURE.md) を参照する。手元での実行やテスト、コードの修正手順は [DEVELOPMENT.md](DEVELOPMENT.md)、見た目の仕様は [DESIGN.md](DESIGN.md) にある。

## 公開先

公開先は `https://snowtally.tsubasaogawa.me/` である。GitHub Actions が毎日 12:10 頃 (日本時間、10 月から 5 月) にデータを `data/YYYY-MM.json` へ保存し、生成した静的 HTML を GitHub Pages で配信する。

## 運用

手動で更新して公開するには、「Actions → Update and deploy → Run workflow」から `main` を選んで実行する。コードを push しただけでは公開されない。

```bash
gh workflow run pages.yml --ref main
```

過去月の訂正を反映するときは「対象の全月を再取得する」を有効にするか、次のように実行する。

```bash
gh workflow run pages.yml --ref main -f refresh_all=true
```

実行結果とエラーは Actions の実行履歴で確認する。データの push が競合した場合は強制 push をせず失敗するため、`main` の状態を確認してから再実行する。デプロイだけが失敗した場合も、原因を確認して再実行する。

公開リポジトリでは、60 日間アクティビティがないと GitHub が定期ワークフローを無効にする。シーズン開始前に Actions で有効状態を確認し、無効であれば再有効化する。

```bash
gh workflow enable pages.yml
```

ニュース検索には Exa Search API を使う。リポジトリの Settings → Secrets and variables → Actions に、Exa の API キーを `EXA_API_KEY` という Repository secret として登録する。キーはワークフローの実行時環境だけに渡し、HTML や `data/` へ書き出さない。未設定の場合は気象データの更新とページ生成だけを続け、既存のニュース参照は保持する。

GitHub Pages のキャッシュ反映時間は指定できない。配信の制約は [GitHub Pages の利用上限](https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits) も参照する。
