"""Translators from Canonical Filter Subset AST to PostgreSQL SQL WHERE,
Qdrant JSON Payload Filter, and Milvus Boolean Expression.

Aligned with Section 3 (Canonical Filter Subset table, p. 8).
"""

from __future__ import annotations

from typing import Any

from vdb_verifier.filters.ast import (
    And,
    Between,
    Eq,
    FilterExpr,
    Gt,
    Gte,
    IsNotNull,
    IsNull,
    Lt,
    Lte,
    Neq,
    Not,
    Or,
)


def to_postgres_sql(expr: FilterExpr) -> tuple[str, list[Any]]:
    """Translate Canonical Filter AST to parameterized PostgreSQL SQL WHERE clause."""
    params: list[Any] = []

    def _compile(node: FilterExpr) -> str:
        if isinstance(node, Eq):
            params.append(node.value)
            return f"{node.field} = %s"
        if isinstance(node, Neq):
            params.append(node.value)
            return f"{node.field} <> %s"
        if isinstance(node, Lt):
            params.append(node.value)
            return f"{node.field} < %s"
        if isinstance(node, Lte):
            params.append(node.value)
            return f"{node.field} <= %s"
        if isinstance(node, Gt):
            params.append(node.value)
            return f"{node.field} > %s"
        if isinstance(node, Gte):
            params.append(node.value)
            return f"{node.field} >= %s"
        if isinstance(node, Between):
            params.append(node.low)
            params.append(node.high)
            return f"({node.field} BETWEEN %s AND %s)"
        if isinstance(node, IsNull):
            return f"({node.field} IS NULL)"
        if isinstance(node, IsNotNull):
            return f"({node.field} IS NOT NULL)"
        if isinstance(node, Not):
            return f"(NOT ({_compile(node.child)}))"
        if isinstance(node, And):
            inner = " AND ".join(f"({_compile(c)})" for c in node.children)
            return f"({inner})"
        if isinstance(node, Or):
            inner = " OR ".join(f"({_compile(c)})" for c in node.children)
            return f"({inner})"
        raise TypeError(f"Unsupported FilterExpr node: {type(node)!r}")

    return _compile(expr), params


def to_qdrant_filter(expr: FilterExpr) -> dict[str, Any]:
    """Translate Canonical Filter AST to Qdrant JSON Payload Filter dict."""
    if isinstance(expr, Eq):
        return {"must": [{"key": expr.field, "match": {"value": expr.value}}]}
    if isinstance(expr, Neq):
        # Match SQL 3VL: field must not be null/empty and must not equal value
        return {
            "must_not": [
                {"is_null": {"key": expr.field}},
                {"is_empty": {"key": expr.field}},
                {"key": expr.field, "match": {"value": expr.value}},
            ]
        }
    if isinstance(expr, Lt):
        return {"must": [{"key": expr.field, "range": {"lt": expr.value}}]}
    if isinstance(expr, Lte):
        return {"must": [{"key": expr.field, "range": {"lte": expr.value}}]}
    if isinstance(expr, Gt):
        return {"must": [{"key": expr.field, "range": {"gt": expr.value}}]}
    if isinstance(expr, Gte):
        return {"must": [{"key": expr.field, "range": {"gte": expr.value}}]}
    if isinstance(expr, Between):
        return {"must": [{"key": expr.field, "range": {"gte": expr.low, "lte": expr.high}}]}
    if isinstance(expr, IsNull):
        return {
            "should": [
                {"is_null": {"key": expr.field}},
                {"is_empty": {"key": expr.field}},
            ]
        }
    if isinstance(expr, IsNotNull):
        return {
            "must_not": [
                {"is_null": {"key": expr.field}},
                {"is_empty": {"key": expr.field}},
            ]
        }
    if isinstance(expr, Not):
        return {"must_not": [to_qdrant_filter(expr.child)]}
    if isinstance(expr, And):
        return {"must": [to_qdrant_filter(c) for c in expr.children]}
    if isinstance(expr, Or):
        return {"should": [to_qdrant_filter(c) for c in expr.children]}
    raise TypeError(f"Unsupported FilterExpr node: {type(expr)!r}")


def _milvus_literal(value: str | float | bool) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str):
        escaped = value.replace("\\", "\\\\").replace('"', '\\"')
        return f'"{escaped}"'
    return str(value)


def to_milvus_expr(expr: FilterExpr) -> str:
    """Translate Canonical Filter AST to Milvus 2.6.x Boolean Expression."""
    if isinstance(expr, Eq):
        return f"{expr.field} == {_milvus_literal(expr.value)}"
    if isinstance(expr, Neq):
        return f"{expr.field} != {_milvus_literal(expr.value)}"
    if isinstance(expr, Lt):
        return f"{expr.field} < {_milvus_literal(expr.value)}"
    if isinstance(expr, Lte):
        return f"{expr.field} <= {_milvus_literal(expr.value)}"
    if isinstance(expr, Gt):
        return f"{expr.field} > {_milvus_literal(expr.value)}"
    if isinstance(expr, Gte):
        return f"{expr.field} >= {_milvus_literal(expr.value)}"
    if isinstance(expr, Between):
        return (
            f"({expr.field} >= {_milvus_literal(expr.low)} && "
            f"{expr.field} <= {_milvus_literal(expr.high)})"
        )
    if isinstance(expr, IsNull):
        return f"({expr.field} is null)"
    if isinstance(expr, IsNotNull):
        return f"({expr.field} is not null)"
    if isinstance(expr, Not):
        return f"(not ({to_milvus_expr(expr.child)}))"
    if isinstance(expr, And):
        inner = " && ".join(f"({to_milvus_expr(c)})" for c in expr.children)
        return f"({inner})"
    if isinstance(expr, Or):
        inner = " || ".join(f"({to_milvus_expr(c)})" for c in expr.children)
        return f"({inner})"
    raise TypeError(f"Unsupported FilterExpr node: {type(expr)!r}")
