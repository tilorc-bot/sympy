"""
This module defines base class for handlers and some core handlers:
``Q.commutative`` and ``Q.is_true``.
"""
from __future__ import annotations

from sympy.assumptions import Q
from sympy.assumptions.ask import _ask_recursive
from sympy.core import Basic
from sympy.core.logic import _fuzzy_group

from ..predicates.common import CommutativePredicate, IsTruePredicate

__all__ = ['CommutativePredicate', 'IsTruePredicate', 'test_closed_group']


# CommutativePredicate

@CommutativePredicate.register(Basic)
def _(expr, assumptions):
    if expr.is_commutative is False:
        return False
    for arg in expr.args:
        if not _ask_recursive(Q.commutative(arg), assumptions):
            return False
    return True


#### Helper methods
def test_closed_group(expr, assumptions, key):
    """
    Test for membership in a group with respect
    to the current operation.
    """
    return _fuzzy_group(
        (_ask_recursive(key(a), assumptions) for a in expr.args), quick_exit=True)
