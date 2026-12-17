"""
This module contains query handlers responsible for Matrices queries:
Square, Symmetric, Invertible etc.

Most of what is known about these is in ``sympy.assumptions.matrix_rules``.
"""
from __future__ import annotations

from sympy.assumptions import Q
from sympy.assumptions.ask import _ask_recursive
from sympy.assumptions.handlers import test_closed_group
from sympy.matrices import MatrixBase
from sympy.matrices.expressions import (BlockMatrix, BlockDiagMatrix,
    MatMul, MatrixExpr, MatrixSlice, MatrixSymbol, OneMatrix)
from sympy.matrices.expressions.blockmatrix import reblock_2x2
from sympy.matrices.expressions.factorizations import Factorization
from sympy.matrices.expressions.fourier import DFT
from sympy.core.logic import fuzzy_and
from sympy.utilities.iterables import sift
from sympy.core import Basic

from ..predicates.matrices import (SquarePredicate, SymmetricPredicate,
    InvertiblePredicate, OrthogonalPredicate, UnitaryPredicate,
    FullRankPredicate, PositiveDefinitePredicate, UpperTriangularPredicate,
    LowerTriangularPredicate, DiagonalPredicate, IntegerElementsPredicate,
    RealElementsPredicate, ComplexElementsPredicate)

__all__ = [
    'SquarePredicate', 'SymmetricPredicate', 'InvertiblePredicate',
    'OrthogonalPredicate', 'UnitaryPredicate', 'FullRankPredicate',
    'PositiveDefinitePredicate', 'UpperTriangularPredicate',
    'LowerTriangularPredicate', 'DiagonalPredicate',
    'IntegerElementsPredicate', 'RealElementsPredicate',
    'ComplexElementsPredicate',
]


# Predicates which are handled in the same way

def _register_factorization(predicate, cls):
    @cls.register(Factorization)
    def _(expr, assumptions):
        if predicate in expr.predicates:
            return True

def _register_slice(predicate, cls):
    @cls.register(MatrixSlice)
    def _(expr, assumptions):
        if expr.on_diag:
            return _ask_recursive(predicate(expr.parent), assumptions)

def _register_ones(cls):
    @cls.register(OneMatrix)
    def _(expr, assumptions):
        return expr.shape[0] == 1 and expr.shape[1] == 1

for _predicate, _cls in (
        (Q.orthogonal, OrthogonalPredicate),
        (Q.unitary, UnitaryPredicate),
        (Q.upper_triangular, UpperTriangularPredicate),
        (Q.lower_triangular, LowerTriangularPredicate),
        (Q.diagonal, DiagonalPredicate)):
    _register_factorization(_predicate, _cls)

for _predicate, _cls in (
        (Q.symmetric, SymmetricPredicate),
        (Q.invertible, InvertiblePredicate),
        (Q.orthogonal, OrthogonalPredicate),
        (Q.unitary, UnitaryPredicate),
        (Q.positive_definite, PositiveDefinitePredicate),
        (Q.upper_triangular, UpperTriangularPredicate),
        (Q.lower_triangular, LowerTriangularPredicate)):
    _register_slice(_predicate, _cls)

for _cls in (InvertiblePredicate, FullRankPredicate, PositiveDefinitePredicate,
             UpperTriangularPredicate, LowerTriangularPredicate,
             DiagonalPredicate):
    _register_ones(_cls)


# SymmetricPredicate

@SymmetricPredicate.register(MatMul)
def _(expr, assumptions):
    factor, mmul = expr.as_coeff_mmul()
    if all(_ask_recursive(Q.symmetric(arg), assumptions) for arg in mmul.args):
        return True
    # TODO: implement sathandlers system for the matrices.
    # Now it duplicates the general fact: Implies(Q.diagonal, Q.symmetric).
    if _ask_recursive(Q.diagonal(expr), assumptions):
        return True
    if len(mmul.args) >= 2 and mmul.args[0] == mmul.args[-1].T:
        if len(mmul.args) == 2:
            return True
        return _ask_recursive(Q.symmetric(MatMul(*mmul.args[1:-1])), assumptions)


# InvertiblePredicate

@InvertiblePredicate.register(MatrixBase)
def _(expr, assumptions):
    if not expr.is_square:
        return False
    return expr.rank() == expr.rows

@InvertiblePredicate.register(BlockMatrix)
def _(expr, assumptions):
    if not expr.is_square:
        return False
    if expr.blockshape == (1, 1):
        return _ask_recursive(Q.invertible(expr.blocks[0, 0]), assumptions)
    expr = reblock_2x2(expr)
    if expr.blockshape == (2, 2):
        [[A, B], [C, D]] = expr.blocks.tolist()
        if _ask_recursive(Q.invertible(A), assumptions) == True:
            invertible = _ask_recursive(Q.invertible(D - C * A.I * B), assumptions)
            if invertible is not None:
                return invertible
        if _ask_recursive(Q.invertible(B), assumptions) == True:
            invertible = _ask_recursive(Q.invertible(C - D * B.I * A), assumptions)
            if invertible is not None:
                return invertible
        if _ask_recursive(Q.invertible(C), assumptions) == True:
            invertible = _ask_recursive(Q.invertible(B - A * C.I * D), assumptions)
            if invertible is not None:
                return invertible
        if _ask_recursive(Q.invertible(D), assumptions) == True:
            invertible = _ask_recursive(Q.invertible(A - B * D.I * C), assumptions)
            if invertible is not None:
                return invertible
    return None

@InvertiblePredicate.register(BlockDiagMatrix)
def _(expr, assumptions):
    if expr.rowblocksizes != expr.colblocksizes:
        return None
    return fuzzy_and([_ask_recursive(Q.invertible(a), assumptions) for a in expr.diag])


# OrthogonalPredicate

@OrthogonalPredicate.register(MatMul)
def _(expr, assumptions):
    factor, mmul = expr.as_coeff_mmul()
    if factor == 1 and all(_ask_recursive(Q.orthogonal(arg), assumptions)
                           for arg in mmul.args):
        return True


# UnitaryPredicate

@UnitaryPredicate.register(MatMul)
def _(expr, assumptions):
    factor, mmul = expr.as_coeff_mmul()
    if abs(factor) == 1 and all(_ask_recursive(Q.unitary(arg), assumptions)
                                for arg in mmul.args):
        return True

@UnitaryPredicate.register(DFT)
def _(expr, assumptions):
    return True


# FullRankPredicate

@FullRankPredicate.register(MatMul)
def _(expr, assumptions):
    if all(_ask_recursive(Q.fullrank(arg), assumptions) for arg in expr.args):
        return True

@FullRankPredicate.register(MatrixSlice)
def _(expr, assumptions):
    if _ask_recursive(Q.orthogonal(expr.parent), assumptions):
        return True


# PositiveDefinitePredicate

@PositiveDefinitePredicate.register(MatMul)
def _(expr, assumptions):
    factor, mmul = expr.as_coeff_mmul()
    if (all(_ask_recursive(Q.positive_definite(arg), assumptions)
            for arg in mmul.args) and factor > 0):
        return True
    if (len(mmul.args) >= 2
            and mmul.args[0] == mmul.args[-1].T
            and _ask_recursive(Q.fullrank(mmul.args[0]), assumptions)):
        return _ask_recursive(Q.positive_definite(
            MatMul(*mmul.args[1:-1])), assumptions)


# DiagonalPredicate

def _is_empty_or_1x1(expr):
    return expr.shape in ((0, 0), (1, 1))

@DiagonalPredicate.register_many(MatMul, MatrixSymbol)
def _(expr, assumptions):
    if _is_empty_or_1x1(expr):
        return True

@DiagonalPredicate.register(MatrixSlice)
def _(expr, assumptions):
    if _is_empty_or_1x1(expr):
        return True
    if expr.on_diag:
        return _ask_recursive(Q.diagonal(expr.parent), assumptions)


# Predicates of the elements

def BM_elements(predicate, expr, assumptions):
    """ Block Matrix elements. """
    return all(_ask_recursive(predicate(b), assumptions) for b in expr.blocks)

def MS_elements(predicate, expr, assumptions):
    """ Matrix Slice elements. """
    return _ask_recursive(predicate(expr.parent), assumptions)

def MatMul_elements(matrix_predicate, scalar_predicate, expr, assumptions):
    d = sift(expr.args, lambda x: isinstance(x, MatrixExpr))
    factors, matrices = d[False], d[True]
    return fuzzy_and([
        test_closed_group(Basic(*factors), assumptions, scalar_predicate),
        test_closed_group(Basic(*matrices), assumptions, matrix_predicate)])


# IntegerElementsPredicate

@IntegerElementsPredicate.register(MatMul)
def _(expr, assumptions):
    return MatMul_elements(Q.integer_elements, Q.integer, expr, assumptions)

@IntegerElementsPredicate.register(MatrixSlice)
def _(expr, assumptions):
    return MS_elements(Q.integer_elements, expr, assumptions)

@IntegerElementsPredicate.register(BlockMatrix)
def _(expr, assumptions):
    return BM_elements(Q.integer_elements, expr, assumptions)


# RealElementsPredicate

@RealElementsPredicate.register(Factorization)
def _(expr, assumptions):
    return test_closed_group(expr, assumptions, Q.real_elements)

@RealElementsPredicate.register(MatMul)
def _(expr, assumptions):
    return MatMul_elements(Q.real_elements, Q.real, expr, assumptions)

@RealElementsPredicate.register(MatrixSlice)
def _(expr, assumptions):
    return MS_elements(Q.real_elements, expr, assumptions)

@RealElementsPredicate.register(BlockMatrix)
def _(expr, assumptions):
    return BM_elements(Q.real_elements, expr, assumptions)


# ComplexElementsPredicate

@ComplexElementsPredicate.register(Factorization)
def _(expr, assumptions):
    return test_closed_group(expr, assumptions, Q.complex_elements)

@ComplexElementsPredicate.register(MatMul)
def _(expr, assumptions):
    return MatMul_elements(Q.complex_elements, Q.complex, expr, assumptions)

@ComplexElementsPredicate.register(MatrixSlice)
def _(expr, assumptions):
    return MS_elements(Q.complex_elements, expr, assumptions)

@ComplexElementsPredicate.register(BlockMatrix)
def _(expr, assumptions):
    return BM_elements(Q.complex_elements, expr, assumptions)

@ComplexElementsPredicate.register(DFT)
def _(expr, assumptions):
    return True
