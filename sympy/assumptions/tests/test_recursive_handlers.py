"""Soundness checks for the recursive step of ask.

A witness rules out one answer. Allow None unless both answers are
possible (then require None), or a known answer needs to be preserved.
"""
from __future__ import annotations

import pytest

from sympy.abc import n, x, y, z
from sympy.assumptions.ask import Q, _ask_recursive
from sympy.core import Add, Float, I, Pow, S, Symbol, oo, pi, zoo
from sympy.functions import (
    Abs, acos, acot, atan, atanh, cos, exp, factorial, im, log, re, sin, sqrt,
)
from sympy.matrices import Matrix
from sympy.matrices.expressions import (
    BlockMatrix, Determinant, HadamardProduct, Identity, MatPow, MatrixSymbol,
    OneMatrix, Trace, ZeroMatrix,
)
from sympy.matrices.expressions.factorizations import EigenValues, EigenVectors


@pytest.mark.parametrize("query, assumptions", [
    (Q.finite(2**x), ~Q.finite(x)),  # x = oo or -oo
    (Q.finite(log(x)), ~Q.zero(x)),
    (Q.finite(2*sin(x)), True),
    (Q.finite(sin(x)**2), True),
    (Q.finite(cos(x)**2), True),
    (Q.finite(cos(x) + sin(x)), True),
    (Q.finite(sin(x)**x), True),  # x = -pi
    (Q.finite(cos(x)**x), True),  # x = -pi/2
    (Q.complex(exp(x)), True),
    (Q.complex(Abs(x)), True),
    (Q.complex(re(x)), True),
    (Q.complex(im(x)), True),
    (Q.real(re(x)), True),
    (Q.real(im(x)), True),
    (Q.complex(x**y), Q.complex(x) & Q.complex(y)),
    (Q.algebraic(x**y), Q.algebraic(x) & Q.rational(y)),
    (Q.real(1/sqrt(x)), Q.nonnegative(x)),
    (Q.nonzero(2**x), Q.real(2**x)),  # 2**(-oo) = 0
    (Q.positive(Abs(x)), ~Q.zero(x)),
    (Q.nonnegative(Abs(x)), True),
], ids=str)
def test_finiteness_and_poles(query, assumptions):
    assert _ask_recursive(query, assumptions) is None


@pytest.mark.parametrize("f", [sin, cos])
@pytest.mark.parametrize("predicate, argument, assumptions", [
    (Q.finite, x, True),
    (Q.finite, x, ~Q.finite(x)),
    (Q.complex, x, True),
    (Q.complex, 2*x + 1, True),
], ids=str)
def test_trig_at_imaginary_infinity(f, predicate, argument, assumptions):
    # sin(I*oo) = I*oo and cos(I*oo) = oo.
    assert _ask_recursive(predicate(f(argument)), assumptions) is not True


@pytest.mark.parametrize("predicate", [
    Q.zero, Q.real, Q.integer, Q.even, Q.nonnegative, Q.algebraic,
    Q.rational, Q.complex, Q.finite,
], ids=str)
@pytest.mark.parametrize("assumptions", [Q.infinite(x), Q.positive_infinite(x)], ids=str)
def test_reciprocal_of_infinity(predicate, assumptions):
    assert _ask_recursive(predicate(1/x), assumptions) is not False


@pytest.mark.parametrize("query, assumptions, expected", [
    (Q.infinite(1/x), Q.infinite(x), False),
    (Q.finite(x**y), Q.infinite(x) & Q.negative(y), True),
    (Q.finite(exp(x)), Q.negative_infinite(x), True),
    (Q.infinite(exp(x)), Q.negative_infinite(x), False),
    (Q.real(exp(x)), Q.negative_infinite(x), True),
    (Q.rational(exp(x)), Q.negative_infinite(x), True),
    (Q.zero(exp(x)), Q.negative_infinite(x), True),
    (Q.complex(exp(x)), Q.positive_infinite(x), False),
    (Q.positive(atan(x)), Q.positive_infinite(x), True),
    (Q.complex(log(x)), Q.zero(x), False),
    (Q.complex(log(x)), Q.infinite(x), False),
    (Q.real(1/sqrt(x)), Q.zero(x), False),
    (Q.extended_real(sqrt(x)), Q.negative(x), False),
    (Q.complex(x**y), Q.positive(x) & Q.negative_infinite(y), True),  # x = 2
    (Q.complex(x**y), Q.infinite(x) & Q.zero(y), True),
    (Q.positive(Abs(x)), Q.positive_infinite(x), False),
    (Q.nonzero(Abs(x)), Q.positive_infinite(x), False),
    (Q.nonzero(2**x), Q.real(2**x) & Q.negative_infinite(x), False),
    (Q.zero(2**x), Q.real(2**x) & Q.negative_infinite(x), True),
], ids=str)
def test_limits_and_special_values(query, assumptions, expected):
    assert _ask_recursive(query, assumptions) in (expected, None)


@pytest.mark.parametrize("predicate", [Q.complex, Q.algebraic, Q.real, Q.finite], ids=str)
def test_zero_to_negative_integer(predicate):
    assert _ask_recursive(predicate(x**y), Q.zero(x) & Q.negative(y) & Q.integer(y)) is not True


@pytest.mark.parametrize("query, assumptions", [
    (Q.extended_real(x+y), Q.extended_real(x) & Q.extended_real(y)),
    (Q.extended_real(x*y), Q.extended_real(x) & Q.extended_real(y)),
    (Q.extended_real(x**y), Q.real(x) & Q.real(y)),
    (Q.extended_real(x+y), Q.positive_infinite(x) & Q.negative_infinite(y)),
    (Q.extended_real(x*y), Q.positive_infinite(x) & Q.zero(y)),
    (Q.finite(x**y), Q.zero(x) & Q.imaginary(y)),
    (Q.complex(x**y), Q.zero(x) & Q.imaginary(y)),
    (Q.finite(x**y), Q.zero(x) & Q.finite(y) & ~Q.negative(y)),
], ids=str)
def test_missing_domain_conditions(query, assumptions):
    assert _ask_recursive(query, assumptions) is None


@pytest.mark.parametrize("predicate", [Q.zero, Q.finite, Q.real, Q.integer], ids=str)
@pytest.mark.parametrize("expr, assumptions", [
    (oo*y, Q.zero(y)),
    (x*y, Q.zero(x) & Q.infinite(y)),
], ids=str)
def test_zero_times_infinity(predicate, expr, assumptions):
    assert _ask_recursive(predicate(expr), assumptions) is None


@pytest.mark.parametrize("predicate", [
    Q.positive, Q.nonnegative, Q.nonzero, Q.real, Q.complex, Q.zero,
], ids=str)
def test_absolute_value_of_infinity(predicate):
    assert _ask_recursive(predicate(Abs(x)), Q.infinite(x)) is not True


@pytest.mark.parametrize("predicate", [Q.positive, Q.nonzero, Q.nonnegative], ids=str)
def test_absolute_value_of_imaginary_number(predicate):
    assert _ask_recursive(predicate(Abs(x)), Q.imaginary(x)) is not False


def test_absolute_value_of_imaginary_number_is_not_zero():
    assert _ask_recursive(Q.zero(Abs(x)), Q.imaginary(x)) is not True


def test_absolute_value_of_infinity_is_extended_positive():
    assert _ask_recursive(Q.extended_positive(Abs(x)), Q.infinite(x)) is not False


@pytest.mark.parametrize("query, assumptions", [
    (Q.hermitian(I*x), Q.hermitian(x)),
    (Q.hermitian(I*x), Q.real(x)),
    (Q.antihermitian(x), Q.real(x)),
    (Q.antihermitian(x+I), Q.real(x)),
    (Q.antihermitian(x+y), Q.antihermitian(x) & Q.real(y)),
    (Q.antihermitian(x+y), Q.imaginary(x) & Q.real(y)),
    (Q.antihermitian(I*x), Q.antihermitian(x)),
    (Q.antihermitian(x+y+z), Q.real(x) & Q.imaginary(y) & Q.imaginary(z)),
    (Q.antihermitian(x**2), Q.real(x)),
    (Q.antihermitian(x*y), Q.hermitian(x) & Q.hermitian(y)),
    (Q.imaginary(x+I), Q.real(x)),
    (Q.imaginary(x+y), Q.imaginary(x) & Q.real(y)),
    (Q.imaginary(x+y+z), Q.real(x) & Q.imaginary(y) & Q.imaginary(z)),
    (Q.integer(sqrt(2)*x), Q.integer(x)),
    (Q.even(sqrt(2)*x), Q.integer(x)),
    (Q.integer(x*y), Q.even(x) & Q.irrational(y)),
    (Q.even(x*y), Q.even(x) & Q.irrational(y)),
    (Q.nonzero(5**(2*I*n*pi)), Q.integer(n)),
], ids=str)
def test_possible_zero_argument(query, assumptions):
    assert _ask_recursive(query, assumptions) is None


@pytest.mark.parametrize("expr, assumptions", [
    (x+I, Q.imaginary(x)),
    (x+y, Q.imaginary(x) & Q.imaginary(y)),
    (I*x, Q.real(x)),
    (x*y, Q.imaginary(x) & Q.real(y)),
], ids=str)
def test_imaginary_excludes_zero(expr, assumptions):
    assert _ask_recursive(Q.imaginary(expr), assumptions) is None


@pytest.mark.parametrize("predicate", [Q.integer, Q.even], ids=str)
def test_zero_times_pi(predicate):
    assert _ask_recursive(predicate(pi*x), Q.zero(x)) is not False


def test_zero_times_i_is_real():
    assert _ask_recursive(Q.real(I*x), Q.zero(x)) is True


def test_zero_times_i_is_not_imaginary():
    assert _ask_recursive(Q.imaginary(I*x), Q.zero(x)) is not True


@pytest.mark.parametrize("query, assumptions", [
    (Q.positive(acos(x)), Q.nonnegative(x+1) & Q.nonpositive(x-1)),
    (Q.positive(acot(x)), Q.real(x)),
    (Q.imaginary(log(x)), ~Q.imaginary(x)),  # log(-1) = I*pi
    (Q.imaginary(x**y), Q.negative(x) & Q.integer(2*y)),
    (Q.imaginary(x**y), Q.negative(x) & Q.rational(y) & Q.integer(2*y)),
    (Q.real(2**x), Q.imaginary(x)),
    (Q.imaginary(2**x), Q.imaginary(x)),
    (Q.real(x**y), Q.positive(x) & Q.imaginary(y)),
    (Q.imaginary(x**y), Q.positive(x) & Q.imaginary(y)),
    # x = I*pi/(2*log(2)) makes the argument of the result pi/2.
    (Q.imaginary((2*I)**x), Q.imaginary(x)),
    (Q.even(x**2), Q.irrational(x)),
    (Q.even(x**2), Q.imaginary(x)),
    (Q.nonzero(I*y), True),
    (Q.rational(Pow(-1, x, evaluate=False)), Q.rational(x)),
    (Q.nonzero(x**y), Q.nonzero(x)),
    (Q.nonzero(5**(I*n)), Q.integer(n)),
], ids=str)
def test_insufficient_scalar_assumptions(query, assumptions):
    assert _ask_recursive(query, assumptions) is None


@pytest.mark.parametrize("query, assumptions, expected", [
    (Q.nonzero(x*y), Q.imaginary(x) & Q.imaginary(y), True),
    (Q.nonzero(x**2), Q.imaginary(x), True),
    (Q.zero(x**2), Q.imaginary(x), False),
    (Q.zero(x**2*y), Q.imaginary(x) & Q.positive(y), False),
    (Q.extended_nonnegative(x**2*y), Q.imaginary(x) & Q.positive(y), False),
    (Q.positive(acos(x)), Q.zero(x), True),
    (Q.positive(acot(x)), Q.negative(x), False),
    (Q.algebraic(x**y), Q.transcendental(x) & Q.integer(y) & Q.positive(y), False),
    (Q.prime(2**x), Q.integer(x) & Q.eq(x, Float(1)), True),
    (Q.prime(x**y), Q.prime(x) & Q.integer(y) & Q.eq(y, Float(1)), True),
    (Q.integer(x**y), Q.integer(x) & Q.eq(x, Float(1))
     & Q.integer(y) & Q.negative(y), True),
    (Q.integer(1/x), Q.integer(x) & Q.eq(x, Float(1)), True),
    (Q.composite(x), Q.integer(x) & Q.positive(x) & ~Q.prime(x) & Q.eq(x, Float(1)), False),
    (Q.algebraic(x**y), Q.algebraic(x) & ~Q.zero(x) & Q.eq(x, Float(1))
     & Q.algebraic(y) & ~Q.rational(y), True),
], ids=str)
def test_scalar_implications(query, assumptions, expected):
    assert _ask_recursive(query, assumptions) in (expected, None)


def test_transcendental_base_with_possible_zero_exponent():
    k = Symbol('k', integer=True, nonnegative=True)
    assert _ask_recursive(Q.algebraic(x**k), Q.transcendental(x)) is None


@pytest.mark.parametrize("predicate", [Q.even, Q.odd], ids=str)
def test_parity_independent_of_factor_order(predicate):
    assumptions = Q.integer(x) & Q.integer(y) & Q.odd(z)
    first = _ask_recursive(predicate(x*y*(y+z)), assumptions)
    second = _ask_recursive(predicate(x*y*(x+z)), assumptions)
    expected = predicate == Q.even
    assert first is second is expected


@pytest.mark.parametrize("query, assumptions, expected", [
    (Q.positive(log(2, S.Half, evaluate=False)), True, False),
    (Q.positive(log(x, S.Half, evaluate=False)), Q.positive(x-1), False),
    (Q.real(log(x, -2, evaluate=False)), Q.positive(x-1), False),
    (Q.rational(log(8, 2, evaluate=False)), True, True),
    (Q.algebraic(log(8, 2, evaluate=False)), True, True),
    (Q.rational(log(x, 2, evaluate=False)), Q.rational(x) & Q.nonzero(x-1), True),  # x = 8
], ids=str)
def test_logarithm_base(query, assumptions, expected):
    assert _ask_recursive(query, assumptions) in (expected, None)


@pytest.mark.parametrize("predicate", [Q.integer, Q.rational, Q.odd], ids=str)
def test_exact_one_with_vanishing_imaginary_part(predicate):
    value = 1 + I*(sqrt(2) + sqrt(3) - sqrt(5 + 2*sqrt(6)))
    assert _ask_recursive(predicate(value)) is not False


def test_rational_trig_identity():
    value = Add(1, I*(cos(1)**2 + sin(1)**2 - 1), evaluate=False)
    assert _ask_recursive(Q.rational(value)) is not False


@pytest.mark.parametrize("expr", [cos(1+I), factorial(2*I)], ids=str)
def test_nonreal_numeric_nonzero(expr):
    assert _ask_recursive(Q.nonzero(expr)) is not True


def test_nonzero_real_power_of_i():
    assert _ask_recursive(Q.nonzero(I**I)) is not False


@pytest.mark.parametrize("expr", [I*atanh(3), pi + (2*I)**(2*I)], ids=str)
def test_nonreal_numbers_are_not_prime(expr):
    assert _ask_recursive(Q.prime(expr)) is not True


@pytest.mark.parametrize("predicate", [Q.even, Q.prime], ids=str)
def test_parity_and_primality_of_complex_power(predicate):
    assert _ask_recursive(predicate((sqrt(2)/2)**(1+I))) is not True


@pytest.mark.parametrize("predicate", [Q.integer, Q.even, Q.prime, Q.imaginary], ids=str)
def test_infinite_imaginary_part(predicate):
    assert _ask_recursive(predicate(I*oo)) is not True


@pytest.mark.parametrize("predicate", [Q.integer, Q.even, Q.odd, Q.prime], ids=str)
def test_oscillating_power(predicate):
    assert _ask_recursive(predicate(2**(oo*I))) is not True


@pytest.mark.parametrize("query", [
    Q.positive((-sqrt(2))**(oo*I)),
    Q.negative((-sqrt(2))**(oo*I)),
    Q.nonnegative((-sqrt(2))**(oo*I)),
    Q.negative(2**atan(zoo)),
    Q.positive(Pow(I, zoo, evaluate=False)),
    Q.integer(Pow(I, zoo, evaluate=False)),
    Q.even(Pow(I, zoo, evaluate=False)),
    Q.real(Pow(I, zoo, evaluate=False)),
    Q.finite(Pow(S.NaN, Float(0), evaluate=False)),
    Q.integer(Pow(-1, oo, evaluate=False)),
    Q.even(Pow(-1, oo, evaluate=False)),
    Q.finite(Pow(-1, oo, evaluate=False)),
    Q.real(Pow(zoo, Float(0), evaluate=False)),
    Q.positive(Pow(zoo, Float(0), evaluate=False)),
], ids=str)
def test_indeterminate_numeric_expressions(query):
    assert _ask_recursive(query) is None


@pytest.mark.parametrize("expr", [
    Pow(oo, -1, evaluate=False),
    Pow(2, -oo, evaluate=False),
    Pow(-2, -oo, evaluate=False),
    exp(-oo, evaluate=False),
], ids=str)
@pytest.mark.parametrize("predicate", [Q.zero, Q.real, Q.integer, Q.complex, Q.finite], ids=str)
def test_unevaluated_zero(predicate, expr):
    answer = _ask_recursive(predicate(expr))
    if predicate == Q.zero:
        assert answer is True
    else:
        assert answer is not False


def test_reciprocal_of_positive_infinity_is_not_nonzero():
    assert _ask_recursive(Q.nonzero(Pow(oo, -1, evaluate=False))) is False


@pytest.mark.parametrize("base", [2, -2])
def test_power_vanishing_at_negative_infinity(base):
    assert _ask_recursive(Q.nonzero(Pow(base, -oo, evaluate=False))) is not True


X = MatrixSymbol('X', 2, 2)
Z = MatrixSymbol('Z', 2, 2)
Y = MatrixSymbol('Y', 2, 3)
W = MatrixSymbol('W', 3, 2)
T = MatrixSymbol('T', 3, 3)
U = MatrixSymbol('U', 2, n)
A = MatrixSymbol('A', 4, 4)


@pytest.mark.parametrize("predicate", [
    Q.square, Q.invertible, Q.symmetric, Q.orthogonal, Q.positive_definite,
], ids=str)
def test_dimensions_may_coincide(predicate):
    assert _ask_recursive(predicate(U)) is None


def test_equal_dimensions():
    assert _ask_recursive(Q.square(U), Q.eq(n, 2)) is not False


@pytest.mark.parametrize("query, assumptions", [
    (Q.symmetric(X*Z), Q.symmetric(X) & Q.symmetric(Z)),
    (Q.symmetric(X+Z), Q.symmetric(X)),
    (Q.positive_definite(X*Z), Q.positive_definite(X) & Q.positive_definite(Z)),
    # Z = I*eye(2) changes the sign of the quadratic form under transpose.
    (Q.positive_definite(Z.T*X*Z), Q.fullrank(Z) & Q.positive_definite(X)),
    (Q.invertible(x*X), Q.invertible(X)),
    (Q.invertible(Y*W), True),
    (Q.orthogonal(Y*W), True),
    (Q.unitary(Y*W), True),
    (Q.positive_definite(X), Q.orthogonal(X)),
    (Q.invertible(Matrix([[x]])), True),
], ids=str)
def test_insufficient_matrix_assumptions(query, assumptions):
    assert _ask_recursive(query, assumptions) is None


@pytest.mark.parametrize("query, assumptions", [
    (Q.commutative(X), True),
    (Q.fullrank(W*Y), Q.fullrank(W) & Q.fullrank(Y)),
    (Q.positive_definite(Y.T*X*Y), Q.positive_definite(X) & Q.fullrank(Y)),
    (Q.positive_definite(-Z.T*X*Z), Q.fullrank(Z) & Q.positive_definite(X)),
    (Q.invertible(x*X), Q.invertible(X) & Q.zero(x)),
    (Q.invertible(Matrix([[x]])), Q.zero(x)),
    (Q.invertible(Matrix([[x, 1], [1, x]])), Q.eq(x, 1)),
    (Q.real_elements(EigenValues(X)), Q.real_elements(X)),
    (Q.real_elements(EigenVectors(X)), Q.real_elements(X)),
    (Q.diagonal(ZeroMatrix(2, 3)), True),
], ids=str)
def test_invalid_matrix_implications(query, assumptions):
    assert _ask_recursive(query, assumptions) is not True


@pytest.mark.parametrize("query, assumptions", [
    (Q.symmetric(X + X.T), True),
    (Q.hermitian(X), Q.real_elements(X) & Q.symmetric(X)),
    (Q.positive_definite(x*X), Q.positive_definite(X) & Q.positive(x)),
    (Q.invertible(Y*Y.T), Q.fullrank(Y) & Q.real_elements(Y)),
    (Q.invertible(MatPow(X, 0)), ~Q.invertible(X)),
], ids=str)
def test_matrix_identities(query, assumptions):
    assert _ask_recursive(query, assumptions) is not False


def test_rank_bottleneck():
    # A 3 by 3 product through a 2-dimensional space has rank at most 2.
    assert _ask_recursive(Q.invertible(W*Y), Q.fullrank(W) & Q.fullrank(Y)) is False


def test_complex_gram_matrix_needs_adjoint():
    # A full rank matrix with rows (1, I, 0) and (0, 0, 1) has singular Y*Y.T.
    assert _ask_recursive(Q.invertible(Y*Y.T), Q.fullrank(Y)) is None


def test_real_gram_matrix():
    assert _ask_recursive(Q.positive_definite(X.T*X), Q.fullrank(X) & Q.real_elements(X)) is True


@pytest.mark.parametrize("left, right", [
    (Q.hermitian, Q.hermitian),
    (Q.antihermitian, Q.hermitian),
    (Q.hermitian, Q.antihermitian),
    (Q.antihermitian, Q.antihermitian),
], ids=str)
@pytest.mark.parametrize("predicate", [Q.hermitian, Q.antihermitian], ids=str)
def test_matrix_factors_need_not_commute(predicate, left, right):
    # diag(1, -1) and the swap matrix anticommute.
    assert _ask_recursive(predicate(X*Z), left(X) & right(Z)) is None


@pytest.mark.parametrize("predicate", [
    Q.symmetric, Q.diagonal, Q.upper_triangular, Q.lower_triangular,
    Q.orthogonal, Q.unitary, Q.real_elements, Q.integer_elements,
], ids=str)
def test_matrix_square_can_gain_property(predicate):
    assert _ask_recursive(predicate(X**2), ~predicate(X)) is None


def test_zeroth_power_can_restore_rank():
    assumptions = ~Q.fullrank(X) & Q.integer(n) & Q.nonnegative(n)
    assert _ask_recursive(Q.fullrank(X**n), assumptions) is None


@pytest.mark.parametrize("predicate", [Q.invertible, Q.orthogonal, Q.unitary], ids=str)
@pytest.mark.parametrize("matrix, block", [
    (A, A[1:3, 1:3]),
    (X, X[:1, :1]),
], ids=str)
def test_principal_block_can_be_zero(predicate, matrix, block):
    assert _ask_recursive(predicate(block), predicate(matrix)) is None


def test_block_of_orthogonal_matrix_can_lose_rank():
    assert _ask_recursive(Q.fullrank(X[:1, :1]), Q.orthogonal(X)) is None


def test_one_by_one_block_is_symmetric():
    assert _ask_recursive(Q.symmetric(X[:1, :1]), ~Q.symmetric(X)) is True


@pytest.mark.parametrize("predicate", [
    Q.symmetric, Q.positive_definite, Q.invertible, Q.orthogonal, Q.unitary,
    Q.diagonal, Q.upper_triangular, Q.lower_triangular,
    Q.integer_elements, Q.real_elements, Q.complex_elements,
], ids=str)
def test_principal_block_can_gain_property(predicate):
    assert _ask_recursive(predicate(T[:2, :2]), ~predicate(T)) is None


@pytest.mark.parametrize("query, assumptions", [
    (Q.integer_elements(2*X), ~Q.integer_elements(X)),
    (Q.integer_elements(x*X), ~Q.integer(x) & Q.integer_elements(X)),
    (Q.real_elements(I*X), ~Q.real_elements(X)),
], ids=str)
def test_scalar_can_change_matrix_elements(query, assumptions):
    assert _ask_recursive(query, assumptions) is None


@pytest.mark.parametrize("predicate", [Q.integer_elements, Q.real_elements], ids=str)
@pytest.mark.parametrize("product", [X*Z, HadamardProduct(X, Z)], ids=str)
def test_matrix_product_can_cancel_entries(predicate, product):
    assert _ask_recursive(predicate(product), predicate(X) & ~predicate(Z)) is None


@pytest.mark.parametrize("predicate", [
    Q.integer_elements, Q.real_elements, Q.complex_elements,
], ids=str)
def test_unknown_blocks(predicate):
    assert _ask_recursive(predicate(BlockMatrix([[X, Z]]))) is None


@pytest.mark.parametrize("predicate, elements", [
    (Q.integer, Q.integer_elements),
    (Q.real, Q.real_elements),
    (Q.complex, Q.complex_elements),
], ids=str)
@pytest.mark.parametrize("expr", [X[0, 0], Trace(X), Determinant(X)], ids=str)
def test_one_exceptional_entry_does_not_determine_scalar(predicate, elements, expr):
    # An exceptional upper off-diagonal entry need not affect any of these.
    assert _ask_recursive(predicate(expr), ~elements(X)) is not False


@pytest.mark.parametrize("matrix", [ZeroMatrix(0, 0), OneMatrix(0, 0)],
                         ids=["zero", "ones"])
@pytest.mark.parametrize("predicate", [
    Q.invertible, Q.fullrank, Q.orthogonal, Q.unitary, Q.positive_definite,
    Q.diagonal, Q.upper_triangular, Q.lower_triangular,
], ids=str)
def test_empty_matrix_is_empty_identity(predicate, matrix):
    assert _ask_recursive(predicate(matrix)) is not False


@pytest.mark.parametrize("matrix", [ZeroMatrix(0, 0), OneMatrix(0, 0)],
                         ids=["zero", "ones"])
def test_empty_matrix_has_determinant_one(matrix):
    assert _ask_recursive(Q.singular(matrix)) is not True


def test_empty_trace():
    assert _ask_recursive(Q.positive(Trace(Identity(0)))) is not True


@pytest.mark.parametrize("matrix", [OneMatrix(1, 2), OneMatrix(2, 1)],
                         ids=["row", "column"])
def test_vector_of_ones_has_rank_one(matrix):
    assert _ask_recursive(Q.fullrank(matrix)) is not False


@pytest.mark.parametrize("predicate", [Q.invertible, Q.fullrank, Q.diagonal], ids=str)
def test_ones_matrix_may_be_one_by_one(predicate):
    assert _ask_recursive(predicate(OneMatrix(n, n))) is None
