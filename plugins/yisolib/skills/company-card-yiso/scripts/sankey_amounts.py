"""Display precision for monetary labels. Chart widths and accounting use the source amounts."""

from decimal import Decimal, ROUND_HALF_UP


def rounded(value, places):
    return value.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)


def amount_label(value, precision=None):
    if precision == "source":
        return format(value, ",f")
    # Keep a significant digit for small flows, including negative ones.
    if precision is None:
        precision = max(0, -value.adjusted()) if value else 0
    amount = rounded(value, precision)
    return format(amount if amount else abs(amount), f",.{precision}f")


def equation_labels(values, precision=None):
    """Round directly from source; retain enough places for an exact displayed equality."""
    if sum(values[:-1]) != values[-1]:
        raise ValueError("底部算式原始金额无法勾稽")
    if precision is None:
        places = max((max(0, -v.adjusted()) for v in values if v), default=0)
        while sum(rounded(v, places) for v in values[:-1]) != rounded(values[-1], places):
            places += 1
        precision = places
    labels = [amount_label(v, precision) for v in values]
    shown = [Decimal(s.replace(",", "")) for s in labels]
    sign = "＝" if sum(shown[:-1]) == shown[-1] else "≈"
    return labels, sign
