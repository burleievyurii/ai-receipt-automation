from datetime import date
from decimal import Decimal, InvalidOperation


def validate_receipt(data: dict) -> list[str]:
    errors = []

    if data.get("document_type") not in ("receipt", "invoice"):
        errors.append("Not a receipt or invoice")

    if not data.get("supplier"):
        errors.append("Supplier is missing")

    try:
        date.fromisoformat(data.get("date", ""))
    except (ValueError, TypeError):
        errors.append("Invalid date")

    if data.get("currency") != "EUR":
        errors.append("Unsupported currency")

    try:
        net = Decimal(str(data.get("net")))
        vat = Decimal(str(data.get("vat")))
        gross = Decimal(str(data.get("gross")))

        if not all(x.is_finite() and x >= 0 for x in (net, vat, gross)):
            errors.append("Invalid amount")
        elif net + vat != gross:
            errors.append("Net + VAT must equal gross")
    except (InvalidOperation, ValueError):
        errors.append("Missing or invalid amount")

    items = data.get("items")
    if not isinstance(items, list) or not items:
        errors.append("No product items found")
    else:
        for i, item in enumerate(items, start=1):
            if not isinstance(item, dict) or not item.get("name"):
                errors.append(f"Item {i}: missing name")

    return errors
    