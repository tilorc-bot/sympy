"""
Handlers for predicates related to set membership: integer, rational, etc.

Most of what is known about these is in ``sympy.assumptions.rules.numbers``.
"""
from __future__ import annotations

from sympy.assumptions import Q
from sympy.assumptions.ask import _ask_recursive
from sympy.assumptions.handlers.common import _evaluable
from sympy.core import Add, Mul, Pow, S
from sympy.core.numbers import AlgebraicNumber, I, pi
from sympy.core.logic import fuzzy_bool
from sympy.core.relational import Eq
from sympy.functions import exp, log
from sympy.functions.elementary.complexes import conjugate
from sympy.matrices import MatrixBase

from ..predicates.sets import (IntegerPredicate, RationalPredicate,
    IrrationalPredicate, RealPredicate, ExtendedRealPredicate,
    HermitianPredicate, ComplexPredicate, ImaginaryPredicate,
    AntihermitianPredicate, AlgebraicPredicate, TranscendentalPredicate)

__all__ = [
    'IntegerPredicate', 'RationalPredicate', 'IrrationalPredicate',
    'RealPredicate', 'ExtendedRealPredicate', 'HermitianPredicate',
    'ComplexPredicate', 'ImaginaryPredicate', 'AntihermitianPredicate',
    'AlgebraicPredicate', 'TranscendentalPredicate',
]


# IntegerPredicate

def _IntegerPredicate_number(expr, assumptions):
    # helper function
        # TODO: round() raises TypeError for a number which is not evaluated,
        # and that is taken to mean that it is not an integer:
        # Q.integer(UnevaluatedExpr(2) + 1) is False. round() raises
        # ValueError for Integral(x, (x, -1, 1)), which is not caught.
        try:
            i = int(expr.round())
            if not (expr - i).equals(0):
                raise TypeError
            return True
        except TypeError:
            return False

@IntegerPredicate.register_many(Add, Pow)
def _(expr, assumptions):
    if _evaluable(expr):
        return _IntegerPredicate_number(expr, assumptions)

@IntegerPredicate.register(Mul)
def _(expr, assumptions):
    """
    * Even/2 -> Integer
    * Odd/2  -> !Integer
    """
    if _evaluable(expr):
        return _IntegerPredicate_number(expr, assumptions)
    if expr.args[0].is_Rational and expr.args[0].q == 2:
        return _ask_recursive(Q.even(2*expr), assumptions)


# RationalPredicate

@RationalPredicate.register_many(Add, Mul)
def _(expr, assumptions):
    if _evaluable(expr):
        if expr.as_real_imag()[1]:
            return False


# RealPredicate

def _RealPredicate_number(expr, assumptions):
    # TODO: evalf raises TypeError for the imaginary part of the divergent
    # Integral(1/x**2, (x, -1, 1)).
    # let as_real_imag() work first since the expression may
    # be simpler to evaluate
    i = expr.as_real_imag()[1].evalf(2)
    if getattr(i, '_prec', 1) != 1:
        return not i
    # allow None to be returned if we couldn't show for sure
    # that i was 0

@RealPredicate.register_many(Add, Mul)
def _(expr, assumptions):
    if _evaluable(expr):
        return _RealPredicate_number(expr, assumptions)

def _is_exp(expr):
    return isinstance(expr, exp) or expr.is_Pow and expr.base is S.Exp1

def _integer_self_power(expr, assumptions):
    """
    * Integer**itself -> Rational, since 0**0 is 1
    """
    if expr.base == expr.exp and _ask_recursive(Q.integer(expr.base), assumptions):
        return True

RationalPredicate.register(Pow)(_integer_self_power)
ComplexPredicate.register(Pow)(_integer_self_power)

@RealPredicate.register(Pow)
def _(expr, assumptions):
    """
    * Integer**itself -> Real
    * b**Imaginary    -> Real if log(b) is imaginary
    """
    if _evaluable(expr):
        return _RealPredicate_number(expr, assumptions)
    if _integer_self_power(expr, assumptions):
        return True
    if _is_exp(expr.base):
        if _ask_recursive(Q.imaginary(expr.base.exp), assumptions):
            if _ask_recursive(Q.imaginary(expr.exp), assumptions):
                return True
        # If the i = (exp's arg)/(I*pi) is an integer or half-integer
        # multiple of I*pi then 2*i will be an integer. In addition,
        # exp(i*I*pi) = (-1)**i so the overall realness of the expr
        # can be determined by replacing exp(i*I*pi) with (-1)**i.
        i = expr.base.exp/I/pi
        if _ask_recursive(Q.integer(2*i), assumptions):
            return _ask_recursive(Q.real((S.NegativeOne**i)**expr.exp), assumptions)
        return

    if (_ask_recursive(Q.imaginary(expr.exp), assumptions)
            and _ask_recursive(Q.imaginary(log(expr.base)), assumptions)):
        # I**I is exp(-pi/2)
        return True


# HermitianPredicate

def _hermitian_product(expr, assumptions):
    """
    Whether a product of hermitian and antihermitian factors, of which at most
    one does not commute, is hermitian (True) or antihermitian (False), unless
    it is zero. A factor which is both is zero and counts as hermitian.
    """
    hermitian = True
    noncommutative = 0
    for arg in expr.args:
        if _ask_recursive(Q.hermitian(arg), assumptions):
            pass
        elif _ask_recursive(Q.antihermitian(arg), assumptions):
            hermitian = not hermitian
        else:
            return None
        if not _ask_recursive(Q.commutative(arg), assumptions):
            noncommutative += 1
            if noncommutative > 1:
                return None
    return hermitian

@HermitianPredicate.register(Mul)
def _(expr, assumptions):
    """
    As long as there is at most only one noncommutative term:

    * Hermitian*Hermitian         -> Hermitian
    * Hermitian*Antihermitian     -> !Hermitian, if not zero
    * Antihermitian*Antihermitian -> Hermitian
    """
    if expr.is_number:
        return None
    hermitian = _hermitian_product(expr, assumptions)
    if hermitian or hermitian is False and _ask_recursive(
            ~Q.zero(expr), assumptions):
        return hermitian

@HermitianPredicate.register(Pow)
def _(expr, assumptions):
    """
    * Hermitian**Integer -> Hermitian, if not 0**Negative
    """
    if expr.is_number:
        return None
    if (_ask_recursive(Q.hermitian(expr.base), assumptions)
            and _ask_recursive(Q.integer(expr.exp), assumptions)
            and _ask_recursive(~Q.zero(expr.base) | ~Q.negative(expr.exp),
                               assumptions)):
        return True

@HermitianPredicate.register(MatrixBase)
def _(mat, assumptions):
    if not mat.is_square:
        return False
    rows, cols = mat.shape
    ret_val = True
    for i in range(rows):
        for j in range(i, cols):
            cond = fuzzy_bool(Eq(mat[i, j], conjugate(mat[j, i])))
            if cond is None:
                ret_val = None
            if cond == False:
                return False
    return ret_val


# ImaginaryPredicate

def _Imaginary_number(expr, assumptions):
    # TODO: evalf raises TypeError for the real part of the divergent
    # Integral(1/x**2, (x, -1, 1)).
    # let as_real_imag() work first since the expression may
    # be simpler to evaluate
    r = expr.as_real_imag()[0].evalf(2)
    if getattr(r, '_prec', 1) != 1:
        return not r
    # allow None to be returned if we couldn't show for sure
    # that r was 0

@ImaginaryPredicate.register_many(Add, Mul)
def _(expr, assumptions):
    if _evaluable(expr):
        return _Imaginary_number(expr, assumptions)

@ImaginaryPredicate.register(Pow)
def _(expr, assumptions):
    """
    * b**Imaginary -> !Imaginary if log(b) is imaginary
    """
    if _evaluable(expr):
        return _Imaginary_number(expr, assumptions)

    if _is_exp(expr.base):
        if _ask_recursive(Q.imaginary(expr.base.exp), assumptions):
            if _ask_recursive(Q.imaginary(expr.exp), assumptions):
                return False
            i = expr.base.exp/I/pi
            if _ask_recursive(Q.integer(2*i), assumptions):
                return _ask_recursive(Q.imaginary((S.NegativeOne**i)**expr.exp), assumptions)

    if (_ask_recursive(Q.imaginary(expr.exp), assumptions)
            and _ask_recursive(Q.imaginary(log(expr.base)), assumptions)):
        return False

@ImaginaryPredicate.register(log)
def _(expr, assumptions):
    x = expr.args[0]
    if _is_exp(x) and x.exp in [I, -I]:
        return True


# AntihermitianPredicate

@AntihermitianPredicate.register(Mul)
def _(expr, assumptions):
    """
    As long as there is at most only one noncommutative term:

    * Hermitian*Hermitian         -> !Antihermitian, if not zero
    * Hermitian*Antihermitian     -> Antihermitian
    * Antihermitian*Antihermitian -> !Antihermitian, if not zero
    """
    if expr.is_number:
        return None
    hermitian = _hermitian_product(expr, assumptions)
    if hermitian is False:
        return True
    if hermitian and _ask_recursive(~Q.zero(expr), assumptions):
        return False

@AntihermitianPredicate.register(Pow)
def _(expr, assumptions):
    """
    * Hermitian**Integer  -> !Antihermitian, if the base is not zero
    * Antihermitian**Even -> !Antihermitian, if the base is not zero
    * Antihermitian**Odd  -> Antihermitian, if not 0**Negative
    """
    if expr.is_number:
        return None
    base, exp = expr.base, expr.exp
    if _ask_recursive(Q.hermitian(base), assumptions):
        if (_ask_recursive(Q.integer(exp), assumptions)
                and _ask_recursive(~Q.zero(base), assumptions)):
            return False
    elif _ask_recursive(Q.antihermitian(base), assumptions):
        if _ask_recursive(Q.even(exp), assumptions):
            if _ask_recursive(~Q.zero(base), assumptions):
                return False
        elif _ask_recursive(Q.odd(exp), assumptions):
            if _ask_recursive(~Q.zero(base) | Q.positive(exp), assumptions):
                return True

@AntihermitianPredicate.register(MatrixBase)
def _(mat, assumptions):
    if not mat.is_square:
        return False
    rows, cols = mat.shape
    ret_val = True
    for i in range(rows):
        for j in range(i, cols):
            cond = fuzzy_bool(Eq(mat[i, j], -conjugate(mat[j, i])))
            if cond is None:
                ret_val = None
            if cond == False:
                return False
    return ret_val


# AlgebraicPredicate

@AlgebraicPredicate.register(AlgebraicNumber)
def _(expr, assumptions):
    return True
