"""
This module defines base class for handlers and some core handlers:
``Q.commutative`` and ``Q.is_true``.
"""
from __future__ import annotations

from sympy.assumptions import Q
from sympy.assumptions.ask import _ask_recursive
from sympy.concrete.expr_with_limits import ExprWithLimits
from sympy.core import Basic
from sympy.core.numbers import ComplexInfinity, Infinity, NaN, NegativeInfinity
from sympy.core.logic import _fuzzy_group

from ..predicates.common import CommutativePredicate, IsTruePredicate

__all__ = ['CommutativePredicate', 'IsTruePredicate', 'test_closed_group']


# CommutativePredicate

@CommutativePredicate.register(Basic)
def _(expr, assumptions):
    # TODO: an expression with a noncommutative argument can be commutative
    # under the assumptions: with a noncommutative d, Q.commutative(x*d)
    # given Q.zero(x) is False, and x*d is 0.
    if expr.is_commutative is False:
        return False
    for arg in expr.args:
        if not _ask_recursive(Q.commutative(arg), assumptions):
            return False
    return True


#### Helper methods

def _evaluable(expr):
    """
    Whether the expression is a number which can be evaluated numerically. A
    number with an infinity or nan in it cannot: evaluation does not tell
    infinities apart, and raises for some of them. The limits of a sum or an
    integral are not part of its value and may be infinite.
    """
    return expr.is_number and not _has_infinity(expr)


def _has_infinity(expr):
    if isinstance(expr, _INFINITIES):
        return True
    if isinstance(expr, ExprWithLimits):
        return _has_infinity(expr.function)
    return any(_has_infinity(arg) for arg in expr.args)


_INFINITIES = (Infinity, NegativeInfinity, ComplexInfinity, NaN)


def test_closed_group(expr, assumptions, key):
    """
    Test for membership in a group with respect
    to the current operation.
    """
    return _fuzzy_group(
        (_ask_recursive(key(a), assumptions) for a in expr.args), quick_exit=True)
