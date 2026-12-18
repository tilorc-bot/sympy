"""
Handlers for keys related to number theory: prime, even, odd, etc.

Most of what is known about these is in ``sympy.assumptions.rules.numbers``.
"""
from __future__ import annotations

from sympy.assumptions import Q
from sympy.assumptions.ask import _ask_recursive
from sympy.assumptions.handlers.common import _evaluable
from sympy.core import Add, Basic, Float, Mul, Pow
from sympy.core.numbers import NaN, int_valued
from sympy.ntheory import isprime

from ..predicates.ntheory import (PrimePredicate, CompositePredicate,
    EvenPredicate, OddPredicate)

__all__ = [
    'PrimePredicate', 'CompositePredicate', 'EvenPredicate', 'OddPredicate',
]


# PrimePredicate

def _PrimePredicate_number(expr, assumptions):
    # helper method
    # TODO: round() raises TypeError for a number which is not evaluated, and
    # that is taken to mean that it is not prime: Q.prime(UnevaluatedExpr(2))
    # and Q.prime(Mod(7, 5, evaluate=False)) are False. round() raises
    # ValueError for Integral(x, (x, -1, 1)), which is not caught.
    exact = not expr.atoms(Float)
    try:
        i = int(expr.round())
        if (expr - i).equals(0) is False:
            raise TypeError
    except TypeError:
        return False
    if exact:
        return isprime(i)
    # when not exact, we won't give a True or False
    # since the number represents an approximate value

@PrimePredicate.register(Basic)
def _(expr, assumptions):
    if _evaluable(expr):
        return _PrimePredicate_number(expr, assumptions)

@PrimePredicate.register_many(Mul, Pow)
def _(expr, assumptions):
    if _evaluable(expr):
        return _PrimePredicate_number(expr, assumptions)

@PrimePredicate.register(NaN)
def _(expr, assumptions):
    return None


# EvenPredicate

def _EvenPredicate_number(expr, assumptions):
    # helper method
    # TODO: round() raises TypeError for a number which is not evaluated, and
    # that is taken to mean that it is not even: Q.even(UnevaluatedExpr(0)) is
    # False, and so Q.odd(Mod(10, 5, evaluate=False)) is True. round() raises
    # ValueError for Integral(x, (x, -1, 1)), which is not caught.
    if isinstance(expr, (float, Float)):
        if int_valued(expr):
            return None
        return False
    try:
        i = int(expr.round())
    except TypeError:
        return False
    if not (expr - i).equals(0):
        return False
    return i % 2 == 0

@EvenPredicate.register(Basic)
def _(expr, assumptions):
    if _evaluable(expr):
        return _EvenPredicate_number(expr, assumptions)

@EvenPredicate.register_many(Add, Pow)
def _(expr, assumptions):
    if _evaluable(expr):
        return _EvenPredicate_number(expr, assumptions)

@EvenPredicate.register(NaN)
def _(expr, assumptions):
    return None

@EvenPredicate.register(Mul)
def _(expr, assumptions):
    """
    Integer * Integer -> Even if Integer + Integer = Odd
    """
    if _evaluable(expr):
        return _EvenPredicate_number(expr, assumptions)
    if not all(_ask_recursive(Q.integer(arg), assumptions) for arg in expr.args):
        return None
    for a, b in zip(expr.args, expr.args[1:]):
        if a != 1 and _ask_recursive(Q.odd(a + b), assumptions):
            return True
