"""
Numerical evaluation of expressions without symbols, such as ``sqrt(2) - 1``.
"""
from __future__ import annotations

from sympy.core.numbers import Float, int_valued
from sympy.core.singleton import S
from sympy.ntheory.primetest import isprime


def _is_nonzero(x):
    """Whether x is nonzero, or ``None`` if evalf cannot tell."""
    if x is S.Zero:
        return False
    x = x.evalf(2)
    if getattr(x, '_prec', 1) != 1:
        return bool(x)
    return None


def sign_and_reality(expr):
    """
    The predicates among positive, negative, zero, real and imaginary which the
    value of ``expr`` decides, as pairs of a name and a truth value.
    """
    r, i = expr.as_real_imag()
    if r is S.NaN or i is S.NaN:
        return []
    has_imaginary_part = _is_nonzero(i)
    if has_imaginary_part is None:
        return []
    if has_imaginary_part:
        has_real_part = _is_nonzero(r)
        if has_real_part is None:
            return [('real', False)]
        return [('real', False), ('imaginary', not has_real_part)]
    if r is S.Zero:
        return [('zero', True)]
    if _is_nonzero(r):
        return [('positive' if r.evalf(2) > 0 else 'negative', True)]
    return [('real', True)]


def _is_far_from_integers(x):
    """Whether the value of x to 15 digits shows that it is not an integer."""
    x = x.evalf(15)
    if getattr(x, '_prec', 1) == 1 or not abs(x) < 10**6:
        return False
    return 10**-6 < abs(x) % 1 < 1 - 10**-6


def nearest_integer(expr):
    """
    The integer nearest to ``expr`` and whether they are equal, which can be
    ``None``.
    """
    if _is_far_from_integers(expr.as_real_imag()[0]):
        return None, False
    try:
        i = int(expr.round())
    except TypeError:
        return None, False
    if _is_nonzero(expr.as_real_imag()[0] - i):
        return i, False
    return i, (expr - i).equals(0)


def is_integer_number(expr):
    return nearest_integer(expr)[1]


def is_even_number(expr):
    if isinstance(expr, Float):
        return None if int_valued(expr) else False
    i, equal = nearest_integer(expr)
    return i % 2 == 0 if equal else equal


def is_prime_number(expr):
    i, equal = nearest_integer(expr)
    if equal and expr.has(Float):
        # A Float only stands for an approximate value.
        return None
    return isprime(i) if equal else equal
