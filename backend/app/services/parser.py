import json
from decimal import Decimal


def parse_receipt(raw_text: str) -> dict:
    data = json.loads(raw_text, parse_float=Decimal)
    if not isinstance(data, dict):
        raise ValueError("Expected a JSON object")
    return data