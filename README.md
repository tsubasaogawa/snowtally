# snowtally

札幌の今冬の累計降雪量を、平年と比べて見せるページである。気象庁の日別値を毎日取り込み、10 月から翌年 4 月までを 1 つの冬として折れ線で出す。

コードを直すときの手引きは [DEVELOPMENT.md](DEVELOPMENT.md)、見た目の決まりは [DESIGN.md](DESIGN.md) にある。

## 構成

| 部品 | 役割 |
| --- | --- |
| EventBridge Scheduler | 毎日 06:10 と 12:10 に取得用の Lambda を起動する |
| Lambda `snowtally-fetcher` | 気象庁の今月と先月のページを読み、日別の降雪量を DynamoDB に書く |
| DynamoDB `snowtally` | キーは `station` と `date`。値は `snowfall_cm` |
| Lambda `snowtally-web` | DynamoDB から今冬の値を読み、ページに埋め込んで返す |
| CloudFront | Free プランで関数 URL の前に立ち、ページを 10 分キャッシュする |
| WAF | Free プランへの加入に Web ACL が必須のため置く。ルールは空である |

Lambda のコードは標準ライブラリと boto3 だけで動く。平年値は 1991 年から 2020 年の月別値で、`src/snowtally/season.py` に定数で持つ。

5 月から 9 月は、終わった直前の冬をそのまま出す。10/01 に次の冬へ切り替わる。

## 手元で動かす

DynamoDB Local を 8001 番で立て、気象庁から今冬の分を取り込んでページを出す。

```bash
docker run --rm -d --name snowtally-ddb -p 8001:8000 amazon/dynamodb-local
uv run python scripts/local_server.py --fetch
```

http://localhost:8000/ を開く。`--fetch` を外すと、取り込みをせずに起動する。このスクリプトは接続先を DynamoDB Local に固定し、`AWS_PROFILE` を外すため、実際の AWS アカウントには触れない。

## テスト

```bash
uv run pytest
```

`tests/fixtures` の HTML は、2026/12/29 に取得した気象庁のページである。

## デプロイ

デプロイ先のアカウントは決まっておらず、一度も apply していない。確かめたのは `terraform validate` までである。state はローカルに置く設定のままなので、アカウントを決めたら backend を足す。

`terraform apply` は、そのとき有効な認証情報のアカウントに作る。意図しないアカウントに入れないよう、`AWS_PROFILE` を明示して流す。

```bash
cd terraform
export AWS_PROFILE=デプロイ先のプロファイル名
terraform init
terraform apply
aws lambda invoke --function-name snowtally-fetcher --cli-binary-format raw-in-base64-out --payload '{"backfill": true}' /dev/stdout
```

最後のコマンドは初回だけ流す。冬の初めから今月までを取り込む。流さない場合、取り込まれるのは今月と先月だけである。

取得の失敗をメールで受けるには、`-var alert_email=...` を付けて apply する。

## デプロイのときに確かめること

次の点は公式ドキュメントに記載が無いか、apply しないと分からない。

- Free プランのディストリビューションで、Lambda 関数 URL をオリジンにできるか
- AWS の無料利用枠のアカウントは定額プランを使えない、という記述がドキュメントにある。デプロイ先のアカウントが該当しないか
- デプロイ先のリージョンで、Lambda のランタイム `python3.14` を使えるか
- Lambda から気象庁のページを取得できるか。取得を試したのは手元の WSL からだけである
- apply の後、出力の `pricing_plan_status` が `ACTIVE` になるか

独自ドメインを付けず、マネージドのキャッシュポリシー CachingOptimized で Free プランに加入する形は、CloudFormation の公式の例と同じである。

Free プランではアクセスログを取れず、独自のキャッシュポリシーも作れない。そのため、キャッシュの長さは Lambda が返す `Cache-Control` で決めている。

## 費用

CloudFront と WAF が無料になるのは、Free プランに加入できたときだけである。加入の apply が失敗したとき、または `pricing_plan_status` が `ACTIVE` にならないときは、ディストリビューションと Web ACL が従量課金のまま残る。そのときは `terraform destroy` で消す。

DynamoDB はオンデマンドで、書き込みは 1 日に 120 件ほどである。この分の費用は月に 1 円に届かない見込みだが、無料ではない。
