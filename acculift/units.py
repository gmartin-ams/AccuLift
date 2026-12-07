"""All machine coordinates and saved values use millimetres."""

from fractions import Fraction
import math

UNITS = ("Metric (mm)", "Imperial (decimal)", "Imperial (fractional)")


def to_mm(value: float, unit: str) -> float:
    return value if unit == UNITS[0] else value * 25.4


def from_mm(value: float, unit: str) -> float:
    return value if unit == UNITS[0] else value / 25.4


def format_height(mm: float, unit: str) -> str:
    if unit == UNITS[0]:
        return f"{mm:.3f} mm"
    inches = mm / 25.4
    if unit == UNITS[1]:
        return f'{inches:.4f} in'
    # Nearest 1/64 inch is a display choice, never a motion quantization.
    ticks = round(abs(inches) * 64)
    whole, remainder = divmod(ticks, 64)
    fraction = str(Fraction(remainder, 64)) if remainder else ""
    value = f"{whole} {fraction}".strip() if whole else (fraction or "0")
    return f'{"−" if inches < 0 and ticks else ""}{value} in'


def parse_height(text: str, unit: str) -> float:
    """Accept decimal, simple fraction or mixed number, including negative ones."""
    text = text.strip()
    try:
        sign = -1 if text.startswith("-") else 1
        unsigned = text.lstrip("+-").strip()
        parts = unsigned.split()
        if len(parts) == 2:
            whole = int(parts[0])
            frac = Fraction(parts[1])
            if whole < 0 or not 0 <= frac < 1:
                raise ValueError
            value = sign * (whole + float(frac))
        elif len(parts) == 1:
            value = sign * float(Fraction(unsigned))
        else:
            raise ValueError
        result = to_mm(value, unit)
        if not math.isfinite(result):
            raise ValueError
        return result
    except (ValueError, ZeroDivisionError, OverflowError) as exc:
        raise ValueError("Enter a decimal, fraction (1/4), or mixed number (1 1/4).") from exc
