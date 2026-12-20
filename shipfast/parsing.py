
from __future__ import annotations

import datetime as dt
import math
import re
from decimal import Decimal, InvalidOperation

TASHKENT_TZ = dt.timezone(dt.timedelta(hours=5))

_EMPTY_TOKENS = {"", "-", "n/a", "na", "null", "none"}

_CURRENCY_RE = re.compile(r"(?i)(?:so'm|som|uzs|usd|kzt|\$)")
_WHITESPACE_RE = re.compile(r"[\s\u00a0\u202f\u2009]+")

_EPOCH_RE = re.compile(r"^\d{9,11}$")
_ISO_DT_RE = re.compile(
    r"^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2})(?::(\d{2}))?(?:\.(\d+))?(Z|[+-]\d{2}:?\d{2})?$",
    re.IGNORECASE,
)
_EU_DT_RE = re.compile(r"^(\d{2})\.(\d{2})\.(\d{4})[T ](\d{2}):(\d{2})(?::(\d{2}))?$")
_US_DT_RE = re.compile(r"^(\d{2})/(\d{2})/(\d{4})[T ](\d{2}):(\d{2})(?::(\d{2}))?$")

_ISO_DATE_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")
_EU_DATE_RE = re.compile(r"^(\d{2})\.(\d{2})\.(\d{4})$")
_US_DATE_RE = re.compile(r"^(\d{2})/(\d{2})/(\d{4})$")

_WEIGHT_RE = re.compile(r"^(-?\d+(?:[.,]\d+)?)\s*(kg|g)?$", re.IGNORECASE)
_NON_DIGIT_RE = re.compile(r"\D")

_TWO_PLACES = Decimal("0.01")


def _is_empty(value) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return value.strip().lower() in _EMPTY_TOKENS
    return False


def _parse_tz_offset(tz_str: str) -> dt.timezone:
    if tz_str.upper() == "Z":
        return dt.timezone.utc
    sign = 1 if tz_str[0] == "+" else -1
    raw = tz_str[1:].replace(":", "")
    hours, minutes = int(raw[:2]), int(raw[2:4])
    if hours > 23 or minutes > 59:
        raise ValueError(f"Invalid timezone offset: {tz_str!r}")
    return dt.timezone(sign * dt.timedelta(hours=hours, minutes=minutes))


def parse_amount(value) -> Decimal | None:
    if _is_empty(value):
        return None

    if isinstance(value, bool):
        raise ValueError(f"Invalid amount: {value!r}")

    if isinstance(value, int):
        return Decimal(value).quantize(_TWO_PLACES)

    if isinstance(value, Decimal):
        if not value.is_finite():
            raise ValueError(f"Invalid amount: {value!r}")
        try:
            quantized = value.quantize(_TWO_PLACES)
        except InvalidOperation as exc:
            raise ValueError(f"Invalid amount: {value!r}") from exc
        if quantized != value:
            raise ValueError(f"Amount has more than 2 decimal places: {value!r}")
        return quantized

    if not isinstance(value, str):
        raise ValueError(f"Invalid amount type: {type(value).__name__}")

    cleaned = _CURRENCY_RE.sub("", value)
    cleaned = _WHITESPACE_RE.sub("", cleaned)

    if not cleaned:
        raise ValueError(f"Invalid amount: {value!r}")

    negative = False
    if cleaned.startswith("-"):
        negative = True
        cleaned = cleaned[1:]

    if not cleaned:
        raise ValueError(f"Invalid amount: {value!r}")

    has_dot = "." in cleaned
    has_comma = "," in cleaned

    if has_dot and has_comma:
        if cleaned.rfind(".") > cleaned.rfind(","):
            dec_sep, thou_sep = ".", ","
        else:
            dec_sep, thou_sep = ",", "."

        if cleaned.count(dec_sep) != 1:
            raise ValueError(f"Invalid amount: {value!r}")

        int_part, frac_part = cleaned.split(dec_sep)
        if not re.fullmatch(r"\d{1,2}", frac_part):
            raise ValueError(f"Invalid amount: {value!r}")
        if not re.fullmatch(rf"\d{{1,3}}(?:{re.escape(thou_sep)}\d{{3}})*", int_part):
            raise ValueError(f"Invalid amount: {value!r}")
        int_digits = int_part.replace(thou_sep, "")
        frac_digits = frac_part

    elif has_dot or has_comma:
        sep = "." if has_dot else ","
        sep_count = cleaned.count(sep)

        if sep_count == 1:
            int_part, rest = cleaned.split(sep)
            if len(rest) in (1, 2):
                if not (re.fullmatch(r"\d+", int_part) and re.fullmatch(r"\d{1,2}", rest)):
                    raise ValueError(f"Invalid amount: {value!r}")
                int_digits = int_part
                frac_digits = rest
            elif len(rest) == 3:
                if not re.fullmatch(rf"\d{{1,3}}{re.escape(sep)}\d{{3}}", cleaned):
                    raise ValueError(f"Invalid amount: {value!r}")
                int_digits = int_part + rest
                frac_digits = "00"
            else:
                raise ValueError(f"Invalid amount: {value!r}")
        else:
            if not re.fullmatch(rf"\d{{1,3}}(?:{re.escape(sep)}\d{{3}})+", cleaned):
                raise ValueError(f"Invalid amount: {value!r}")
            int_digits = cleaned.replace(sep, "")
            frac_digits = "00"

    else:
        if not re.fullmatch(r"\d+", cleaned):
            raise ValueError(f"Invalid amount: {value!r}")
        int_digits = cleaned
        frac_digits = "00"

    sign = "-" if negative else ""
    return Decimal(f"{sign}{int_digits}.{frac_digits}").quantize(_TWO_PLACES)


def parse_datetime(value) -> dt.datetime | None:
    if _is_empty(value):
        return None

    if isinstance(value, bool):
        raise ValueError(f"Invalid datetime: {value!r}")

    if isinstance(value, int):
        s = str(value)
    elif isinstance(value, str):
        s = value.strip()
    else:
        raise ValueError(f"Invalid datetime type: {type(value).__name__}")

    if _EPOCH_RE.fullmatch(s):
        return (
            dt.datetime.fromtimestamp(int(s), tz=dt.timezone.utc)
            .astimezone(TASHKENT_TZ)
            .replace(tzinfo=None)
        )

    m = _ISO_DT_RE.fullmatch(s)
    if m:
        year, month, day = int(m.group(1)), int(m.group(2)), int(m.group(3))
        hour, minute = int(m.group(4)), int(m.group(5))
        second = int(m.group(6)) if m.group(6) is not None else 0
        micro = 0
        if m.group(7) is not None:
            frac = m.group(7)[:6].ljust(6, "0")
            micro = int(frac)
        tz_str = m.group(8)
        parsed = dt.datetime(year, month, day, hour, minute, second, micro)
        if tz_str is not None:
            parsed = parsed.replace(tzinfo=_parse_tz_offset(tz_str))
            parsed = parsed.astimezone(TASHKENT_TZ).replace(tzinfo=None)
        return parsed

    m = _EU_DT_RE.fullmatch(s)
    if m:
        day, month, year = int(m.group(1)), int(m.group(2)), int(m.group(3))
        hour, minute = int(m.group(4)), int(m.group(5))
        second = int(m.group(6)) if m.group(6) is not None else 0
        return dt.datetime(year, month, day, hour, minute, second)

    m = _US_DT_RE.fullmatch(s)
    if m:
        month, day, year = int(m.group(1)), int(m.group(2)), int(m.group(3))
        hour, minute = int(m.group(4)), int(m.group(5))
        second = int(m.group(6)) if m.group(6) is not None else 0
        return dt.datetime(year, month, day, hour, minute, second)

    raise ValueError(f"Invalid datetime: {value!r}")


def parse_date(value) -> dt.date | None:
    if _is_empty(value):
        return None

    if not isinstance(value, str):
        raise ValueError(f"Invalid date type: {type(value).__name__}")

    s = value.strip()

    m = _ISO_DATE_RE.fullmatch(s)
    if m:
        return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))

    m = _EU_DATE_RE.fullmatch(s)
    if m:
        return dt.date(int(m.group(3)), int(m.group(2)), int(m.group(1)))

    m = _US_DATE_RE.fullmatch(s)
    if m:
        return dt.date(int(m.group(3)), int(m.group(1)), int(m.group(2)))

    raise ValueError(f"Invalid date: {value!r}")


def parse_weight(value) -> float | None:
   
    if _is_empty(value):
        return None

    if isinstance(value, bool):
        raise ValueError(f"Invalid weight: {value!r}")

    if isinstance(value, (int, float, Decimal)):
        num = float(value)
        if not math.isfinite(num):
            raise ValueError(f"Invalid weight: {value!r}")
        return round(num, 3)

    if not isinstance(value, str):
        raise ValueError(f"Invalid weight type: {type(value).__name__}")

    s = value.strip()
    m = _WEIGHT_RE.fullmatch(s)
    if not m:
        raise ValueError(f"Invalid weight: {value!r}")

    num = float(m.group(1).replace(",", "."))
    unit = (m.group(2) or "kg").lower()
    if unit == "g":
        num /= 1000.0
    return round(num, 3)


def normalize_phone(value) -> str | None:
    
    if value is None or not isinstance(value, str):
        return None

    digits = _NON_DIGIT_RE.sub("", value)
    if len(digits) == 12 and digits.startswith("998"):
        return f"+{digits}"
    if len(digits) == 9:
        return f"+998{digits}"
    if len(digits) == 10 and digits.startswith("8"):
        return f"+998{digits[1:]}"
    return None
