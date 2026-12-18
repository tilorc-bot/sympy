from __future__ import annotations
from sympy.assumptions.ask import (Q, ask, _ask_recursive)
from sympy.core.numbers import I
from sympy.core.symbol import Symbol
from sympy.matrices.expressions.diagonal import (DiagMatrix, DiagonalMatrix)
from sympy.matrices.dense import Matrix
from sympy.matrices.expressions import (MatrixSymbol, Identity, ZeroMatrix,
        OneMatrix, Trace, MatrixSlice, Determinant, BlockMatrix, BlockDiagMatrix,
        MatAdd, MatMul)
from sympy.matrices.expressions.factorizations import (LofCholesky, LofLU,
    QofQR, SofSVD, UofCholesky, eig)
from sympy.matrices.expressions.matexpr import MatrixElement
from sympy.testing.pytest import XFAIL

X = MatrixSymbol('X', 2, 2)
Y = MatrixSymbol('Y', 2, 3)
Z = MatrixSymbol('Z', 2, 2)
A1x1 = MatrixSymbol('A1x1', 1, 1)
B1x1 = MatrixSymbol('B1x1', 1, 1)
C0x0 = MatrixSymbol('C0x0', 0, 0)
V1 = MatrixSymbol('V1', 2, 1)
V2 = MatrixSymbol('V2', 2, 1)

def test_square():
    assert _ask_recursive(Q.square(X)) is True
    assert _ask_recursive(Q.square(Y)) is False
    assert _ask_recursive(Q.square(Y*Y.T)) is True

def test_invertible():
    assert _ask_recursive(Q.invertible(X), Q.invertible(X)) is True
    assert _ask_recursive(Q.invertible(Y)) is False
    assert _ask_recursive(Q.invertible(X*Y), Q.invertible(X)) is False
    assert _ask_recursive(Q.invertible(X*Z), Q.invertible(X)) is None
    assert _ask_recursive(Q.invertible(X*Z), Q.invertible(X) & Q.invertible(Z)) is True
    assert _ask_recursive(Q.invertible(X.T)) is None
    assert _ask_recursive(Q.invertible(X.T), Q.invertible(X)) is True
    assert _ask_recursive(Q.invertible(X.adjoint()), Q.invertible(X)) is True
    assert _ask_recursive(Q.invertible(X.conjugate()), Q.invertible(X)) is True
    assert _ask_recursive(Q.invertible(X.I)) is True
    assert _ask_recursive(Q.invertible(Identity(3))) is True
    assert _ask_recursive(Q.invertible(ZeroMatrix(3, 3))) is False
    assert _ask_recursive(Q.invertible(OneMatrix(1, 1))) is True
    assert _ask_recursive(Q.invertible(OneMatrix(3, 3))) is False
    assert ask(Q.invertible(X), Q.fullrank(X) & Q.square(X)) is True

def test_singular():
    assert _ask_recursive(Q.singular(X)) is None
    assert _ask_recursive(Q.singular(X), Q.invertible(X)) is False
    assert ask(Q.singular(X), ~Q.invertible(X)) is True

def test_invertible_fullrank():
    assert _ask_recursive(Q.invertible(X), Q.fullrank(X)) is True


def test_invertible_BlockMatrix():
    assert _ask_recursive(Q.invertible(BlockMatrix([Identity(3)]))) == True
    assert _ask_recursive(Q.invertible(BlockMatrix([ZeroMatrix(3, 3)]))) == False

    X = Matrix([[1, 2, 3], [3, 5, 4]])
    Y = Matrix([[4, 2, 7], [2, 3, 5]])
    # non-invertible A block
    assert _ask_recursive(Q.invertible(BlockMatrix([
        [Matrix.ones(3, 3), Y.T],
        [X, Matrix.eye(2)],
    ]))) == True
    # non-invertible B block
    assert _ask_recursive(Q.invertible(BlockMatrix([
        [Y.T, Matrix.ones(3, 3)],
        [Matrix.eye(2), X],
    ]))) == True
    # non-invertible C block
    assert _ask_recursive(Q.invertible(BlockMatrix([
        [X, Matrix.eye(2)],
        [Matrix.ones(3, 3), Y.T],
    ]))) == True
    # non-invertible D block
    assert _ask_recursive(Q.invertible(BlockMatrix([
        [Matrix.eye(2), X],
        [Y.T, Matrix.ones(3, 3)],
    ]))) == True


def test_invertible_BlockDiagMatrix():
    assert _ask_recursive(Q.invertible(BlockDiagMatrix(Identity(3), Identity(5)))) == True
    assert _ask_recursive(Q.invertible(BlockDiagMatrix(ZeroMatrix(3, 3), Identity(5)))) == False
    assert _ask_recursive(Q.invertible(BlockDiagMatrix(Identity(3), OneMatrix(5, 5)))) == False


def test_symmetric():
    assert _ask_recursive(Q.symmetric(X), Q.symmetric(X)) is True
    assert _ask_recursive(Q.symmetric(X*Z), Q.symmetric(X)) is None
    assert _ask_recursive(Q.symmetric(X*Z), Q.symmetric(X) & Q.symmetric(Z)) is None
    assert _ask_recursive(Q.symmetric(X + Z), Q.symmetric(X) & Q.symmetric(Z)) is True
    assert _ask_recursive(Q.symmetric(Y)) is False
    assert _ask_recursive(Q.symmetric(Y*Y.T)) is True
    assert _ask_recursive(Q.symmetric(Y.T*X*Y)) is None
    assert _ask_recursive(Q.symmetric(Y.T*X*Y), Q.symmetric(X)) is True
    assert _ask_recursive(Q.symmetric(X**10), Q.symmetric(X)) is True
    assert _ask_recursive(Q.symmetric(A1x1)) is True
    assert _ask_recursive(Q.symmetric(A1x1 + B1x1)) is True
    assert _ask_recursive(Q.symmetric(A1x1 * B1x1)) is True
    assert _ask_recursive(Q.symmetric(V1.T*V1)) is True
    assert _ask_recursive(Q.symmetric(V1.T*(V1 + V2))) is True
    assert _ask_recursive(Q.symmetric(V1.T*(V1 + V2) + A1x1)) is True
    assert _ask_recursive(Q.symmetric(MatrixSlice(Y, (0, 1), (1, 2)))) is True
    assert _ask_recursive(Q.symmetric(Identity(3))) is True
    assert _ask_recursive(Q.symmetric(ZeroMatrix(3, 3))) is True
    assert _ask_recursive(Q.symmetric(OneMatrix(3, 3))) is True

def _test_orthogonal_unitary(predicate):
    assert _ask_recursive(predicate(X), predicate(X)) is True
    assert _ask_recursive(predicate(X.T), predicate(X)) is True
    assert _ask_recursive(predicate(X.I), predicate(X)) is True
    assert _ask_recursive(predicate(X**2), predicate(X)) is True
    assert _ask_recursive(predicate(Y)) is False
    assert _ask_recursive(predicate(X)) is None
    assert _ask_recursive(predicate(X), ~Q.invertible(X)) is False
    assert _ask_recursive(predicate(X*Z*X), predicate(X) & predicate(Z)) is True
    assert _ask_recursive(predicate(Identity(3))) is True
    assert _ask_recursive(predicate(ZeroMatrix(3, 3))) is False
    assert _ask_recursive(Q.invertible(X), predicate(X)) is True
    assert _ask_recursive(predicate(X + Z), predicate(X) & predicate(Z)) is None

def test_orthogonal():
    _test_orthogonal_unitary(Q.orthogonal)

def test_unitary():
    _test_orthogonal_unitary(Q.unitary)
    assert _ask_recursive(Q.unitary(X), Q.orthogonal(X)) is True
    assert _ask_recursive(Q.unitary(X.adjoint()), Q.unitary(X)) is True
    assert _ask_recursive(Q.unitary(X.conjugate()), Q.unitary(X)) is True

def test_fullrank():
    assert _ask_recursive(Q.fullrank(X), Q.fullrank(X)) is True
    assert _ask_recursive(Q.fullrank(X**2), Q.fullrank(X)) is True
    assert _ask_recursive(Q.fullrank(X.T), Q.fullrank(X)) is True
    assert _ask_recursive(Q.fullrank(X.adjoint()), Q.fullrank(X)) is True
    assert _ask_recursive(Q.fullrank(X.conjugate()), Q.fullrank(X)) is True
    assert _ask_recursive(Q.fullrank(X)) is None
    assert _ask_recursive(Q.fullrank(Y)) is None
    assert _ask_recursive(Q.fullrank(X*Z), Q.fullrank(X) & Q.fullrank(Z)) is True
    assert _ask_recursive(Q.fullrank(Identity(3))) is True
    assert _ask_recursive(Q.fullrank(ZeroMatrix(3, 3))) is False
    assert _ask_recursive(Q.fullrank(OneMatrix(1, 1))) is True
    assert _ask_recursive(Q.fullrank(OneMatrix(3, 3))) is False
    assert _ask_recursive(Q.invertible(X), ~Q.fullrank(X)) == False


def test_positive_definite():
    assert _ask_recursive(Q.positive_definite(X), Q.positive_definite(X)) is True
    assert _ask_recursive(Q.positive_definite(X.T), Q.positive_definite(X)) is True
    assert _ask_recursive(Q.positive_definite(X.I), Q.positive_definite(X)) is True
    assert _ask_recursive(Q.positive_definite(Y)) is False
    assert _ask_recursive(Q.positive_definite(X)) is None
    assert _ask_recursive(Q.positive_definite(X**3), Q.positive_definite(X)) is True
    assert _ask_recursive(Q.positive_definite(X*Z*X),
            Q.positive_definite(X) & Q.positive_definite(Z)) is True
    assert _ask_recursive(Q.positive_definite(X), Q.orthogonal(X)) is None
    assert _ask_recursive(Q.positive_definite(Y.T*X*Y),
            Q.positive_definite(X) & Q.fullrank(Y)) is False
    assert _ask_recursive(Q.positive_definite(Y.T*X*Y), Q.positive_definite(X)) is False
    assert _ask_recursive(Q.positive_definite(Identity(3))) is True
    assert _ask_recursive(Q.positive_definite(ZeroMatrix(3, 3))) is False
    assert _ask_recursive(Q.positive_definite(OneMatrix(1, 1))) is True
    assert _ask_recursive(Q.positive_definite(OneMatrix(3, 3))) is False
    assert _ask_recursive(Q.positive_definite(X + Z), Q.positive_definite(X) &
            Q.positive_definite(Z)) is True
    assert _ask_recursive(Q.positive_definite(-X), Q.positive_definite(X)) is None
    assert _ask_recursive(Q.positive(X[1, 1]), Q.positive_definite(X)) is True

def test_triangular():
    assert _ask_recursive(Q.upper_triangular(X + Z.T + Identity(2)), Q.upper_triangular(X) &
            Q.lower_triangular(Z)) is True
    assert _ask_recursive(Q.upper_triangular(X*Z.T), Q.upper_triangular(X) &
            Q.lower_triangular(Z)) is True
    assert _ask_recursive(Q.lower_triangular(Identity(3))) is True
    assert _ask_recursive(Q.lower_triangular(ZeroMatrix(3, 3))) is True
    assert _ask_recursive(Q.upper_triangular(ZeroMatrix(3, 3))) is True
    assert _ask_recursive(Q.lower_triangular(OneMatrix(1, 1))) is True
    assert _ask_recursive(Q.upper_triangular(OneMatrix(1, 1))) is True
    assert _ask_recursive(Q.lower_triangular(OneMatrix(3, 3))) is False
    assert _ask_recursive(Q.upper_triangular(OneMatrix(3, 3))) is False
    assert _ask_recursive(Q.triangular(X), Q.unit_triangular(X)) is True
    assert _ask_recursive(Q.upper_triangular(X**3), Q.upper_triangular(X)) is True
    assert _ask_recursive(Q.lower_triangular(X**3), Q.lower_triangular(X)) is True


def test_diagonal():
    assert _ask_recursive(Q.diagonal(X + Z.T + Identity(2)), Q.diagonal(X) &
               Q.diagonal(Z)) is True
    assert _ask_recursive(Q.diagonal(ZeroMatrix(3, 3))) is True
    assert _ask_recursive(Q.diagonal(OneMatrix(1, 1))) is True
    assert _ask_recursive(Q.diagonal(OneMatrix(3, 3))) is False
    assert _ask_recursive(Q.lower_triangular(X) & Q.upper_triangular(X), Q.diagonal(X)) is True
    assert ask(Q.diagonal(X), Q.lower_triangular(X) & Q.upper_triangular(X)) is True
    assert _ask_recursive(Q.symmetric(X), Q.diagonal(X)) is True
    assert _ask_recursive(Q.triangular(X), Q.diagonal(X)) is True
    assert _ask_recursive(Q.diagonal(C0x0)) is True
    assert _ask_recursive(Q.diagonal(A1x1)) is True
    assert _ask_recursive(Q.diagonal(A1x1 + B1x1)) is True
    assert _ask_recursive(Q.diagonal(A1x1*B1x1)) is True
    assert _ask_recursive(Q.diagonal(V1.T*V2)) is True
    assert _ask_recursive(Q.diagonal(V1.T*(X + Z)*V1)) is True
    assert _ask_recursive(Q.diagonal(MatrixSlice(Y, (0, 1), (1, 2)))) is True
    assert _ask_recursive(Q.diagonal(V1.T*(V1 + V2))) is True
    assert _ask_recursive(Q.diagonal(X**3), Q.diagonal(X)) is True
    assert _ask_recursive(Q.diagonal(Identity(3))) is True
    assert _ask_recursive(Q.diagonal(DiagMatrix(V1))) is True
    assert _ask_recursive(Q.diagonal(DiagonalMatrix(X))) is True


def test_non_atoms():
    assert _ask_recursive(Q.real(Trace(X)), Q.positive(Trace(X))) is True

@XFAIL
def test_non_trivial_implies():
    X = MatrixSymbol('X', 3, 3)
    Y = MatrixSymbol('Y', 3, 3)
    assert _ask_recursive(Q.lower_triangular(X+Y), Q.lower_triangular(X) &
               Q.lower_triangular(Y)) is True
    assert _ask_recursive(Q.triangular(X), Q.lower_triangular(X)) is True
    assert _ask_recursive(Q.triangular(X+Y), Q.lower_triangular(X) &
               Q.lower_triangular(Y)) is True

def test_MatrixSlice():
    X = MatrixSymbol('X', 4, 4)
    B = MatrixSlice(X, (1, 3), (1, 3))
    C = MatrixSlice(X, (0, 3), (1, 3))
    assert _ask_recursive(Q.symmetric(B), Q.symmetric(X)) is True
    assert _ask_recursive(Q.invertible(B), Q.invertible(X)) is None
    assert _ask_recursive(Q.diagonal(B), Q.diagonal(X)) is True
    assert _ask_recursive(Q.orthogonal(B), Q.orthogonal(X)) is None
    assert _ask_recursive(Q.upper_triangular(B), Q.upper_triangular(X)) is True

    assert _ask_recursive(Q.symmetric(C), Q.symmetric(X)) is False
    assert _ask_recursive(Q.invertible(C), Q.invertible(X)) is False
    assert _ask_recursive(Q.diagonal(C), Q.diagonal(X)) is False
    assert _ask_recursive(Q.orthogonal(C), Q.orthogonal(X)) is False
    assert _ask_recursive(Q.upper_triangular(C), Q.upper_triangular(X)) is None

def test_det_trace_positive():
    X = MatrixSymbol('X', 4, 4)
    assert _ask_recursive(Q.positive(Trace(X)), Q.positive_definite(X)) is True
    assert _ask_recursive(Q.positive(Determinant(X)), Q.positive_definite(X)) is True

def test_field_assumptions():
    X = MatrixSymbol('X', 4, 4)
    Y = MatrixSymbol('Y', 4, 4)
    assert _ask_recursive(Q.real_elements(X), Q.real_elements(X)) is True
    assert _ask_recursive(Q.integer_elements(X), Q.real_elements(X)) is None
    assert _ask_recursive(Q.complex_elements(X), Q.real_elements(X)) is True
    assert _ask_recursive(Q.complex_elements(X**2), Q.real_elements(X)) is True
    assert _ask_recursive(Q.real_elements(X**2), Q.integer_elements(X)) is True
    assert _ask_recursive(Q.real_elements(X+Y), Q.real_elements(X)) is None
    assert _ask_recursive(Q.real_elements(X+Y), Q.real_elements(X) & Q.real_elements(Y)) is True
    from sympy.matrices.expressions.hadamard import HadamardProduct
    assert _ask_recursive(Q.real_elements(HadamardProduct(X, Y)),
                    Q.real_elements(X) & Q.real_elements(Y)) is True
    assert _ask_recursive(Q.complex_elements(X+Y), Q.real_elements(X) & Q.complex_elements(Y)) is True

    assert _ask_recursive(Q.real_elements(X.T), Q.real_elements(X)) is True
    assert _ask_recursive(Q.real_elements(X.I), Q.real_elements(X) & Q.invertible(X)) is True
    assert _ask_recursive(Q.real_elements(Trace(X)), Q.real_elements(X)) is True
    assert _ask_recursive(Q.integer_elements(Determinant(X)), Q.integer_elements(X)) is True
    assert _ask_recursive(Q.integer_elements(X.I), Q.integer_elements(X)) is None
    alpha = Symbol('alpha')
    assert _ask_recursive(Q.real_elements(alpha*X), Q.real_elements(X) & Q.real(alpha)) is True
    assert _ask_recursive(Q.real_elements(LofLU(X)), Q.real_elements(X)) is True
    e = Symbol('e', integer=True, negative=True)
    assert _ask_recursive(Q.real_elements(X**e), Q.real_elements(X) & Q.invertible(X)) is True
    assert _ask_recursive(Q.real_elements(X**e), Q.real_elements(X)) is None

def test_matrix_element_sets():
    X = MatrixSymbol('X', 4, 4)
    assert _ask_recursive(Q.real(X[1, 2]), Q.real_elements(X)) is True
    assert _ask_recursive(Q.integer(X[1, 2]), Q.integer_elements(X)) is True
    assert _ask_recursive(Q.complex(X[1, 2]), Q.complex_elements(X)) is True
    assert _ask_recursive(Q.integer_elements(Identity(3))) is True
    assert _ask_recursive(Q.integer_elements(ZeroMatrix(3, 3))) is True
    assert _ask_recursive(Q.integer_elements(OneMatrix(3, 3))) is True
    from sympy.matrices.expressions.fourier import DFT
    assert _ask_recursive(Q.complex_elements(DFT(3))) is True


def test_matrix_element_sets_slices_blocks():
    X = MatrixSymbol('X', 4, 4)
    assert _ask_recursive(Q.integer_elements(X[:, 3]), Q.integer_elements(X)) is True
    assert _ask_recursive(Q.integer_elements(BlockMatrix([[X], [X]])),
                        Q.integer_elements(X)) is True

def test_matrix_element_sets_determinant_trace():
    assert _ask_recursive(Q.integer(Determinant(X)), Q.integer_elements(X)) is True
    assert _ask_recursive(Q.integer(Trace(X)), Q.integer_elements(X)) is True


# https://github.com/sympy/sympy/pull/30175
def test_two_assumptions_about_one_matrix():
    assert _ask_recursive(Q.diagonal(X),
        Q.lower_triangular(X) & Q.upper_triangular(X)) is True
    assert _ask_recursive(Q.invertible(X), Q.fullrank(X) & Q.square(X)) is True
    assert _ask_recursive(Q.singular(X), ~Q.invertible(X)) is True


def test_scalar_factors():
    x = Symbol('x')
    assert _ask_recursive(Q.singular(x*Identity(2)), Q.zero(x)) is True
    assert _ask_recursive(Q.singular(MatMul(0, Identity(2)))) is True
    assert _ask_recursive(Q.invertible(x*X), Q.fullrank(X) & Q.zero(x)) is False
    assert _ask_recursive(Q.invertible(MatMul(0, X)), Q.fullrank(X)) is False
    assert _ask_recursive(Q.invertible(MatMul(0, C0x0))) is None
    assert _ask_recursive(Q.invertible(x*X), Q.invertible(X)) is None
    assert _ask_recursive(Q.invertible(x*X), Q.invertible(X) & Q.nonzero(x)) is True
    assert _ask_recursive(Q.invertible(I*X), Q.invertible(X)) is True
    assert _ask_recursive(Q.invertible(x*X), ~Q.invertible(X)) is False
    assert _ask_recursive(Q.fullrank(2*X*Z), Q.fullrank(X) & Q.fullrank(Z)) is True
    assert _ask_recursive(Q.symmetric(MatMul(0, X)), Q.symmetric(X)) is True
    assert _ask_recursive(Q.upper_triangular(x*X), Q.upper_triangular(X)) is True
    assert _ask_recursive(Q.positive_definite(2*X), Q.positive_definite(X)) is True
    assert _ask_recursive(Q.positive_definite(x*X), Q.positive_definite(X)) is None
    assert _ask_recursive(Q.orthogonal(-X), Q.orthogonal(X)) is True
    assert _ask_recursive(Q.unitary(I*X), Q.unitary(X)) is True
    assert _ask_recursive(Q.integer_elements(2*X), Q.integer_elements(X)) is True
    assert _ask_recursive(Q.integer_elements(X/2), Q.integer_elements(X)) is None
    assert _ask_recursive(Q.integer_elements(x*X),
        Q.integer_elements(X) & ~Q.integer(x)) is None


def test_submatrices():
    assert _ask_recursive(Q.singular(OneMatrix(2, 2)[:1, :1])) is None
    assert _ask_recursive(Q.singular(X[:1, :1]), Q.singular(X)) is None
    assert _ask_recursive(Q.singular(X[:1, :1]), Q.invertible(X)) is None
    assert _ask_recursive(Q.invertible(X[:1, :1]), Q.fullrank(X)) is None
    assert _ask_recursive(Q.orthogonal(X[:1, :1]), Q.orthogonal(X)) is None
    assert _ask_recursive(Q.unitary(X[:1, :1]), Q.unitary(X)) is None
    assert _ask_recursive(Q.invertible(X[:, :]), Q.invertible(X)) is True
    assert _ask_recursive(Q.symmetric(X[::2, ::2]), Q.symmetric(X)) is True
    assert _ask_recursive(Q.symmetric(X[:0, :0]), Q.symmetric(X)) is True
    assert _ask_recursive(Q.positive_definite(X[1:, 1:]),
        Q.positive_definite(X)) is True
    assert _ask_recursive(Q.lower_triangular(X[::2, ::2]),
        Q.lower_triangular(X)) is True
    assert _ask_recursive(Q.upper_triangular(X[::-1, ::-1]),
        Q.upper_triangular(X)) is None
    assert _ask_recursive(Q.upper_triangular(Y[:2, :2]),
        Q.upper_triangular(Y)) is True
    assert _ask_recursive(Q.fullrank(X[:1, :]), Q.invertible(X)) is True
    assert _ask_recursive(Q.fullrank(X[:, 1:]), Q.invertible(X)) is True
    assert _ask_recursive(Q.fullrank(X[:1, :1]), Q.orthogonal(X)) is None
    assert _ask_recursive(Q.real_elements(X[:1, :]), ~Q.real_elements(X)) is None


def test_products_of_symmetric_and_positive_definite_matrices():
    x = Symbol('x')
    assert _ask_recursive(Q.symmetric(X**x*Z), Q.symmetric(X) & Q.invertible(X)
        & Q.integer(x) & Q.symmetric(Z)) is None
    assert _ask_recursive(Q.symmetric(X**x*Z), Q.diagonal(X) & Q.invertible(X)
        & Q.integer(x) & Q.symmetric(Z)) is None
    assert _ask_recursive(Q.symmetric(X*Z*X), Q.symmetric(X) & Q.symmetric(Z)) is True
    assert _ask_recursive(Q.symmetric(X.T*Z*X), ~Q.symmetric(Z)) is None
    assert _ask_recursive(Q.symmetric(X**2*X), Q.symmetric(X)) is True
    assert _ask_recursive(Q.symmetric(X*Z), Q.diagonal(X) & Q.diagonal(Z)) is True
    assert _ask_recursive(Q.positive_definite(X*Z),
        Q.positive_definite(X) & Q.positive_definite(Z)) is None
    assert _ask_recursive(Q.positive_definite(X*Z),
        Q.positive_definite(X) & Q.positive_definite(Z)
        & Q.diagonal(X) & Q.diagonal(Z)) is True
    assert _ask_recursive(Q.positive_definite(X**2*X), Q.positive_definite(X)) is True
    assert _ask_recursive(Q.positive_definite(X.T*Z*X),
        Q.positive_definite(Z) & Q.invertible(X)) is None
    assert _ask_recursive(Q.positive_definite(X.T*Z*X),
        Q.positive_definite(Z) & Q.invertible(X) & Q.real_elements(X)) is True
    assert _ask_recursive(Q.positive_definite(X.adjoint()*Z*X),
        Q.positive_definite(Z) & Q.invertible(X)) is True
    assert _ask_recursive(Q.positive_definite(Y*Y.T), Q.fullrank(Y)) is None
    assert _ask_recursive(Q.positive_definite(Y*Y.T),
        Q.fullrank(Y) & Q.real_elements(Y)) is True
    assert _ask_recursive(Q.fullrank(Y*Y.T), Q.fullrank(Y)) is None


def test_products_through_fewer_dimensions():
    assert _ask_recursive(Q.invertible(Y.T*Y)) is False
    assert _ask_recursive(Q.orthogonal(Y.T*Y)) is False
    assert _ask_recursive(Q.unitary(Y.T*Y)) is False
    assert _ask_recursive(Q.positive_definite(Y.T*Y)) is False
    assert _ask_recursive(Q.invertible(V1*V1.T)) is False
    assert _ask_recursive(Q.fullrank(Y.T*Y), Q.fullrank(Y)) is False
    assert _ask_recursive(Q.invertible(Y*Y.T)) is None


def test_empty_and_rectangular_matrices():
    assert _ask_recursive(Q.singular(ZeroMatrix(0, 0))) is False
    assert _ask_recursive(Q.fullrank(ZeroMatrix(2, 0))) is True
    assert _ask_recursive(Q.positive_definite(ZeroMatrix(0, 0))) is True
    n = Symbol('n', integer=True, nonnegative=True)
    assert _ask_recursive(Q.invertible(ZeroMatrix(n, n))) is None
    assert _ask_recursive(Q.invertible(ZeroMatrix(n + 1, n + 1))) is False
    assert _ask_recursive(Q.singular(OneMatrix(0, 0))) is False
    assert _ask_recursive(Q.fullrank(OneMatrix(1, 3))) is True
    assert _ask_recursive(Q.upper_triangular(OneMatrix(1, 3))) is True
    assert _ask_recursive(Q.lower_triangular(OneMatrix(1, 3))) is False
    Z23 = ZeroMatrix(2, 3)
    assert _ask_recursive(Q.upper_triangular(Z23)) is True
    assert _ask_recursive(Q.lower_triangular(Z23)) is True
    assert _ask_recursive(Q.diagonal(Z23)) is False
    assert _ask_recursive(Q.upper_triangular(DiagonalMatrix(Y))) is True
    assert _ask_recursive(Q.diagonal(DiagonalMatrix(Y))) is False
    assert _ask_recursive(Q.diagonal(Y),
        Q.upper_triangular(Y) & Q.lower_triangular(Y)) is False


def test_numbers_computed_from_a_matrix():
    assert _ask_recursive(Q.positive_infinite(Trace(X)), Q.integer_elements(X)) is False
    assert _ask_recursive(Q.negative_infinite(Determinant(X)),
        Q.complex_elements(X)) is False
    assert _ask_recursive(Q.positive_infinite(X[0, 0]), Q.real_elements(X)) is False
    assert _ask_recursive(Q.finite(Trace(X)), Q.complex_elements(X)) is True
    for e in (Trace(X), Determinant(X), X[0, 0]):
        assert _ask_recursive(Q.extended_real(e), Q.positive_definite(X)) is True
    assert _ask_recursive(Q.real(X[0, 1]), Q.positive_definite(X)) is None
    assert _ask_recursive(Q.positive(Trace(C0x0)), Q.positive_definite(C0x0)) is None
    assert _ask_recursive(Q.positive(Determinant(C0x0)),
        Q.positive_definite(C0x0)) is True


def test_elements_of_products_and_blocks():
    assert _ask_recursive(Q.integer_elements(X*Z),
        ~Q.integer_elements(X) & Q.integer_elements(Z)) is None
    assert _ask_recursive(Q.real_elements(BlockMatrix([[X, Z]])),
        Q.real_elements(X)) is None
    assert _ask_recursive(Q.real_elements(BlockMatrix([[X, Z]])),
        ~Q.real_elements(X)) is False


def test_explicit_matrices_with_symbols():
    x = Symbol('x')
    assert _ask_recursive(Q.invertible(Matrix([[x]]))) is None
    assert _ask_recursive(Q.invertible(Matrix([[x]])), Q.zero(x)) is False
    assert _ask_recursive(Q.invertible(Matrix([[x, 0], [0, 1]])), Q.positive(x)) is True
    assert _ask_recursive(Q.invertible(Matrix([[1, 2], [2, 4]]))) is False


def test_dimensions_which_are_equal_but_written_differently():
    n = Symbol('n', integer=True, positive=True)
    H = MatrixSymbol('H', (n + 1)**2, n**2 + 2*n + 1)
    for e in (H, H.T, H*H):
        assert ask(Q.singular(e)) is not True
        assert ask(Q.diagonal(e)) is not False
    assert ask(Q.diagonal(ZeroMatrix(*H.shape))) is not False
    W = MatrixSymbol('W', n, n + 1)
    assert ask(Q.square(W)) is False
    assert ask(Q.singular(W)) is True


def test_factors_of_a_real_matrix():
    A = MatrixSymbol('A', 2, 2)
    for f in (eig(A)[0], eig(A)[1], LofCholesky(A), UofCholesky(A)):
        element = MatrixElement(f, 0, 0)
        assert ask(Q.extended_real(element), Q.real_elements(A)) is None
        assert ask(Q.real_elements(f), Q.real_elements(A)) is None
    for f in (LofLU(A), QofQR(A), SofSVD(A)):
        assert ask(Q.real_elements(f), Q.real_elements(A)) is True
        element = MatrixElement(f, 0, 0)
        assert ask(Q.extended_real(element), Q.real_elements(A)) is True


def test_matrices_without_a_shape():
    for pred in (Q.invertible, Q.singular, Q.diagonal, Q.normal, Q.symmetric,
                 Q.orthogonal, Q.fullrank, Q.positive_definite):
        assert _ask_recursive(pred(MatAdd())) is None
        assert ask(pred(MatAdd())) is None
    for pred in (Q.upper_triangular, Q.lower_triangular, Q.integer_elements):
        assert _ask_recursive(pred(MatAdd())) is True
        assert ask(pred(MatAdd())) is True
    for pred in (Q.invertible, Q.diagonal, Q.normal, Q.symmetric,
                 Q.orthogonal, Q.fullrank, Q.positive_definite):
        assert _ask_recursive(pred(MatMul())) is True
        assert ask(pred(MatMul())) is True
    assert _ask_recursive(Q.singular(MatMul())) is False
    assert ask(Q.singular(MatMul())) is False


def test_product_with_one():
    for pred in (Q.symmetric, Q.positive_definite):
        assert _ask_recursive(pred(MatMul(1, X)), pred(X)) is True
        assert ask(pred(MatMul(1, X)), pred(X)) is True
    assert _ask_recursive(Q.symmetric(MatMul(2, X)), Q.symmetric(X)) is True


def test_full_slice():
    for pred in (Q.diagonal, Q.upper_triangular, Q.lower_triangular,
                 Q.symmetric, Q.orthogonal, Q.unitary, Q.invertible,
                 Q.positive_definite, Q.fullrank, Q.real_elements,
                 Q.complex_elements, Q.integer_elements):
        assert _ask_recursive(pred(X[:, :]), ~pred(X)) is False
        assert _ask_recursive(pred(X[:, :]), pred(X)) is True
    assert _ask_recursive(Q.fullrank(Y[:, :]), ~Q.fullrank(Y)) is False
    assert _ask_recursive(Q.invertible(X[:1, :1]), ~Q.invertible(X)) is None


def test_inverse_and_negative_both_ways():
    for pred in (Q.diagonal, Q.upper_triangular, Q.lower_triangular,
                 Q.unitary, Q.orthogonal, Q.positive_definite):
        assert _ask_recursive(pred(X.I), ~pred(X)) is False
    for pred in (Q.real_elements, Q.complex_elements, Q.integer_elements):
        assert _ask_recursive(pred(-X), ~pred(X)) is False
        assert _ask_recursive(pred(-X), pred(X)) is True
    assert _ask_recursive(Q.integer_elements(2*X), ~Q.integer_elements(X)) is None


def test_orthogonal_times_transpose():
    for e in (X*X.T, X.T*X, X*Z*Z.T*X.T):
        assert _ask_recursive(Q.positive_definite(e),
                              Q.orthogonal(X) & Q.orthogonal(Z)) is True
    assert _ask_recursive(Q.positive_definite(X*Z*X.T),
                          Q.orthogonal(X) & Q.orthogonal(Z)) is None


def test_fullrank_of_gram_matrix():
    assert _ask_recursive(Q.fullrank(Y*Y.adjoint()), Q.fullrank(Y)) is True
    assert _ask_recursive(Q.fullrank(Y*Y.T),
                          Q.fullrank(Y) & Q.real_elements(Y)) is True
    assert _ask_recursive(Q.fullrank(Y*Y.T), Q.fullrank(Y)) is None
    assert _ask_recursive(Q.fullrank(Y.T*Y), Q.fullrank(Y)) is False
