"""
This module contains query handlers responsible for calculus queries:
infinitesimal, finite, etc.

Most of what is known about these is in ``sympy.assumptions.number_rules``.
"""
from __future__ import annotations

from sympy.assumptions import Q
from sympy.assumptions.ask import _ask_recursive
from sympy.core import Add, Pow
from sympy.core.cache import cacheit
from sympy.core.symbol import Dummy, Symbol

from ..predicates.calculus import (FinitePredicate, InfinitePredicate,
    PositiveInfinitePredicate, NegativeInfinitePredicate)

__all__ = [
    'FinitePredicate', 'InfinitePredicate', 'PositiveInfinitePredicate',
    'NegativeInfinitePredicate',
]


@FinitePredicate.register(Add)
def _(expr, assumptions):
    """
    * Bounded numbers and symbols -> Bounded
    * Unbounded terms with the same known sign -> Unbounded

    The other terms may be bounded, or of unknown boundedness and of the same
    sign. With different signs the sum can be undefined, as in oo - oo.
    """
    if _finite_terms(expr):
        return True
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

@cacheit
def _finite_terms(expr):
    """
    Whether all terms are numbers or symbols which are finite by their own
    assumptions. This does not depend on the query.
    """
    return all(arg._assumptions.get('finite') if type(arg) in _PLAIN_SYMBOLS
               else arg.is_Number and arg.is_finite for arg in expr.args)


_PLAIN_SYMBOLS = (Symbol, Dummy)


@FinitePredicate.register(Pow)
def _(expr, assumptions):
    """
    * Abs()<=1 ** Positive -> Bounded

    * Abs()>=1 ** Negative -> Bounded

    * Abs()>1 ** Unbounded -> Unbounded
    """
    if not expr.base.is_number:
        return None
    size = abs(expr.base)
    if (size <= 1) == True and _ask_recursive(Q.extended_positive(expr.exp), assumptions):
        return True
    if (size >= 1) == True and _ask_recursive(Q.extended_negative(expr.exp), assumptions):
        return True
    if (size > 1) == True and _ask_recursive(Q.finite(expr.exp), assumptions) is False:
        return False
