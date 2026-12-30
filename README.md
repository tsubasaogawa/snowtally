# snowtally

札幌の今冬の累計降雪量を、平年値と比較して表示するページである。気象庁の日別値を取り込み、10 月から翌年 4 月までを 1 つの冬として折れ線グラフで描く。

構成やデータの流れ、障害時の挙動は [ARCHITECTURE.md](ARCHITECTURE.md) を参照する。コードを修正するときは [DEVELOPMENT.md](DEVELOPMENT.md)、見た目の仕様は [DESIGN.md](DESIGN.md) にある。

## 公開先

公開先は `https://snowtally.tsubasaogawa.me/` である。GitHub Actions が毎日 12:10 頃 (日本時間、10 月から 5 月) にデータを `data/YYYY-MM.json` へ保存し、生成した静的 HTML を GitHub Pages で配信する。

## 手元で動かす

```bash
PYTHONPATH=src uv run python -m snowtally.fetcher > /tmp/snowtally.html
```

取得した月別データを `data/` に保存し、ページを標準出力に書き出す。保存先を変えるには `--data-dir /tmp/snowtally-data` を付ける。過去月も含めて再取得するには `--refresh-all` を付ける。書き出した HTML はブラウザで開ける。

## テスト

```bash
uv run pytest
```

`tests/fixtures` の HTML は、2026/12/29 に取得した気象庁のページである。

## GitHub Pages の設定と公開

このリポジトリを public にする。次に GitHub の「Settings → Pages → Build and deployment → Source」で「GitHub Actions」を選ぶ。public にするとコードと過去の履歴も公開される。Actions に `main` への書き込みが許可されており、ブランチ保護などが bot の push を妨げないことを確認する。

Pages の「Custom domain」を `snowtally.tsubasaogawa.me` に設定し、DNS に `snowtally` の CNAME レコードとして `tsubasaogawa.github.io` を登録する。

GitHub アカウントでのドメイン検証も行い、DNS と証明書の準備ができたら「Enforce HTTPS」を有効にする。既存の `tsubasaogawa.me` や `ogatube.com` のサイト設定は変更しない。

`.github/workflows/pages.yml` を `main` に反映後、「Actions → Update and deploy → Run workflow」から `main` を選んで実行する。コードを push しただけでは公開されない。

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

GitHub Pages のキャッシュ反映時間は指定できない。配信の制約は [GitHub Pages の利用上限](https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits) も参照する。
