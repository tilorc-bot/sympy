"""
Handlers for keys related to number theory: prime, even, odd, etc.

Most of what is known about these is in ``sympy.assumptions.number_rules``.
"""
from __future__ import annotations

from sympy.assumptions import Q
from sympy.assumptions.ask import _ask_recursive
from sympy.core import Mul

from ..predicates.ntheory import (PrimePredicate, CompositePredicate,
    EvenPredicate, OddPredicate)

__all__ = [
    'PrimePredicate', 'CompositePredicate', 'EvenPredicate', 'OddPredicate',
]


@EvenPredicate.register(Mul)
def _(expr, assumptions):
    """
    Integer * Integer -> Even if Integer + Integer = Odd
    """
    if not all(_ask_recursive(Q.integer(arg), assumptions) for arg in expr.args):
        return None
    for a, b in zip(expr.args, expr.args[1:]):
        if a != 1 and _ask_recursive(Q.odd(a + b), assumptions):
            return True
