"""手元の DynamoDB Local を相手にページを出す。使い方は README を見る"""

import os
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

os.environ.pop("AWS_PROFILE", None)
os.environ.update(
    AWS_ENDPOINT_URL_DYNAMODB="http://localhost:8001",
    AWS_ACCESS_KEY_ID="local",
    AWS_SECRET_ACCESS_KEY="local",
    AWS_DEFAULT_REGION="ap-northeast-1",
    TABLE_NAME="snowtally",
)
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

import boto3

from snowtally import fetcher, web

PORT = 8000


def create_table():
    client = boto3.client("dynamodb")
    if os.environ["TABLE_NAME"] in client.list_tables()["TableNames"]:
        return
    client.create_table(
        TableName=os.environ["TABLE_NAME"],
        AttributeDefinitions=[
            {"AttributeName": "station", "AttributeType": "S"},
            {"AttributeName": "date", "AttributeType": "S"},
        ],
        KeySchema=[
            {"AttributeName": "station", "KeyType": "HASH"},
            {"AttributeName": "date", "KeyType": "RANGE"},
        ],
        BillingMode="PAY_PER_REQUEST",
    )


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        result = web.handler({"rawPath": self.path.split("?")[0]}, None)
        body = result["body"].encode("utf-8")
        self.send_response(result["statusCode"])
        for name, value in result["headers"].items():
            self.send_header(name, value)
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    create_table()
    if "--fetch" in sys.argv:
        print(fetcher.handler({"backfill": True}, None))
    print(f"http://localhost:{PORT}/")
    HTTPServer(("", PORT), Handler).serve_forever()
