"""
Rules from which ``ask`` proves a predicate of an expression from predicates of
its arguments.

They are written in the language of ``sympy.assumptions.rule_compiler`` and are
only data. After a change, run ``bin/ask_update.py``, which compiles them into
``sympy.assumptions.rules_generated``. ``sympy.assumptions.rule_engine``
answers queries from the compiled rules.

Each rule must hold for all finite complex arguments for which the expression
is defined, which a test checks by putting in values. What does not fit in a
rule is a handler in ``sympy.assumptions.handlers``. The facts between
predicates of the same object belong in ``sympy.assumptions.facts`` and need no
rule, except for the few at the end.
"""
from __future__ import annotations

from sympy.assumptions.ask import Q
from sympy.assumptions.rule_compiler import (All, Even, Iff, Odd, One, Rule,
    Some, WildMatrix, WildSeq)
from sympy.core import Add, I, Mul, Pow, Wild, pi
from sympy.functions import (Abs, acos, acot, asin, atan, cos, cot, exp,
    factorial, im, log, re, sign, sin, tan)
from sympy.matrices import Determinant, Trace
from sympy.matrices.expressions import (Adjoint, Conjugate, DiagMatrix,
    DiagonalMatrix, HadamardProduct, Identity, Inverse, MatAdd, MatMul, OneMatrix, Transpose, ZeroMatrix)

x, y = Wild('x'), Wild('y')
xs = WildSeq('xs')
X, Y = WildMatrix('X'), WildMatrix('Y')
Xs = WildSeq('Xs', WildMatrix)

Sum = Add(*xs)
Product = Mul(*xs)
Power = Pow(x, y)

rules = []

### Sums

rules += [
    Rule(Q.positive(Sum), Some(Q.positive, xs, others=Q.nonnegative)),
    Rule(Q.negative(Sum), Some(Q.negative, xs, others=Q.nonpositive)),
    Rule(Q.nonnegative(Sum), All(Q.nonnegative, xs)),
    Rule(Q.nonpositive(Sum), All(Q.nonpositive, xs)),
    Rule(Q.zero(Sum), All(Q.zero, xs)),
    Rule(~Q.positive(Sum), ~Q.real(Sum)),
    Rule(~Q.negative(Sum), ~Q.real(Sum)),
    Rule(~Q.nonzero(Sum), ~Q.real(Sum)),

    Rule(Q.even(Sum), Even(Q.odd, xs, others=Q.even)),
    Rule(Q.odd(Sum), Odd(Q.odd, xs, others=Q.even)),

    Rule(~Q.imaginary(Sum), One((Q.real, ~Q.zero), xs, others=Q.imaginary)),
    Rule(~Q.imaginary(Sum), Q.real(Sum)),

    Rule(Q.finite(Sum), All(Q.finite, xs)),
    Rule(~Q.finite(Sum), One(~Q.finite, xs, others=Q.finite)),
]
for p in (Q.integer, Q.rational, Q.algebraic, Q.real, Q.complex, Q.hermitian,
          Q.antihermitian, Q.extended_real):
    rules += [
        Rule(p(Sum), All(p, xs)),
        Rule(~p(Sum), One(~p, xs, others=p)),
    ]

### Products

rules += [
    Rule(Q.positive(Product), Even(Q.negative, xs, others=Q.positive)),
    Rule(Q.negative(Product), Odd(Q.negative, xs, others=Q.positive)),
    Rule(Q.zero(Product), Some(Q.zero, xs)),
    Rule(~Q.zero(Product), All(~Q.zero, xs)),
    Rule(Q.nonzero(Product), All(Q.nonzero, xs)),
    Rule(~Q.nonzero(Product), One(~Q.nonzero, xs, others=Q.nonzero)),
    Rule(Q.real(Product), Even(Q.imaginary, xs, others=Q.real)),
    Rule(Q.imaginary(Product), Odd(Q.imaginary, xs, others=(Q.real, ~Q.zero))),
    Rule(~Q.real(Product), Odd(Q.imaginary, xs, others=(Q.real, ~Q.zero))),

    Rule(Q.integer(Product), All(Q.integer, xs)),
    Rule(Q.even(Product), Some(Q.even, xs, others=Q.integer)),
    Rule(Q.odd(Product), All(Q.odd, xs)),
    Rule(~Q.prime(Product), Some(Q.composite, xs, others=Q.integer)),

    Rule(Q.finite(Product), All(Q.finite, xs)),
    Rule(~Q.finite(Product), Some(~Q.finite, xs, others=~Q.zero)),
    Rule(Q.extended_real(Product), All(Q.extended_real, xs)),
]
for p in (Q.rational, Q.algebraic, Q.complex):
    rules += [
        Rule(p(Product), All(p, xs)),
        Rule(~p(Product), One(~p, xs, others=(p, ~Q.zero))),
    ]

### Powers

rules += [
    Rule(Q.positive(Power), Q.positive(x), Q.real(y)),
    Rule(Q.positive(Power), Q.real(x), ~Q.zero(x), Q.even(y)),
    Rule(~Q.negative(Power), Q.real(x), Q.even(y)),
    Rule(Q.negative(Power), Q.negative(x), Q.odd(y)),
    Rule(~Q.negative(Power), Q.nonnegative(x), Q.odd(y)),
    Rule(Q.zero(Power), Q.zero(x), Q.positive(y)),
    Rule(Q.nonzero(Power), Q.nonzero(x), Q.real(Power)),
    Rule(~Q.nonzero(Power), ~Q.real(Power)),
    Rule(Q.positive(Power), Q.zero(y), Q.finite(x)),

    Rule(Q.real(Power), Q.real(x), ~Q.zero(x), Q.integer(y)),
    Rule(Q.real(Power), Q.real(x), Q.integer(y), ~Q.negative(y)),
    Rule(Q.real(Power), Q.nonnegative(x), Q.positive(y)),
    Rule(~Q.real(Power), Q.zero(x), Q.negative(y)),
    Rule(Q.real(Power), Q.imaginary(x), Q.even(y)),
    Rule(Q.imaginary(Power), Q.imaginary(x), Q.odd(y)),
    Rule(~Q.imaginary(Power), Q.real(x), Q.real(y), ~Q.rational(y)),
    Rule(~Q.imaginary(Power), Q.real(x), Q.integer(y)),
    Rule(~Q.imaginary(Power), Q.real(x), Q.rational(y), ~Q.integer(2*y)),
    Rule(Q.imaginary(Power), Q.negative(x), ~Q.integer(y), Q.integer(2*y)),

    Rule(Q.integer(Power), ~Q.zero(x), Q.finite(x), Q.zero(y)),
    Rule(Q.integer(Power), Q.integer(x), Q.integer(y), ~Q.negative(y)),
    Rule(Q.integer(Power), Q.eq(x, 1), Q.integer(y)),
    Rule(Q.integer(Power), Q.eq(x, -1), Q.integer(y)),
    Rule(~Q.integer(Power), Q.integer(x), Q.integer(y), Q.negative(y),
         Q.ne(x, 1), Q.ne(x, -1)),
    Rule(Q.even(Power), Q.even(x), Q.integer(y), Q.positive(y)),
    Rule(~Q.even(Power), Q.odd(x), Q.integer(y)),
    Rule(Q.odd(Power), Q.odd(x), Q.integer(y), ~Q.negative(y)),
    Rule(Q.prime(Power), Q.prime(x), Q.eq(y, 1)),
    Rule(~Q.prime(Power), Q.integer(x), ~Q.prime(x), Q.integer(y)),
    Rule(~Q.prime(Power), Q.integer(x), Q.integer(y), Q.ne(y, 1)),

    Rule(Q.rational(Power), Q.rational(x), ~Q.zero(x), Q.integer(y)),
    Rule(Q.rational(Power), Q.rational(x), Q.integer(y), ~Q.negative(y)),
    Rule(Q.rational(Power), Q.eq(x, 1), Q.rational(y)),
    Rule(Q.rational(Power), Q.zero(x), Q.positive(y)),
    Rule(Q.rational(Power), Q.zero(y), Q.finite(x)),
    Rule(~Q.rational(Power), Q.irrational(x), Q.eq(y, -1)),
    Rule(~Q.rational(Power), Q.prime(x), Q.rational(y), ~Q.integer(y)),
    Rule(Q.algebraic(Power), Q.algebraic(x), Q.rational(y)),
    Rule(~Q.algebraic(Power), Q.complex(x), ~Q.algebraic(x), Q.integer(y),
         ~Q.zero(y)),
    # The Gelfond-Schneider theorem
    Rule(~Q.algebraic(Power), Q.algebraic(x), ~Q.zero(x), Q.algebraic(y),
         ~Q.rational(y), Q.ne(x, 1)),

    Rule(Q.complex(Power), Q.complex(x), Q.complex(y)),
    Rule(Q.finite(Power), Q.finite(x), ~Q.zero(x), Q.finite(y)),
    Rule(Q.finite(Power), Q.finite(x), Q.finite(y), ~Q.negative(y)),
    Rule(~Q.finite(Power), Q.zero(x), Q.negative(y)),
    Rule(~Q.finite(Power), ~Q.finite(x), Q.extended_nonzero(y)),
]

### The exponential function and logarithm

rules += [
    Rule(Q.positive(exp(x)), Q.real(x)),
    Rule(Q.positive(exp(x)), Q.imaginary(x), Q.even(x/(I*pi))),
    Rule(~Q.positive(exp(x)), Q.imaginary(x), ~Q.even(x/(I*pi))),
    Rule(~Q.negative(exp(x)), Q.real(x)),
    Rule(~Q.zero(exp(x)), Q.finite(x)),
    Rule(Q.real(exp(x)), Q.integer(x/(I*pi))),
    Rule(~Q.real(exp(x)), Q.imaginary(x), ~Q.integer(x/(I*pi))),
    Rule(Q.imaginary(exp(x)), Q.integer(2*x/(I*pi)), ~Q.integer(x/(I*pi))),
    Rule(~Q.imaginary(exp(x)), Q.real(x)),
    Rule(~Q.imaginary(exp(x)), Q.integer(x/(I*pi))),
    Rule(~Q.imaginary(exp(x)), Q.imaginary(x), ~Q.integer(2*x/(I*pi))),
    Rule(Q.hermitian(exp(x)), Q.hermitian(x)),
    Rule(Q.complex(exp(x))),
    Rule(Q.rational(exp(x)), Q.zero(x)),
    Rule(~Q.rational(exp(x)), Q.rational(x), ~Q.zero(x)),
    Rule(Q.algebraic(exp(x)), Q.zero(x)),
    Rule(~Q.algebraic(exp(x)), Q.algebraic(x), ~Q.zero(x)),

    Rule(Q.real(log(x)), Q.positive(x)),
    Rule(~Q.real(log(x)), ~Q.positive(x)),
    Rule(Q.positive(log(x)), Q.positive(x - 1)),
    Rule(~Q.positive(log(x)), Q.negative(x - 1)),
    Rule(~Q.positive(log(x)), ~Q.real(x)),
    Rule(~Q.imaginary(log(x)), Q.positive(x)),
    Rule(Q.complex(log(x))),
    Rule(~Q.finite(log(x)), Q.infinite(x)),
    Rule(Q.finite(log(x)), ~Q.zero(x)),
    Rule(~Q.finite(log(x)), Q.zero(x)),
]
rules += Iff(Q.finite(exp(x)), Q.finite(x))

### Trigonometric functions

for f in (sin, cos):
    rules += [
        Rule(Q.real(f(x)), Q.real(x)),
        Rule(Q.hermitian(f(x)), Q.hermitian(x)),
        Rule(Q.complex(f(x))),
        Rule(Q.finite(f(x))),
    ]
for p in (Q.rational, Q.algebraic):
    for f in (sin, cos, tan, asin, atan):
        rules += [
            Rule(p(f(x)), Q.zero(x)),
            Rule(~p(f(x)), p(x), ~Q.zero(x)),
        ]
    for f in (cot, acot):
        rules += [Rule(~p(f(x)), p(x))]
    for f in (acos, log):
        rules += [
            Rule(p(f(x)), Q.zero(x - 1)),
            Rule(~p(f(x)), p(x), ~Q.zero(x - 1)),
        ]
rules += Iff(Q.positive(atan(x)), Q.positive(x))
rules += [
    Rule(Q.positive(asin(x)), Q.positive(x), Q.nonpositive(x - 1)),
    Rule(~Q.positive(asin(x)), Q.negative(x), Q.nonnegative(x + 1)),
]

### Other functions

rules += [
    Rule(Q.nonnegative(Abs(x))),
    Rule(~Q.negative(Abs(x))),
    Rule(Q.real(Abs(x))),
    Rule(Q.complex(Abs(x))),
    Rule(Q.integer(Abs(x)), Q.integer(x)),
    Rule(Q.even(Abs(x)), Q.even(x)),
    Rule(~Q.even(Abs(x)), Q.real(x), ~Q.even(x)),
    Rule(Q.even(re(x)), Q.even(x)),
    Rule(~Q.even(re(x)), Q.real(x), ~Q.even(x)),
    Rule(Q.even(im(x)), Q.real(x)),
    Rule(Q.finite(sign(x))),
    Rule(Q.positive(factorial(x)), Q.integer(x), Q.positive(x)),
]
rules += Iff(Q.zero(Abs(x)), Q.zero(x))
rules += [
    Rule(Q.positive(Abs(x)), ~Q.zero(x)),
    Rule(~Q.positive(Abs(x)), Q.zero(x)),
    Rule(Q.nonzero(Abs(x)), ~Q.zero(x)),
    Rule(~Q.nonzero(Abs(x)), Q.zero(x)),
]
for f in (re, im):
    rules += [
        Rule(Q.real(f(x))),
        Rule(Q.complex(f(x))),
    ]

### Matrices

for f in (Determinant, Trace):
    rules += [
        Rule(Q.positive(f(X)), Q.positive_definite(X)),
        Rule(Q.integer(f(X)), Q.integer_elements(X)),
        Rule(Q.real(f(X)), Q.real_elements(X)),
        Rule(Q.complex(f(X)), Q.complex_elements(X)),
    ]

rules += [
    Rule(~Q.invertible(X), ~Q.square(X)),
    Rule(~Q.symmetric(X), ~Q.square(X)),
    Rule(Q.symmetric(X), Q.diagonal(X)),
    Rule(~Q.orthogonal(X), ~Q.invertible(X)),
    Rule(~Q.unitary(X), ~Q.invertible(X)),
    Rule(~Q.positive_definite(X), ~Q.square(X)),
    Rule(Q.singular(X), ~Q.invertible(X)),
    Rule(~Q.singular(X), Q.invertible(X)),

    Rule(Q.invertible(MatMul(*Xs)), All(Q.invertible, Xs)),
    Rule(~Q.invertible(MatMul(*Xs)), Some((~Q.invertible, Q.square), Xs,
                                          others=Q.square)),
    Rule(Q.positive_definite(MatAdd(*Xs)), All(Q.positive_definite, Xs)),
    Rule(Q.real_elements(HadamardProduct(*Xs)), All(Q.real_elements, Xs)),
    Rule(Q.symmetric(MatAdd(*Xs)), All(Q.symmetric, Xs)),
]
for p in (Q.upper_triangular, Q.lower_triangular, Q.diagonal):
    rules += [
        Rule(p(MatMul(*Xs)), All(p, Xs)),
        Rule(p(MatAdd(*Xs)), All(p, Xs)),
        Rule(p(Inverse(X)), p(X)),
    ]
for p in (Q.integer_elements, Q.real_elements, Q.complex_elements):
    rules += [
        Rule(p(MatAdd(*Xs)), All(p, Xs)),
        Rule(~p(MatAdd(*Xs)), One(~p, Xs, others=p)),
        Rule(p(HadamardProduct(*Xs)), All(p, Xs)),
        Rule(p(Determinant(X)), p(X)),
        Rule(p(Trace(X)), p(X)),
        Rule(p(DiagonalMatrix(X)), p(X)),
        Rule(p(DiagMatrix(X)), p(X)),
    ]
    rules += Iff(p(Transpose(X)), p(X))
rules += [Rule(Q.complex_elements(Inverse(X)), Q.complex_elements(X))]

for p in (Q.symmetric, Q.upper_triangular, Q.lower_triangular, Q.diagonal,
          Q.real_elements, Q.complex_elements):
    rules += [
        Rule(p(X**y), p(X), Q.integer(y), ~Q.negative(y)),
        Rule(p(X**y), p(X), Q.integer(y), Q.invertible(X)),
    ]
for p in (Q.fullrank, Q.integer_elements):
    rules += [Rule(p(X**y), p(X), Q.integer(y), ~Q.negative(y))]
for p in (Q.invertible, Q.orthogonal, Q.unitary):
    rules += [Rule(p(X**y), p(X), Q.integer(y))]
rules += [
    Rule(~Q.invertible(X**y), ~Q.invertible(X), Q.integer(y), Q.positive(y)),
    Rule(Q.positive_definite(X**y), Q.positive_definite(X), Q.real(y)),
]

rules += Iff(Q.upper_triangular(Transpose(X)), Q.lower_triangular(X))
rules += Iff(Q.lower_triangular(Transpose(X)), Q.upper_triangular(X))
rules += Iff(Q.symmetric(Inverse(X)), Q.symmetric(X))
for p in (Q.orthogonal, Q.symmetric, Q.positive_definite):
    rules += Iff(p(Transpose(X)), p(X))
for p in (Q.orthogonal, Q.unitary, Q.positive_definite):
    rules += [Rule(p(Inverse(X)), p(X))]
for f in (Transpose, Adjoint, Conjugate):
    for p in (Q.invertible, Q.unitary, Q.fullrank, Q.diagonal):
        rules += Iff(p(f(X)), p(X))

ONE = Identity(y)
ZERO = ZeroMatrix(y, y)
rules += [
    Rule(Q.invertible(Inverse(X))),
    Rule(Q.fullrank(Inverse(X))),
    Rule(Q.positive_definite(ONE)),
    Rule(Q.orthogonal(ONE)),
    Rule(Q.diagonal(ONE)),
    Rule(Q.symmetric(ONE)),
    Rule(~Q.fullrank(ZERO)),
    Rule(~Q.invertible(ZERO)),
    Rule(~Q.positive_definite(ZERO)),
    Rule(Q.symmetric(OneMatrix(y, y)), Q.square(OneMatrix(y, y))),
]
for f in (ONE, ZERO, OneMatrix(y, y)):
    rules += [Rule(Q.integer_elements(f))]
for f in (ZERO, DiagMatrix(X), DiagonalMatrix(X)):
    for p in (Q.diagonal, Q.upper_triangular, Q.lower_triangular, Q.symmetric):
        rules += [Rule(p(f), Q.square(f))]

### Predicates of the same object

# These say which predicates are worth asking about to decide another one.
rules += [
    Rule(Q.nonnegative(x), ~Q.negative(x), Q.real(x)),
    Rule(Q.nonpositive(x), ~Q.positive(x), Q.real(x)),
    Rule(~Q.nonzero(x), ~Q.real(x)),
    Rule(Q.nonzero(x), Q.real(x), ~Q.zero(x)),
    Rule(Q.zero(x), ~Q.nonzero(x), Q.real(x)),
    Rule(~Q.irrational(x), ~Q.real(x)),
    Rule(Q.irrational(x), Q.real(x), ~Q.rational(x)),
    Rule(~Q.irrational(x), Q.rational(x)),
    Rule(~Q.odd(x), ~Q.integer(x)),
    Rule(Q.odd(x), Q.integer(x), ~Q.even(x)),
    Rule(~Q.odd(x), Q.even(x)),
    Rule(~Q.composite(x), ~Q.positive(x)),
    Rule(~Q.composite(x), ~Q.integer(x)),
    Rule(~Q.composite(x), Q.prime(x)),
    Rule(Q.composite(x), Q.positive(x), Q.integer(x), ~Q.prime(x), Q.ne(x, 1)),
    Rule(~Q.transcendental(x), ~Q.complex(x)),
    Rule(Q.transcendental(x), Q.complex(x), ~Q.algebraic(x)),
    Rule(~Q.transcendental(x), Q.algebraic(x)),
    Rule(Q.hermitian(x), Q.real(x)),
    Rule(~Q.hermitian(x), ~Q.real(x), Q.commutative(x)),
    Rule(Q.antihermitian(x), Q.zero(x)),
    Rule(Q.antihermitian(x), Q.imaginary(x)),
    Rule(~Q.antihermitian(x), ~Q.zero(x), ~Q.imaginary(x), Q.commutative(x)),
    Rule(~Q.infinite(x), Q.finite(x)),
    Rule(Q.infinite(x), Q.commutative(x), ~Q.finite(x)),
    Rule(~Q.positive_infinite(x), Q.finite(x)),
    Rule(~Q.negative_infinite(x), Q.finite(x)),
]
for p, finite, infinite in (
        (Q.extended_positive, (Q.positive,), (Q.positive_infinite,)),
        (Q.extended_negative, (Q.negative,), (Q.negative_infinite,)),
        (Q.extended_nonzero, (Q.positive, Q.negative),
            (Q.positive_infinite, Q.negative_infinite)),
        (Q.extended_nonnegative, (Q.positive, Q.zero), (Q.positive_infinite,)),
        (Q.extended_nonpositive, (Q.negative, Q.zero), (Q.negative_infinite,)),
        (Q.extended_real, (Q.real,),
            (Q.positive_infinite, Q.negative_infinite))):
    rules += [Rule(p(x), q(x)) for q in finite + infinite]
    rules += [Rule(~p(x), *[~q(x) for q in finite + infinite])]
