"""DynamoDB のテーブルに日別の降雪量を読み書きする。キーは station と date"""

import os
from datetime import date

import boto3
from boto3.dynamodb.conditions import Key


def _table():
    return boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])


def put_snowfall(station, snowfall_by_date):
    with _table().batch_writer() as batch:
        for day, cm in snowfall_by_date.items():
            batch.put_item(Item={"station": station, "date": day.isoformat(), "snowfall_cm": cm})


def query_snowfall(station, first, last):
    """ひと冬は最大 212 件で 1 MB に届かないため、ページ送りはしない"""
    response = _table().query(
        KeyConditionExpression=Key("station").eq(station)
        & Key("date").between(first.isoformat(), last.isoformat())
    )
    return {date.fromisoformat(item["date"]): int(item["snowfall_cm"]) for item in response["Items"]}
