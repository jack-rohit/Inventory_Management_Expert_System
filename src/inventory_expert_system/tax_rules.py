"""Pure helpers for v2.9 ordering rules (pack size / MOQ) and Indian GST calculations.

These functions have no database or UI dependencies so they can be unit-tested directly.
They implement common GST conventions (intra-state CGST+SGST split, inter-state IGST) for an
academic prototype; they are not a substitute for a certified e-invoicing / IRN system.
"""
from __future__ import annotations

import math

STANDARD_GST_RATES = [0.0, 0.25, 3.0, 5.0, 12.0, 18.0, 28.0]
DEFAULT_GST_RATE = 18.0


def _f(value, default: float = 0.0) -> float:
    try:
        if value is None:
            return default
        v = float(value)
        return default if math.isnan(v) else v
    except (TypeError, ValueError):
        return default


def round_to_order_rules(quantity, pack_size=None, min_order_qty=0) -> tuple[float, str]:
    """Round a requested quantity UP to the minimum order quantity, then to a whole number of packs.

    pack_size None/0 means "no pack rule" (fractional quantities such as litres are kept).
    Returns (final_quantity, reason). reason is "" when no change was needed.
    Zero/negative requests stay at zero (nothing is ordered).
    """
    qty = _f(quantity)
    if qty <= 0:
        return 0.0, ""
    pack = _f(pack_size, 0.0)
    moq = max(_f(min_order_qty), 0.0)
    reasons = []
    final = qty
    if moq > 0 and final < moq:
        final = moq
        reasons.append(f"raised to MOQ {moq:g}")
    if pack > 0:
        packs = math.ceil(final / pack - 1e-9)
        packed = round(packs * pack, 6)
        if packed > final + 1e-9:
            reasons.append(f"rounded up to {packs:g} pack(s) of {pack:g}")
            final = packed
    return float(final), "; ".join(reasons)


def _norm_state(value) -> str:
    return " ".join(str(value or "").strip().lower().replace("&", "and").split())


def gst_mode(seller_state, buyer_state) -> str:
    """'INTRA' (CGST+SGST) when both states are known and equal, 'INTER' (IGST) when both known and different,
    otherwise 'GST' (state unknown — total GST shown without a split)."""
    a, b = _norm_state(seller_state), _norm_state(buyer_state)
    if not a or not b:
        return "GST"
    return "INTRA" if a == b else "INTER"


def split_tax(tax_amount, mode: str) -> dict:
    tax = round(_f(tax_amount), 2)
    if mode == "INTRA":
        cgst = round(tax / 2, 2)
        return {"cgst": cgst, "sgst": round(tax - cgst, 2), "igst": 0.0, "gst": tax}
    if mode == "INTER":
        return {"cgst": 0.0, "sgst": 0.0, "igst": tax, "gst": tax}
    return {"cgst": 0.0, "sgst": 0.0, "igst": 0.0, "gst": tax}


def line_tax(quantity, unit_price, tax_rate) -> tuple[float, float, float]:
    """Return (taxable_value, tax_amount, line_total) rounded to paise."""
    taxable = round(_f(quantity) * _f(unit_price), 2)
    tax = round(taxable * max(_f(tax_rate), 0.0) / 100.0, 2)
    return taxable, tax, round(taxable + tax, 2)


def rate_summary(lines: list[dict], mode: str) -> list[dict]:
    """Rate-wise tax summary rows: rate, taxable, cgst, sgst, igst, tax, total."""
    buckets: dict[float, dict] = {}
    for line in lines:
        rate = round(_f(line.get("tax_rate")), 2)
        b = buckets.setdefault(rate, {"rate": rate, "taxable": 0.0, "tax": 0.0})
        b["taxable"] += _f(line.get("taxable"))
        b["tax"] += _f(line.get("tax"))
    rows = []
    for rate in sorted(buckets):
        b = buckets[rate]
        split = split_tax(b["tax"], mode)
        rows.append({"rate": rate, "taxable": round(b["taxable"], 2), **split,
                     "tax": round(b["tax"], 2), "total": round(b["taxable"] + b["tax"], 2)})
    return rows


_ONES = ["", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten", "Eleven", "Twelve",
         "Thirteen", "Fourteen", "Fifteen", "Sixteen", "Seventeen", "Eighteen", "Nineteen"]
_TENS = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety"]


def _two(n: int) -> str:
    return _ONES[n] if n < 20 else (_TENS[n // 10] + (" " + _ONES[n % 10] if n % 10 else ""))


def _three(n: int) -> str:
    h, r = divmod(n, 100)
    parts = []
    if h:
        parts.append(_ONES[h] + " Hundred")
    if r:
        parts.append(_two(r))
    return " ".join(parts)


def _indian_words(n: int) -> str:
    if n == 0:
        return "Zero"
    parts = []
    crore, n = divmod(n, 10_000_000)
    lakh, n = divmod(n, 100_000)
    thousand, n = divmod(n, 1000)
    if crore:
        parts.append(_indian_words(crore) + " Crore")
    if lakh:
        parts.append(_two(lakh) + " Lakh")
    if thousand:
        parts.append(_two(thousand) + " Thousand")
    if n:
        parts.append(_three(n))
    return " ".join(parts)


def amount_in_words_inr(amount) -> str:
    """e.g. 1234567.5 -> 'Rupees Twelve Lakh Thirty Four Thousand Five Hundred Sixty Seven and Fifty Paise Only'."""
    value = round(abs(_f(amount)), 2)
    rupees = int(value)
    paise = int(round((value - rupees) * 100))
    if paise == 100:
        rupees, paise = rupees + 1, 0
    text = f"Rupees {_indian_words(rupees)}"
    if paise:
        text += f" and {_two(paise)} Paise"
    return text + " Only"
