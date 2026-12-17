"""
Rules from which ``ask`` proves a predicate of a matrix, such as
``Q.invertible``, and those for numbers which are computed from a matrix.

See ``sympy.assumptions.number_rules`` for how rules are written. These are
compiled into ``sympy.assumptions.matrix_rules_generated``.
"""
from __future__ import annotations

from sympy.assumptions.ask import Q
from sympy.assumptions.rule_compiler import (All, Iff, One, Rule, Some,
    WildMatrix, WildSeq)
from sympy.core import Wild
from sympy.matrices import Determinant, Trace
from sympy.matrices.expressions import (Adjoint, Conjugate, DiagMatrix,
    DiagonalMatrix, HadamardProduct, Identity, Inverse, MatAdd, MatMul,
    OneMatrix, Transpose, ZeroMatrix)

y = Wild('y')
X = WildMatrix('X')
Xs = WildSeq('Xs', WildMatrix)

rules = []

rules += [
    Rule(~Q.invertible(X), ~Q.square(X)),
    Rule(Q.invertible(X), Q.fullrank(X), Q.square(X)),
    Rule(~Q.symmetric(X), ~Q.square(X)),
    Rule(Q.symmetric(X), Q.diagonal(X)),
    Rule(~Q.diagonal(X), ~Q.square(X)),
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

### Numbers computed from a matrix

scalar_rules = []
for f in (Determinant, Trace):
    scalar_rules += [
        Rule(Q.positive(f(X)), Q.positive_definite(X)),
        Rule(Q.integer(f(X)), Q.integer_elements(X)),
        Rule(Q.real(f(X)), Q.real_elements(X)),
        Rule(Q.complex(f(X)), Q.complex_elements(X)),
    ]
