"""Canonical Filter Subset AST and 3-valued reference evaluator.

Aligned with Section 3 (Canonical Filter Subset) and Table 12 (Unified Physical Schema).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

ALLOWED_FILTER_FIELDS: frozenset[str] = frozenset(
    {
        "partition_key",
        "brand",
        "product_name",
        "category_id",
        "stock_quantity",
        "price",
        "is_active",
        "version",
    }
)


def _validate_field(field: str) -> None:
    if field not in ALLOWED_FILTER_FIELDS:
        raise ValueError(
            f"Unsupported filter field '{field}'. Allowed: {sorted(ALLOWED_FILTER_FIELDS)}"
        )


class FilterExpr:
    """Base class for Canonical Filter Subset AST nodes."""


@dataclass(frozen=True, slots=True)
class Eq(FilterExpr):
    field: str
    value: str | int | float | bool

    def __post_init__(self) -> None:
        _validate_field(self.field)


@dataclass(frozen=True, slots=True)
class Neq(FilterExpr):
    field: str
    value: str | int | float | bool

    def __post_init__(self) -> None:
        _validate_field(self.field)


@dataclass(frozen=True, slots=True)
class Lt(FilterExpr):
    field: str
    value: int | float

    def __post_init__(self) -> None:
        _validate_field(self.field)


@dataclass(frozen=True, slots=True)
class Lte(FilterExpr):
    field: str
    value: int | float

    def __post_init__(self) -> None:
        _validate_field(self.field)


@dataclass(frozen=True, slots=True)
class Gt(FilterExpr):
    field: str
    value: int | float

    def __post_init__(self) -> None:
        _validate_field(self.field)


@dataclass(frozen=True, slots=True)
class Gte(FilterExpr):
    field: str
    value: int | float

    def __post_init__(self) -> None:
        _validate_field(self.field)


@dataclass(frozen=True, slots=True)
class Between(FilterExpr):
    field: str
    low: int | float
    high: int | float

    def __post_init__(self) -> None:
        _validate_field(self.field)
        if self.low > self.high:
            raise ValueError(f"Between low ({self.low}) > high ({self.high}).")


@dataclass(frozen=True, slots=True)
class IsNull(FilterExpr):
    field: str

    def __post_init__(self) -> None:
        _validate_field(self.field)


@dataclass(frozen=True, slots=True)
class IsNotNull(FilterExpr):
    field: str

    def __post_init__(self) -> None:
        _validate_field(self.field)


@dataclass(frozen=True, slots=True)
class And(FilterExpr):
    children: tuple[FilterExpr, ...]

    def __post_init__(self) -> None:
        if len(self.children) < 2:
            raise ValueError("And requires at least 2 child expressions.")


@dataclass(frozen=True, slots=True)
class Or(FilterExpr):
    children: tuple[FilterExpr, ...]

    def __post_init__(self) -> None:
        if len(self.children) < 2:
            raise ValueError("Or requires at least 2 child expressions.")


@dataclass(frozen=True, slots=True)
class Not(FilterExpr):
    child: FilterExpr


def eval_3vl(expr: FilterExpr, metadata: dict[str, Any]) -> bool | None:
    """Evaluate filter AST under SQL 3-valued logic (True / False / None=UNKNOWN)."""
    if isinstance(expr, IsNull):
        return metadata.get(expr.field) is None
    if isinstance(expr, IsNotNull):
        return metadata.get(expr.field) is not None

    if isinstance(expr, Eq):
        val = metadata.get(expr.field)
        return None if val is None else (val == expr.value)
    if isinstance(expr, Neq):
        val = metadata.get(expr.field)
        return None if val is None else (val != expr.value)
    if isinstance(expr, Lt):
        val = metadata.get(expr.field)
        return None if val is None else (val < expr.value)
    if isinstance(expr, Lte):
        val = metadata.get(expr.field)
        return None if val is None else (val <= expr.value)
    if isinstance(expr, Gt):
        val = metadata.get(expr.field)
        return None if val is None else (val > expr.value)
    if isinstance(expr, Gte):
        val = metadata.get(expr.field)
        return None if val is None else (val >= expr.value)
    if isinstance(expr, Between):
        val = metadata.get(expr.field)
        return None if val is None else (expr.low <= val <= expr.high)

    if isinstance(expr, Not):
        sub = eval_3vl(expr.child, metadata)
        return None if sub is None else (not sub)

    if isinstance(expr, And):
        has_unknown = False
        for child in expr.children:
            res = eval_3vl(child, metadata)
            if res is False:
                return False
            if res is None:
                has_unknown = True
        return None if has_unknown else True

    if isinstance(expr, Or):
        has_unknown = False
        for child in expr.children:
            res = eval_3vl(child, metadata)
            if res is True:
                return True
            if res is None:
                has_unknown = True
        return None if has_unknown else False

    raise TypeError(f"Unsupported FilterExpr node: {type(expr)!r}")


def eval_filter(expr: FilterExpr, metadata: dict[str, Any]) -> bool:
    """Reference filter predicate F(m): returns True iff 3VL evaluation is strictly True."""
    return eval_3vl(expr, metadata) is True
