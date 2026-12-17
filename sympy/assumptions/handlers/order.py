"""
Handlers related to order relations: positive, negative, etc.

Most of what is known about these is in ``sympy.assumptions.number_rules``.
"""
from __future__ import annotations

from sympy.assumptions import Q
from sympy.assumptions.ask import _ask_recursive
from sympy.core import Add, Basic, Mul, Pow, S
from sympy.core.logic import fuzzy_or
from sympy.core.numbers import NaN
from sympy.functions import acos, acot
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
    if expr.is_number:
        return _NegativePredicate_number(expr, assumptions)

@NegativePredicate.register_many(Add, Mul, Pow)
def _(expr, assumptions):
    if expr.is_number:
        return _NegativePredicate_number(expr, assumptions)


# NonZeroPredicate

@NonZeroPredicate.register(Basic)
def _(expr, assumptions):
    if _ask_recursive(Q.real(expr), assumptions) is False:
        return False
    if expr.is_number:
        # if there are no symbols just evalf
        i = expr.evalf(2)
        def nonz(i):
            if getattr(i, '_prec', 1) != 1:
                return i != 0
        return fuzzy_or(nonz(i) for i in i.as_real_imag())

@NonZeroPredicate.register(NaN)
def _(expr, assumptions):
    return None


# PositivePredicate

def _PositivePredicate_number(expr, assumptions):
    return _number_sign(expr, True)

@PositivePredicate.register(Basic)
def _(expr, assumptions):
    if expr.is_number:
        return _PositivePredicate_number(expr, assumptions)

@PositivePredicate.register_many(Add, Mul, Pow)
def _(expr, assumptions):
    if expr.is_number:
        return _PositivePredicate_number(expr, assumptions)

@PositivePredicate.register(MatrixElement)
def _(expr, assumptions):
    if (expr.i == expr.j
            and _ask_recursive(Q.positive_definite(expr.parent), assumptions)):
        return True

@PositivePredicate.register(acos)
def _(expr, assumptions):
    x = expr.args[0]
    if _ask_recursive(Q.nonpositive(x - 1) & Q.nonnegative(x + 1), assumptions):
        return True

@PositivePredicate.register(acot)
def _(expr, assumptions):
    return _ask_recursive(Q.real(expr.args[0]), assumptions)
