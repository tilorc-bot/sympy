"""
Handlers for predicates related to set membership: integer, rational, etc.

Most of what is known about these is in ``sympy.assumptions.number_rules``.
"""
from __future__ import annotations

from sympy.assumptions import Q
from sympy.assumptions.ask import _ask_recursive
from sympy.core import Add, Mul, Pow, S, Symbol
from sympy.core.numbers import AlgebraicNumber, I, pi
from sympy.core.logic import fuzzy_bool
from sympy.core.relational import Eq
from sympy.functions import exp, log
from sympy.functions.elementary.complexes import conjugate
from sympy.matrices import MatrixBase
from sympy.matrices.expressions.matexpr import MatrixElement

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
        try:
            i = int(expr.round())
            if not (expr - i).equals(0):
                raise TypeError
            return True
        except TypeError:
            return False

@IntegerPredicate.register_many(Add, Pow)
def _(expr, assumptions):
    if expr.is_number:
        return _IntegerPredicate_number(expr, assumptions)

@IntegerPredicate.register(Mul)
def _(expr, assumptions):
    """
    * Even/2             -> Integer
    * Odd/2              -> !Integer
    * Integer*Irrational -> !Integer
    """
    if expr.is_number:
        return _IntegerPredicate_number(expr, assumptions)
    if expr.args[0].is_Rational and expr.args[0].q == 2:
        return _ask_recursive(Q.even(2*expr), assumptions)
    irrational = 0
    for arg in expr.args:
        if _ask_recursive(Q.irrational(arg), assumptions):
            irrational += 1
        elif not _ask_recursive(Q.integer(arg), assumptions):
            return None
    if irrational == 1:
        return False

@IntegerPredicate.register(MatrixElement)
def _(expr, assumptions):
    return _ask_recursive(Q.integer_elements(expr.args[0]), assumptions)


# RationalPredicate

@RationalPredicate.register_many(Add, Mul)
def _(expr, assumptions):
    if expr.is_number:
        if expr.as_real_imag()[1]:
            return False


# RealPredicate

def _RealPredicate_number(expr, assumptions):
    # let as_real_imag() work first since the expression may
    # be simpler to evaluate
    i = expr.as_real_imag()[1].evalf(2)
    if getattr(i, '_prec', 1) != 1:
        return not i
    # allow None to be returned if we couldn't show for sure
    # that i was 0

@RealPredicate.register_many(Add, Mul)
def _(expr, assumptions):
    if expr.is_number:
        return _RealPredicate_number(expr, assumptions)

def _is_exp(expr):
    return isinstance(expr, exp) or expr.is_Pow and expr.base is S.Exp1

@RealPredicate.register(Pow)
def _(expr, assumptions):
    """
    * b**Imaginary -> Real if log(b) is imaginary and b != 0
                      and exponent != integer multiple of I*pi/log(b)
    """
    if expr.is_number:
        return _RealPredicate_number(expr, assumptions)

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

    if _ask_recursive(Q.imaginary(expr.exp), assumptions):
        # I**i -> real, log(I) is imag;
        # (2*I)**i -> complex, log(2*I) is not imag
        imlog = _ask_recursive(Q.imaginary(log(expr.base)), assumptions)
        if imlog or expr.base.is_number:
            return imlog

@RealPredicate.register(MatrixElement)
def _(expr, assumptions):
    return _ask_recursive(Q.real_elements(expr.args[0]), assumptions)


# HermitianPredicate

@HermitianPredicate.register(Mul)
def _(expr, assumptions):
    """
    As long as there is at most only one noncommutative term:

    * Hermitian*Hermitian         -> Hermitian
    * Hermitian*Antihermitian     -> !Hermitian
    * Antihermitian*Antihermitian -> Hermitian
    """
    if expr.is_number:
        return None
    nccount = 0
    result = True
    for arg in expr.args:
        if _ask_recursive(Q.antihermitian(arg), assumptions):
            result = result ^ True
        elif not _ask_recursive(Q.hermitian(arg), assumptions):
            break
        if _ask_recursive(~Q.commutative(arg), assumptions):
            nccount += 1
            if nccount > 1:
                break
    else:
        return result

@HermitianPredicate.register(Pow)
def _(expr, assumptions):
    """
    * Hermitian**Integer -> Hermitian
    """
    if expr.is_number:
        return None
    if _ask_recursive(Q.hermitian(expr.base), assumptions):
        if _ask_recursive(Q.integer(expr.exp), assumptions):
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


# ComplexPredicate

@ComplexPredicate.register(MatrixElement)
def _(expr, assumptions):
    return _ask_recursive(Q.complex_elements(expr.args[0]), assumptions)


# ImaginaryPredicate

def _Imaginary_number(expr, assumptions):
    # let as_real_imag() work first since the expression may
    # be simpler to evaluate
    r = expr.as_real_imag()[0].evalf(2)
    if getattr(r, '_prec', 1) != 1:
        return not r
    # allow None to be returned if we couldn't show for sure
    # that r was 0

@ImaginaryPredicate.register(Add)
def _(expr, assumptions):
    """
    * Imaginary + Imaginary -> Imaginary
    * Imaginary + Complex   -> ?
    * Imaginary + Real      -> !Imaginary
    """
    if expr.is_number:
        return _Imaginary_number(expr, assumptions)

    reals = 0
    for arg in expr.args:
        if _ask_recursive(Q.imaginary(arg), assumptions):
            pass
        elif _ask_recursive(Q.real(arg), assumptions):
            reals += 1
        else:
            return None
    if reals == 0:
        return True
    if reals in (1, len(expr.args)):
        # two reals could sum 0 thus giving an imaginary
        return False

@ImaginaryPredicate.register(Mul)
def _(expr, assumptions):
    """
    * Real*Imaginary      -> Imaginary
    * Imaginary*Imaginary -> Real
    """
    if expr.is_number:
        return _Imaginary_number(expr, assumptions)
    result = False
    for arg in expr.args:
        if _ask_recursive(Q.imaginary(arg), assumptions):
            result = result ^ True
        elif not _ask_recursive(Q.real(arg), assumptions):
            return None
    return result

@ImaginaryPredicate.register(Pow)
def _(expr, assumptions):
    """
    * b**Imaginary -> !Imaginary if exponent is an integer
                      multiple of I*pi/log(b)
    """
    if expr.is_number:
        return _Imaginary_number(expr, assumptions)

    if _is_exp(expr.base):
        if _ask_recursive(Q.imaginary(expr.base.exp), assumptions):
            if _ask_recursive(Q.imaginary(expr.exp), assumptions):
                return False
            i = expr.base.exp/I/pi
            if _ask_recursive(Q.integer(2*i), assumptions):
                return _ask_recursive(Q.imaginary((S.NegativeOne**i)**expr.exp), assumptions)

    if _ask_recursive(Q.imaginary(expr.exp), assumptions):
        imlog = _ask_recursive(Q.imaginary(log(expr.base)), assumptions)
        if imlog is not None:
            # I**i -> real; (2*I)**i -> complex ==> not imaginary
            return False

    # Negative**(Integer/2) -> Imaginary
    if (_ask_recursive(Q.negative(expr.base), assumptions)
            and _ask_recursive(Q.integer(2*expr.exp), assumptions)
            and not _ask_recursive(Q.integer(expr.exp), assumptions)):
        return True

@ImaginaryPredicate.register(log)
def _(expr, assumptions):
    x = expr.args[0]
    if _is_exp(x) and x.exp in [I, -I]:
        return True
    if (_ask_recursive(Q.real(x), assumptions) is not True
            and _ask_recursive(Q.imaginary(x), assumptions) is False):
        return False


# AntihermitianPredicate

@AntihermitianPredicate.register(Symbol)
def _(expr, assumptions):
    """
    * Real -> !Antihermitian
    """
    if (_ask_recursive(Q.real(expr), assumptions)
            and not _ask_recursive(Q.zero(expr), assumptions)):
        return False

@AntihermitianPredicate.register(Mul)
def _(expr, assumptions):
    """
    As long as there is at most only one noncommutative term:

    * Hermitian*Hermitian         -> !Antihermitian
    * Hermitian*Antihermitian     -> Antihermitian
    * Antihermitian*Antihermitian -> !Antihermitian
    """
    if expr.is_number:
        return None
    nccount = 0
    result = False
    for arg in expr.args:
        if _ask_recursive(Q.antihermitian(arg), assumptions):
            result = result ^ True
        elif not _ask_recursive(Q.hermitian(arg), assumptions):
            break
        if _ask_recursive(~Q.commutative(arg), assumptions):
            nccount += 1
            if nccount > 1:
                break
    else:
        return result

@AntihermitianPredicate.register(Pow)
def _(expr, assumptions):
    """
    * Hermitian**Integer  -> !Antihermitian
    * Antihermitian**Even -> !Antihermitian
    * Antihermitian**Odd  -> Antihermitian
    """
    if expr.is_number:
        return None
    if _ask_recursive(Q.hermitian(expr.base), assumptions):
        if _ask_recursive(Q.integer(expr.exp), assumptions):
            return False
    elif _ask_recursive(Q.antihermitian(expr.base), assumptions):
        if _ask_recursive(Q.even(expr.exp), assumptions):
            return False
        elif _ask_recursive(Q.odd(expr.exp), assumptions):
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
