"""
Rules from which ``ask`` proves a predicate of a matrix, such as
``Q.invertible``, and those for numbers which are computed from a matrix.

See ``sympy.assumptions.rules.numbers`` for how rules are written. These are
compiled into ``sympy.assumptions.rules.matrices_generated``.

A matrix can have any shape, including 0 by 0. ``Q.diagonal`` and
``Q.symmetric`` imply that it is square; ``Q.upper_triangular`` and
``Q.lower_triangular`` only say which elements are zero.

The product of a number and matrices, such as ``2*A*B``, is written
``Scaled``, which stands for the number and the product of the matrices.
"""
from __future__ import annotations

from sympy.assumptions.ask import Q
from sympy.assumptions.rules.compiler import (All, Iff, One, Rule, Some,
    WildMatrix, WildSeq)
from sympy.core import Mul, Wild
from sympy.matrices import Determinant, Trace
from sympy.matrices.expressions import (Adjoint, Conjugate, DiagMatrix,
    DiagonalMatrix, HadamardProduct, Identity, Inverse, MatAdd, MatMul,
    OneMatrix, Transpose, ZeroMatrix)
from sympy.matrices.expressions.matexpr import MatrixElement

y, z = Wild('y'), Wild('z')
X = WildMatrix('X')
Xs = WildSeq('Xs', WildMatrix)

Scaled = Mul._from_args((y, X), False)

rules = []

rules += [
    Rule(~Q.invertible(X), ~Q.square(X)),
    Rule(Q.invertible(X), Q.fullrank(X), Q.square(X)),
    Rule(~Q.symmetric(X), ~Q.square(X)),
    Rule(Q.symmetric(X), Q.diagonal(X)),
    Rule(~Q.diagonal(X), ~Q.square(X)),
    Rule(Q.diagonal(X), Q.upper_triangular(X), Q.lower_triangular(X),
         Q.square(X)),
    Rule(~Q.orthogonal(X), ~Q.invertible(X)),
    Rule(~Q.unitary(X), ~Q.invertible(X)),
    Rule(~Q.positive_definite(X), ~Q.square(X)),
    Rule(~Q.positive_definite(X), ~Q.invertible(X)),
    Rule(Q.singular(X), ~Q.invertible(X)),
    Rule(~Q.singular(X), Q.invertible(X)),
]

### Products, sums and powers

rules += [
    Rule(Q.invertible(MatMul(*Xs)), All(Q.invertible, Xs)),
    Rule(~Q.invertible(MatMul(*Xs)), Some((~Q.invertible, Q.square), Xs,
                                          others=Q.square)),
    Rule(Q.orthogonal(MatMul(*Xs)), All(Q.orthogonal, Xs)),
    Rule(Q.unitary(MatMul(*Xs)), All(Q.unitary, Xs)),
    Rule(Q.positive_definite(MatAdd(*Xs)), All(Q.positive_definite, Xs)),
    Rule(Q.symmetric(MatAdd(*Xs)), All(Q.symmetric, Xs)),
]
for p in (Q.upper_triangular, Q.lower_triangular, Q.diagonal):
    rules += [
        Rule(p(MatMul(*Xs)), All(p, Xs)),
        Rule(p(MatAdd(*Xs)), All(p, Xs)),
    ]
    rules += Iff(p(Inverse(X)), p(X))
for p in (Q.symmetric, Q.upper_triangular, Q.lower_triangular, Q.diagonal):
    rules += [Rule(p(Scaled), p(X))]
for p in (Q.invertible, Q.fullrank):
    rules += [
        Rule(p(Scaled), p(X), Q.complex(y), ~Q.zero(y)),
        Rule(~p(Scaled), ~p(X)),
    ]
rules += [
    Rule(Q.positive_definite(Scaled), Q.positive_definite(X), Q.positive(y)),
    Rule(~Q.positive_definite(Scaled), ~Q.positive_definite(X), Q.positive(y)),
]

for p, q in ((Q.integer_elements, Q.integer), (Q.real_elements, Q.real),
             (Q.complex_elements, Q.complex)):
    rules += [
        Rule(p(MatMul(*Xs)), All(p, Xs)),
        Rule(p(Scaled), p(X), q(y)),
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
for p, q in ((Q.real_elements, Q.real), (Q.complex_elements, Q.complex)):
    rules += [Rule(~p(Scaled), ~p(X), q(y), ~Q.zero(y))]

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

### Transposes and inverses

rules += Iff(Q.upper_triangular(Transpose(X)), Q.lower_triangular(X))
rules += Iff(Q.lower_triangular(Transpose(X)), Q.upper_triangular(X))
rules += Iff(Q.symmetric(Inverse(X)), Q.symmetric(X))
for p in (Q.orthogonal, Q.symmetric, Q.positive_definite):
    rules += Iff(p(Transpose(X)), p(X))
for p in (Q.orthogonal, Q.unitary, Q.positive_definite):
    rules += Iff(p(Inverse(X)), p(X))
for f in (Transpose, Adjoint, Conjugate):
    for p in (Q.invertible, Q.unitary, Q.fullrank, Q.diagonal):
        rules += Iff(p(f(X)), p(X))

### Special matrices

ONE = Identity(y)
ZERO = ZeroMatrix(y, z)
rules += [
    Rule(Q.invertible(Inverse(X))),
    Rule(Q.fullrank(Inverse(X))),
    Rule(Q.positive_definite(ONE)),
    Rule(Q.orthogonal(ONE)),
    Rule(Q.diagonal(ONE)),
    Rule(Q.symmetric(ONE)),
    Rule(~Q.fullrank(ZERO), Q.positive(y), Q.positive(z)),
    Rule(~Q.invertible(ZERO), Q.positive(y)),
    Rule(~Q.positive_definite(ZERO), Q.positive(y)),
    Rule(Q.fullrank(ZERO), Q.zero(y)),
    Rule(Q.fullrank(ZERO), Q.zero(z)),
    Rule(Q.invertible(ZERO), Q.zero(y), Q.zero(z)),
    Rule(Q.positive_definite(ZERO), Q.zero(y), Q.zero(z)),
    Rule(Q.symmetric(OneMatrix(y, z)), Q.square(OneMatrix(y, z))),
]
for f in (ONE, ZERO, OneMatrix(y, z)):
    rules += [Rule(Q.integer_elements(f))]
for f in (ZERO, DiagMatrix(X), DiagonalMatrix(X)):
    rules += [
        Rule(Q.upper_triangular(f)),
        Rule(Q.lower_triangular(f)),
        Rule(Q.diagonal(f), Q.square(f)),
        Rule(Q.symmetric(f), Q.square(f)),
    ]

### Numbers computed from a matrix

# A positive definite matrix can be 0 by 0, with the trace 0.
POSITIVE = (Q.zero, Q.nonzero, Q.negative, Q.nonnegative, Q.nonpositive,
            Q.real, Q.complex)
NONNEGATIVE = (Q.negative, Q.real, Q.complex)

scalar_rules = [
    Rule(Q.positive(Determinant(X)), Q.positive_definite(X), also=POSITIVE),
    Rule(Q.nonnegative(Trace(X)), Q.positive_definite(X), also=NONNEGATIVE),
]
for f in (Determinant, Trace, lambda X: MatrixElement(X, y, z)):
    scalar_rules += [
        Rule(Q.integer(f(X)), Q.integer_elements(X)),
        Rule(Q.real(f(X)), Q.real_elements(X)),
        Rule(Q.complex(f(X)), Q.complex_elements(X)),
        Rule(Q.finite(f(X)), Q.complex_elements(X)),
    ]
