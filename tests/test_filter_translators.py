"""Unit tests for Task 1.4: Canonical Filter Subset AST, 3VL evaluator & 3 translators."""

from __future__ import annotations

import pytest

from vdb_verifier.filters.ast import (
    And,
    Between,
    Eq,
    Gt,
    IsNotNull,
    IsNull,
    Neq,
    Not,
    Or,
    eval_3vl,
    eval_filter,
)
from vdb_verifier.filters.translators import (
    to_milvus_expr,
    to_postgres_sql,
    to_qdrant_filter,
)


def test_filter_ast_rejects_unknown_field() -> None:
    with pytest.raises(ValueError):
        Eq("drop_table_injection", "x")


def test_eval_3vl_and_null_semantics() -> None:
    expr = Or((And((Eq("brand", "Alpha"), Between("price", 10.0, 50.0))), IsNull("brand")))

    assert eval_filter(expr, {"brand": "Alpha", "price": 25.0}) is True
    assert eval_filter(expr, {"brand": None, "price": 999.0}) is True
    assert eval_filter(expr, {"brand": "Beta", "price": 25.0}) is False

    # SQL 3VL: NULL compared with != yields UNKNOWN (None), so eval_filter is False
    neq_expr = Neq("brand", "Alpha")
    assert eval_3vl(neq_expr, {"brand": None}) is None
    assert eval_filter(neq_expr, {"brand": None}) is False
    assert eval_filter(Not(neq_expr), {"brand": None}) is False


def test_translators_postgres_qdrant_milvus() -> None:
    expr = Or(
        (
            And((Eq("brand", "X"), Eq("is_active", True), Neq("category_id", 5), Between("price", 10.0, 50.0))),
            And((IsNull("brand"), Gt("stock_quantity", 0), IsNotNull("product_name"))),
        )
    )

    sql, params = to_postgres_sql(expr)
    assert "brand = %s" in sql
    assert "is_active = %s" in sql
    assert "category_id <> %s" in sql
    assert "price BETWEEN %s AND %s" in sql
    assert "(brand IS NULL)" in sql
    assert "(product_name IS NOT NULL)" in sql
    assert params == ["X", True, 5, 10.0, 50.0, 0]

    qd = to_qdrant_filter(expr)
    assert "should" in qd
    assert len(qd["should"]) == 2
    assert qd["should"][0]["must"][0] == {"must": [{"key": "brand", "match": {"value": "X"}}]}

    mv = to_milvus_expr(expr)
    assert 'brand == "X"' in mv
    assert "is_active == true" in mv
    assert "category_id != 5" in mv
    assert "(price >= 10.0 && price <= 50.0)" in mv
    assert "(brand is null)" in mv
    assert "(product_name is not null)" in mv
