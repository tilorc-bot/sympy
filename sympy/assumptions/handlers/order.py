"""
Handlers related to order relations: positive, negative, etc.

Most of what is known about these is in ``sympy.assumptions.number_rules``.
"""
from __future__ import annotations

from sympy.assumptions import Q
from sympy.assumptions.ask import _ask_recursive
from sympy.assumptions.handlers.common import _evaluable
from sympy.core import Add, Basic, Mul, Pow, S
from sympy.core.logic import fuzzy_or
from sympy.core.numbers import NaN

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


# NegativePredicate

def _number_sign(expr, positive):
    r, i = expr.as_real_imag()
    if r is S.NaN or i is S.NaN:
        return
    if i:
        i = i.evalf(2)
        if getattr(i, '_prec', 1) == 1:
            return
        if i:
            return False
    r = r.evalf(2)
    if getattr(r, '_prec', 1) != 1:
        return r > 0 if positive else r < 0


def _NegativePredicate_number(expr, assumptions):
    return _number_sign(expr, False)

@NegativePredicate.register(Basic)
def _(expr, assumptions):
    if _evaluable(expr):
        return _NegativePredicate_number(expr, assumptions)

@NegativePredicate.register_many(Add, Mul, Pow)
def _(expr, assumptions):
    if _evaluable(expr):
        return _NegativePredicate_number(expr, assumptions)


# NonZeroPredicate

@NonZeroPredicate.register(Basic)
def _(expr, assumptions):
    if _ask_recursive(Q.real(expr), assumptions) is False:
        return False
    if _evaluable(expr):
        # if there are no symbols just evalf
        i = expr.evalf(2)
        def nonz(i):
            if getattr(i, '_prec', 1) != 1:
                return i != 0
        return fuzzy_or(nonz(i) for i in i.as_real_imag())

@NonZeroPredicate.register_many(Add, Mul, Pow)
def _(expr, assumptions):
    # There are rules for these.
    return None

@NonZeroPredicate.register(NaN)
def _(expr, assumptions):
    return None


# PositivePredicate

def _PositivePredicate_number(expr, assumptions):
    return _number_sign(expr, True)

@PositivePredicate.register(Basic)
def _(expr, assumptions):
    if _evaluable(expr):
        return _PositivePredicate_number(expr, assumptions)

@PositivePredicate.register_many(Add, Mul, Pow)
def _(expr, assumptions):
    if _evaluable(expr):
        return _PositivePredicate_number(expr, assumptions)
