"""
This module contains query handlers responsible for Matrices queries:
Square, Symmetric, Invertible etc.

Most of what is known about these is in ``sympy.assumptions.rules.matrices``.
"""
from __future__ import annotations

from sympy.assumptions import Q
from sympy.assumptions.ask import _ask_recursive
from sympy.matrices import MatrixBase
from sympy.matrices.expressions import (BlockMatrix, BlockDiagMatrix,
    MatMul, MatPow, MatrixSlice, MatrixSymbol, OneMatrix, Trace, ZeroMatrix)
from sympy.matrices.expressions.blockmatrix import reblock_2x2
from sympy.matrices.expressions.factorizations import (Factorization, LofLU,
    QofQR, RofQR, SofSVD, UofLU, UofSVD, VofSVD)
from sympy.matrices.expressions.fourier import DFT
from sympy.matrices.expressions.matexpr import MatrixElement, MatrixExpr
from sympy.matrices.expressions.special import (GenericIdentity,
    GenericZeroMatrix)
from sympy.core.logic import fuzzy_and, fuzzy_not, fuzzy_or
from sympy.core.singleton import S

from ..predicates.matrices import (SquarePredicate, SymmetricPredicate,
    InvertiblePredicate, OrthogonalPredicate, UnitaryPredicate,
    FullRankPredicate, PositiveDefinitePredicate, UpperTriangularPredicate,
    LowerTriangularPredicate, DiagonalPredicate, IntegerElementsPredicate,
    RealElementsPredicate, ComplexElementsPredicate)
from ..predicates.order import PositivePredicate
from ..predicates.sets import RealPredicate

__all__ = [
    'SquarePredicate', 'SymmetricPredicate', 'InvertiblePredicate',
    'OrthogonalPredicate', 'UnitaryPredicate', 'FullRankPredicate',
    'PositiveDefinitePredicate', 'UpperTriangularPredicate',
    'LowerTriangularPredicate', 'DiagonalPredicate',
    'IntegerElementsPredicate', 'RealElementsPredicate',
    'ComplexElementsPredicate',
]


# SquarePredicate

@SquarePredicate.register(MatrixExpr)
def _(expr, assumptions):
    if isinstance(expr, (GenericIdentity, GenericZeroMatrix)):
        # These have no shape.
        return None
    rows, cols = expr.shape
    return rows == cols or S(rows - cols).expand().is_zero is True


def _holds(proposition, assumptions):
    return _ask_recursive(proposition, assumptions) is True


def _at_most_one(n):
    return fuzzy_not((n - 1).is_positive)


def _matrices(expr):
    """The matrices of a product, if the numbers in it multiply to 1."""
    coeff, matrices = expr.as_coeff_matrices()
    if coeff is S.One:
        return matrices
    return None


def _product(matrices):
    return matrices[0] if len(matrices) == 1 else MatMul(*matrices)


def _outer_pairs(matrices, pair):
    """
    The number of factors at each end of a product which are matched by the
    factors at the other end.
    """
    i = 0
    while i < len(matrices) - 1 - i and pair(matrices[i], matrices[-1 - i]):
        i += 1
    return i


def _base(matrix):
    return matrix.args[0] if isinstance(matrix, MatPow) else matrix


def _rank_is_reduced(matrices):
    """
    Whether the product of the matrices passes through fewer dimensions than
    both of its own, so that it cannot have full rank.
    """
    rows, cols = matrices[0].rows, matrices[-1].cols
    return any((rows - m.cols).is_positive and (cols - m.cols).is_positive
               for m in matrices[:-1])


# Predicates which are handled in the same way

def _register_factorization(predicate, cls):
    @cls.register(Factorization)
    def _(expr, assumptions):
        if predicate in expr.predicates:
            return True

for _predicate, _cls in (
        (Q.orthogonal, OrthogonalPredicate),
        (Q.unitary, UnitaryPredicate),
        (Q.upper_triangular, UpperTriangularPredicate),
        (Q.lower_triangular, LowerTriangularPredicate),
        (Q.diagonal, DiagonalPredicate)):
    _register_factorization(_predicate, _cls)


# A slice with the same rows and columns of a matrix, such as A[1:3, 1:3],
# is symmetric, positive definite or diagonal if the matrix is. It is upper
# or lower triangular if the rows and columns are also in order. Only the
# whole matrix is certain to be invertible. A slice of all rows and columns
# has every property that the matrix has, and no other.

def _is_full(expr):
    return all(start == 0 and step == 1 and (stop - n).is_nonnegative is True
               for (start, stop, step), n in (
                   (expr.rowslice, expr.parent.rows),
                   (expr.colslice, expr.parent.cols)))

def _is_whole(expr):
    start, stop, step = expr.rowslice
    return (expr.on_diag and start == 0 and step == 1
            and (stop - expr.parent.rows).is_nonnegative is True)

def _in_order(expr):
    start, _, step = expr.rowslice
    return expr.on_diag and step.is_positive and start.is_nonnegative

def _register_slice(predicate, cls, selected):
    @cls.register(MatrixSlice)
    def _(expr, assumptions):
        if _is_full(expr):
            return _ask_recursive(predicate(expr.parent), assumptions)
        if selected(expr) and _holds(predicate(expr.parent), assumptions):
            return True

for _predicate, _cls, _selected in (
        (Q.symmetric, SymmetricPredicate, lambda e: e.on_diag),
        (Q.positive_definite, PositiveDefinitePredicate, lambda e: e.on_diag),
        (Q.upper_triangular, UpperTriangularPredicate, _in_order),
        (Q.lower_triangular, LowerTriangularPredicate, _in_order),
        (Q.invertible, InvertiblePredicate, _is_whole),
        (Q.orthogonal, OrthogonalPredicate, _is_whole),
        (Q.unitary, UnitaryPredicate, _is_whole)):
    _register_slice(_predicate, _cls, _selected)


# A matrix of ones is invertible, positive definite or diagonal only if it is
# 0 by 0 or 1 by 1.

def _ones_at_most_one_by_one(expr, assumptions):
    rows, cols = expr.shape
    if rows == cols:
        return _at_most_one(rows)

for _cls in (InvertiblePredicate, PositiveDefinitePredicate, DiagonalPredicate):
    _cls.register(OneMatrix)(_ones_at_most_one_by_one)

@FullRankPredicate.register(OneMatrix)
def _(expr, assumptions):
    rows, cols = expr.shape
    return fuzzy_or([_at_most_one(rows), _at_most_one(cols)])

@UpperTriangularPredicate.register(OneMatrix)
def _(expr, assumptions):
    rows, cols = expr.shape
    return fuzzy_or([_at_most_one(rows), cols.is_zero])

@LowerTriangularPredicate.register(OneMatrix)
def _(expr, assumptions):
    rows, cols = expr.shape
    return fuzzy_or([_at_most_one(cols), rows.is_zero])


# SymmetricPredicate

@SymmetricPredicate.register(MatMul)
def _(expr, assumptions):
    """
    The product is symmetric if it reads the same backwards and transposed,
    as ``A.T*B*A`` with symmetric ``B``, or if its factors are symmetric
    powers of one matrix.
    """
    matrices = _matrices(expr)
    if matrices is None:
        return None
    i = _outer_pairs(matrices, lambda a, b: a == b.T
                     or a == b and _holds(Q.symmetric(a), assumptions))
    middle = matrices[i:len(matrices) - i]
    if not middle:
        return True
    if i or len(middle) == 1:
        if _holds(Q.symmetric(_product(middle)), assumptions):
            return True
    elif (len({_base(m) for m in middle}) == 1
            and all(_holds(Q.symmetric(m), assumptions) for m in middle)):
        return True


# InvertiblePredicate

@InvertiblePredicate.register(MatrixBase)
def _(expr, assumptions):
    """
    The rank of a matrix with symbols takes them to be nonzero where that
    matters, so the determinant is used instead.
    """
    if not expr.is_square:
        return False
    if all(e.is_number for e in expr):
        return expr.rank() == expr.rows
    det = expr.det()
    if _holds(Q.zero(det), assumptions):
        return False
    if _holds(Q.complex(det) & ~Q.zero(det), assumptions):
        return True

@InvertiblePredicate.register(ZeroMatrix)
def _(expr, assumptions):
    # TODO: False is wrong if the matrix may be empty, as a 0 by 0 matrix is
    # invertible: Q.invertible(ZeroMatrix(n, n)) is False for an integer n.
    if isinstance(expr, GenericZeroMatrix):
        # This has no shape.
        return None
    if expr.rows.is_zero is not True:
        return False

def _is_zero_times_nonempty(expr, assumptions):
    coeff, matrices = expr.as_coeff_matrices()
    return (coeff is not S.One and expr.rows.is_positive
            and expr.cols.is_positive and _holds(Q.zero(coeff), assumptions))

@InvertiblePredicate.register(MatMul)
def _(expr, assumptions):
    if (_rank_is_reduced([a for a in expr.args if a.is_Matrix])
            or _is_zero_times_nonempty(expr, assumptions)):
        return False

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


# OrthogonalPredicate and UnitaryPredicate

@OrthogonalPredicate.register(MatMul)
def _(expr, assumptions):
    coeff, matrices = expr.as_coeff_matrices()
    if coeff == -1 and _holds(Q.orthogonal(_product(matrices)), assumptions):
        return True

@UnitaryPredicate.register(MatMul)
def _(expr, assumptions):
    coeff, matrices = expr.as_coeff_matrices()
    if (coeff is not S.One and abs(coeff) == 1
            and _holds(Q.unitary(_product(matrices)), assumptions)):
        return True

@UnitaryPredicate.register(DFT)
def _(expr, assumptions):
    return True


# FullRankPredicate

@FullRankPredicate.register(MatMul)
def _(expr, assumptions):
    """
    A product of matrices of full rank has full rank if none of them has more
    rows than columns, or none has more columns than rows. Otherwise it can
    be positive definite, as ``A*A.adjoint()``, and so invertible.
    """
    matrices = [a for a in expr.args if a.is_Matrix]
    if (_rank_is_reduced(matrices)
            or _is_zero_times_nonempty(expr, assumptions)):
        return False
    if len(matrices) < len(expr.args):
        return None
    differences = [m.rows - m.cols for m in matrices]
    if (all(d.is_nonnegative for d in differences)
            or all(d.is_nonpositive for d in differences)):
        if all(_holds(Q.fullrank(m), assumptions) for m in matrices):
            return True
    elif _holds(Q.positive_definite(expr), assumptions):
        return True

@FullRankPredicate.register(MatrixSlice)
def _(expr, assumptions):
    """Rows, or columns, of an invertible matrix are linearly independent."""
    if _is_full(expr):
        return _ask_recursive(Q.fullrank(expr.parent), assumptions)
    rows, cols = expr.parent.shape
    for (start, stop, step), n in ((expr.rowslice, rows), (expr.colslice, cols)):
        if (start == 0 and step == 1 and (stop - n).is_nonnegative
                and _holds(Q.invertible(expr.parent), assumptions)):
            return True


# PositiveDefinitePredicate

def _is_injective(matrix, assumptions):
    return ((matrix.rows - matrix.cols).is_nonnegative
            and _holds(Q.fullrank(matrix), assumptions))

def _congruent(a, b, assumptions):
    """Whether ``a*M*b`` is positive definite if ``M`` is."""
    if a == b.T:
        return (_holds(Q.real_elements(b), assumptions)
                and _is_injective(b, assumptions))
    if a == b.adjoint():
        return _is_injective(b, assumptions)
    if a == b:
        return _holds(Q.invertible(b), assumptions) and (
            _holds(Q.positive_definite(b), assumptions)
            or _holds(Q.symmetric(b) & Q.real_elements(b), assumptions))
    return False

@PositiveDefinitePredicate.register(MatMul)
def _(expr, assumptions):
    """
    The product is positive definite if it is congruent to a positive
    definite matrix, as ``A.T*B*A`` with real ``A`` of full column rank, or
    if its factors are positive definite and commute, being powers of one
    matrix or diagonal. It is the identity if it is ``A.T*A`` or ``A*A.T``
    with orthogonal ``A``, or nested products of such.
    """
    matrices = _matrices(expr)
    if matrices is None:
        return None
    if 2*_outer_pairs(matrices, lambda a, b: a == b.T and _holds(
            Q.orthogonal(b), assumptions)) == len(matrices):
        return True
    i = _outer_pairs(matrices, lambda a, b: _congruent(a, b, assumptions))
    middle = matrices[i:len(matrices) - i]
    if not middle:
        return True
    if i or len(middle) == 1:
        if _holds(Q.positive_definite(_product(middle)), assumptions):
            return True
    elif ((len({_base(m) for m in middle}) == 1
            or all(_holds(Q.diagonal(m), assumptions) for m in middle))
            and all(_holds(Q.positive_definite(m), assumptions) for m in middle)):
        return True


# DiagonalPredicate

def _is_empty_or_1x1(expr):
    return expr.shape in ((0, 0), (1, 1))

@DiagonalPredicate.register_many(MatMul, MatrixSymbol)
def _(expr, assumptions):
    if _is_empty_or_1x1(expr):
        return True

@DiagonalPredicate.register(MatrixSlice)
def _(expr, assumptions):
    if _is_full(expr):
        return _ask_recursive(Q.diagonal(expr.parent), assumptions)
    if _is_empty_or_1x1(expr):
        return True
    if expr.on_diag and _holds(Q.diagonal(expr.parent), assumptions):
        return True


# Predicates of the elements

def _register_elements(predicate, cls):
    @cls.register(MatrixSlice)
    def _(expr, assumptions):
        if _is_full(expr):
            return _ask_recursive(predicate(expr.parent), assumptions)
        if _holds(predicate(expr.parent), assumptions):
            return True

    @cls.register(BlockMatrix)
    def _(expr, assumptions):
        return fuzzy_and([_ask_recursive(predicate(b), assumptions)
                          for b in expr.blocks])

def _register_factorization_elements(predicate, cls):
    @cls.register(Factorization)
    def _(expr, assumptions):
        if _holds(predicate(expr.arg), assumptions):
            return True

for _predicate, _cls in (
        (Q.integer_elements, IntegerElementsPredicate),
        (Q.real_elements, RealElementsPredicate),
        (Q.complex_elements, ComplexElementsPredicate)):
    _register_elements(_predicate, _cls)

_register_factorization_elements(Q.complex_elements, ComplexElementsPredicate)

@IntegerElementsPredicate.register(MatMul)
def _(expr, assumptions):
    """The negative of a matrix has integer elements if it has."""
    coeff, matrices = expr.as_coeff_matrices()
    if coeff is S.NegativeOne:
        return _ask_recursive(Q.integer_elements(_product(matrices)),
                              assumptions)

# The eigenvalues and eigenvectors of a real matrix, and the Cholesky factors
# of one which is not positive definite, need not be real.
_REAL_FACTORS = (LofLU, UofLU, QofQR, RofQR, UofSVD, SofSVD, VofSVD)

@RealElementsPredicate.register(Factorization)
def _(expr, assumptions):
    if (type(expr) in _REAL_FACTORS
            and _holds(Q.real_elements(expr.arg), assumptions)):
        return True

@ComplexElementsPredicate.register(DFT)
def _(expr, assumptions):
    return True


# Numbers computed from a matrix

@PositivePredicate.register(Trace)
def _(expr, assumptions):
    if (expr.arg.rows.is_positive
            and _holds(Q.positive_definite(expr.arg), assumptions)):
        return True

@PositivePredicate.register(MatrixElement)
@RealPredicate.register(MatrixElement)
def _(expr, assumptions):
    if (expr.i == expr.j
            and _holds(Q.positive_definite(expr.parent), assumptions)):
        return True
