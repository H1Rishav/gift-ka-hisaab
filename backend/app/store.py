"""Data storage: DynamoDB on AWS, a JSON file locally.

Every record belongs to one user and has a kind (GIFT, PERSON, HOUSEHOLD,
EVENT, ROOM, PROFILE, CHAT) and an id. One DynamoDB table holds everything:
PK = "U#<user id>", SK = "<KIND>#<id>".
"""
import json
import os
import threading
from decimal import Decimal

from . import config


def _to_dynamo(value):
    return json.loads(json.dumps(value), parse_float=Decimal)


def _from_dynamo(value):
    if isinstance(value, list):
        return [_from_dynamo(v) for v in value]
    if isinstance(value, dict):
        return {k: _from_dynamo(v) for k, v in value.items()}
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    return value


class DynamoStore:
    def __init__(self, table_name, region):
        import boto3

        self.table = boto3.resource("dynamodb", region_name=region).Table(table_name)

    def put(self, uid, kind, item_id, data):
        self.table.put_item(Item={"PK": f"U#{uid}", "SK": f"{kind}#{item_id}", "kind": kind, "data": _to_dynamo(data)})
        return data

    def get(self, uid, kind, item_id):
        res = self.table.get_item(Key={"PK": f"U#{uid}", "SK": f"{kind}#{item_id}"})
        item = res.get("Item")
        return _from_dynamo(item["data"]) if item else None

    def list(self, uid, kind):
        from boto3.dynamodb.conditions import Key

        items, kwargs = [], {
            "KeyConditionExpression": Key("PK").eq(f"U#{uid}") & Key("SK").begins_with(f"{kind}#"),
        }
        while True:
            res = self.table.query(**kwargs)
            items.extend(_from_dynamo(i["data"]) for i in res.get("Items", []))
            if "LastEvaluatedKey" not in res:
                return items
            kwargs["ExclusiveStartKey"] = res["LastEvaluatedKey"]

    def delete(self, uid, kind, item_id):
        self.table.delete_item(Key={"PK": f"U#{uid}", "SK": f"{kind}#{item_id}"})


class LocalStore:
    """Keeps everything in one JSON file. Good enough for one developer."""

    def __init__(self, data_dir):
        os.makedirs(data_dir, exist_ok=True)
        self.path = os.path.join(data_dir, "store.json")
        self.lock = threading.Lock()
        self.data = {}
        if os.path.exists(self.path):
            with open(self.path, encoding="utf-8") as f:
                self.data = json.load(f)

    def _save(self):
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.data, f, ensure_ascii=False, indent=1)
        os.replace(tmp, self.path)

    def put(self, uid, kind, item_id, data):
        with self.lock:
            self.data.setdefault(uid, {}).setdefault(kind, {})[item_id] = json.loads(json.dumps(data))
            self._save()
        return data

    def get(self, uid, kind, item_id):
        with self.lock:
            item = self.data.get(uid, {}).get(kind, {}).get(item_id)
            return json.loads(json.dumps(item)) if item is not None else None

    def list(self, uid, kind):
        with self.lock:
            return json.loads(json.dumps(list(self.data.get(uid, {}).get(kind, {}).values())))

    def delete(self, uid, kind, item_id):
        with self.lock:
            self.data.get(uid, {}).get(kind, {}).pop(item_id, None)
            self._save()


_store = None


def get_store():
    global _store
    if _store is None:
        s = config.settings
        _store = DynamoStore(s.table, s.region) if s.store_mode == "dynamo" else LocalStore(s.local_data_dir)
    return _store


def reset():
    global _store
    _store = None
