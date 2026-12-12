"""Canonical wire types shared by the console and HTTP interface."""

from fractions import Fraction
from hashlib import sha256
import json
from collections.abc import Mapping
import re


class InputError(ValueError):
    def __init__(self, message, code="invalid", status=400):
        super().__init__(message)
        self.code = code
        self.status = status


def missing(label):
    return InputError(f"{label} does not exist", "not_found", 404)


def conflict(message):
    return InputError(message, "conflict", 409)


def record(value, required=(), optional=()):
    if not isinstance(value, Mapping):
        raise InputError("body must be an object")
    absent = set(required) - value.keys()
    unknown = value.keys() - set(required) - set(optional)
    if absent:
        raise InputError(f"missing fields: {', '.join(sorted(absent))}")
    if unknown:
        raise InputError(f"unknown fields: {', '.join(sorted(unknown))}")
    return value


def key(value, label):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,47}", value):
        raise InputError(f"{label} must be a 1–48 character identifier")
    return value


def integer(value, label, low, high):
    if type(value) is not int or not low <= value <= high:
        raise InputError(f"{label} must be an integer between {low} and {high}")
    return value


def ratio(value, label):
    if type(value) is int and 0 <= value <= 1_000_000_000:
        return Fraction(value)
    if not isinstance(value, str) or not re.fullmatch(r"(0|[1-9][0-9]{0,9})(/[1-9][0-9]{0,8})?", value):
        raise InputError(f"{label} must be a nonnegative rational")
    return Fraction(value)


def selected(value, choices, label):
    if not isinstance(value, str) or value not in choices:
        raise InputError(f"{label} must be one of {', '.join(choices)}")
    return value


def array(value, label, max_length):
    if not isinstance(value, list) or len(value) > max_length:
        raise InputError(f"{label} must be an array of at most {max_length} entries")
    return value


def render(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def fingerprint(value):
    return sha256(render(value).encode("utf-8")).hexdigest()


def _object(pairs):
    value = {}
    for name, item in pairs:
        if name in value:
            raise InputError(f"duplicate JSON field: {name}")
        value[name] = item
    return value


def decode(text):
    def invalid_constant(_):
        raise InputError("nonfinite JSON constants are invalid")

    try:
        return json.loads(text, object_pairs_hook=_object, parse_constant=invalid_constant)
    except (UnicodeError, ValueError, OverflowError) as exc:
        if isinstance(exc, InputError):
            raise
        raise InputError("invalid JSON") from exc
