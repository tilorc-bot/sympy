"""
Handlers related to order relations: positive, negative, etc.

Most of what is known about these is in ``sympy.assumptions.number_rules``.
"""
from __future__ import annotations

from sympy.assumptions import Q
from sympy.assumptions.ask import _ask_recursive
from sympy.matrices.expressions.matexpr import MatrixElement

from ..predicates.order import (NegativePredicate, NonNegativePredicate,
    NonZeroPredicate, ZeroPredicate, NonPositivePredicate, PositivePredicate,
    ExtendedNegativePredicate, ExtendedNonNegativePredicate,
    ExtendedNonPositivePredicate, ExtendedNonZeroPredicate,
    ExtendedPositivePredicate,)

__all__ = [
    'NegativePredicate', 'NonNegativePredicate', 'NonZeroPredicate',
    'ZeroPredicate', 'NonPositivePredicate', 'PositivePredicate',
    'ExtendedNegativePredicate', 'ExtendedNonNegativePredicate',
    'ExtendedNonPositivePredicate', 'ExtendedNonZeroPredicate',
    'ExtendedPositivePredicate',
]


@PositivePredicate.register(MatrixElement)
def _(expr, assumptions):
    if (expr.i == expr.j
            and _ask_recursive(Q.positive_definite(expr.parent), assumptions)):
        return True
