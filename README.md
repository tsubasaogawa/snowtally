# snowtally

札幌の今冬の累計降雪量を、平年と比べて見せるページである。気象庁の日別値を毎日取り込み、10 月から翌年 4 月までを 1 つの冬として折れ線で出す。

コードを直すときの手引きは [DEVELOPMENT.md](DEVELOPMENT.md)、見た目の決まりは [DESIGN.md](DESIGN.md) にある。

## 構成

| 部品 | 役割 |
| --- | --- |
| EventBridge Scheduler | 10 月から 5 月の毎日 12:10 に Lambda を起動する |
| Lambda `snowtally` | 気象庁から冬の初めから前日の月までのページを読み、完成したページを S3 に置く |
| S3 | `index.html` を 1 つ持つ。非公開で、CloudFront からだけ読める |
| CloudFront | Free プランで S3 の前に立ち、ページを 10 分キャッシュする |
| WAF | Free プランへの加入に Web ACL が必須のため置く。ルールは空である |

データベースは持たない。Lambda は起動のたびに気象庁から取り直してページを作り直す。そのため、気象庁が値を訂正しても次の起動で反映される。取得か読み取りが途中で失敗したときは S3 に置かず、前のページが残る。

Lambda のコードは標準ライブラリと boto3 だけで動く。平年値は 1991 年から 2020 年の月別値で、`src/snowtally/season.py` に定数で持つ。

6 月から 9 月はスケジュールが動かず、5 月に作った最後のページが残る。10/01 に次の冬へ切り替わる。

## 手元で動かす

気象庁から今冬の分を取得し、ページをファイルに書き出す。AWS には触れない。

```bash
PYTHONPATH=src uv run python -m snowtally.fetcher > /tmp/snowtally.html
```

書き出したファイルをブラウザで開く。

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
aws lambda invoke --function-name snowtally /dev/stdout
```

最後のコマンドは最初のページを作る。apply の直後は S3 が空で、ページは 403 になる。流さない場合は、次のスケジュールの起動まで 403 のままである。6 月から 9 月にデプロイしたときはスケジュールが動かないので、必ず流す。

取得の失敗を知らせる仕組みは無い。取得が止まると、ページの冒頭の日付が進まなくなる。原因は CloudWatch Logs の `/aws/lambda/snowtally` で見る。

## デプロイのときに確かめること

次の点は apply しないと分からない。

- AWS の無料利用枠のアカウントは定額プランを使えない、という記述がドキュメントにある。デプロイ先のアカウントが該当しないか
- デプロイ先のリージョンで、Lambda のランタイム `python3.14` を使えるか
- Lambda から気象庁のページを取得できるか。取得を試したのは手元の WSL からだけである
- スケジュールの式 `cron(10 12 * 1-5,10-12 ? *)` が受け付けられるか。月の欄に範囲と列挙を並べる書き方は文法に合うが、同じ例はドキュメントに無い
- apply の後、出力の `pricing_plan_status` が `ACTIVE` になるか

独自ドメインを付けず、マネージドのキャッシュポリシー CachingOptimized で Free プランに加入する形は、CloudFormation の公式の例と同じである。

Free プランではアクセスログを取れず、独自のキャッシュポリシーも作れない。そのため、キャッシュの長さは S3 のオブジェクトに付ける `Cache-Control` で決めている。

## 費用

CloudFront と WAF が無料になるのは、Free プランに加入できたときだけである。加入の apply が失敗したとき、または `pricing_plan_status` が `ACTIVE` にならないときは、ディストリビューションと Web ACL が従量課金のまま残る。そのときは `terraform destroy` で消す。バケットの中身は作り直せるページだけなので、destroy は中身ごと消す設定にしてある。

残りは、1 日 1 回の Lambda の実行と、数十 KB のファイル 1 つ分の S3 である。
