"""
This module contains query handlers responsible for calculus queries:
infinitesimal, finite, etc.

Most of what is known about these is in ``sympy.assumptions.number_rules``.
"""
from __future__ import annotations

from sympy.assumptions import Q
from sympy.assumptions.ask import _ask_recursive
from sympy.core import Add, Pow
from sympy.functions import log

from ..predicates.calculus import (FinitePredicate, InfinitePredicate,
    PositiveInfinitePredicate, NegativeInfinitePredicate)

__all__ = [
    'FinitePredicate', 'InfinitePredicate', 'PositiveInfinitePredicate',
    'NegativeInfinitePredicate',
]


@FinitePredicate.register(Add)
def _(expr, assumptions):
    """
    * Unbounded terms with the same known sign -> Unbounded

    The other terms may be bounded, or of unknown boundedness and of the same
    sign. With different signs the sum can be undefined, as in oo - oo.
    """
    signs = set()
    unbounded = False
    for arg in expr.args:
        finite = _ask_recursive(Q.finite(arg), assumptions)
        if finite:
            continue
        signs.add(_ask_recursive(Q.extended_positive(arg), assumptions))
        if None in signs or len(signs) > 1:
            return None
        if finite is False:
            unbounded = True
    if unbounded:
        return False

@FinitePredicate.register(Pow)
def _(expr, assumptions):
    """
    * Abs()<=1 ** Positive -> Bounded

    * Abs()>=1 ** Negative -> Bounded

    * Abs()>=1 ** Unbounded -> Unbounded
    """
    if not expr.base.is_number:
        return None
    size = abs(expr.base)
    if (size <= 1) == True and _ask_recursive(Q.extended_positive(expr.exp), assumptions):
        return True
    if (size >= 1) == True:
        if _ask_recursive(Q.extended_negative(expr.exp), assumptions):
            return True
        if _ask_recursive(Q.finite(expr.exp), assumptions) is False:
            return False

@FinitePredicate.register(log)
def _(expr, assumptions):
    if _ask_recursive(Q.infinite(expr.args[0]), assumptions):
        return False
    if _ask_recursive(~Q.zero(expr.args[0]), assumptions):
        return True
