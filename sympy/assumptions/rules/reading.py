"""
What is known from the start of a query, as the bits of predicates: what the
assumptions say, and what each expression says of itself.

This is the first part of answering a query. ``dispatch`` then works out what
to try for the class of an expression, and ``search`` tries it.

Numbers and matrices have different predicates. Each kind, ``NUMBERS`` or
``MATRICES``, holds the tables of its predicates and reads an expression in
its own way.
"""
from __future__ import annotations

from sympy.assumptions.ask import Q
from sympy.assumptions.assume import AppliedPredicate
from sympy.assumptions.cnf import CNF
from sympy.assumptions.relation.binrel import AppliedBinaryRelation
from sympy.assumptions.rules import matrices_generated as matrix_tables
from sympy.assumptions.rules import numbers_generated as number_tables
from sympy.assumptions.rules.numbers_generated import ZERO
from sympy.core.add import Add
from sympy.core.cache import cacheit
from sympy.core.mul import Mul
from sympy.core.numbers import (ComplexInfinity, Exp1, ImaginaryUnit, Number,
    NumberSymbol)
from sympy.core.power import Pow
from sympy.core.singleton import S
from sympy.core.symbol import Symbol
from sympy.functions.elementary.exponential import exp
from sympy.logic.boolalg import And, Not
from sympy.matrices.expressions.matexpr import MatrixExpr
from sympy.matrices.expressions.matmul import MatMul


ATOMIC_NUMBERS = (Number, NumberSymbol, ImaginaryUnit, ComplexInfinity)

# The predicates which are known of a number such as 3 or pi.
NUMBER_ASSUMPTIONS = (
    'positive', 'negative', 'zero', 'real', 'imaginary', 'complex',
    'algebraic', 'transcendental', 'integer', 'rational', 'irrational',
    'even', 'odd', 'finite', 'infinite', 'extended_real',
    'extended_positive', 'extended_negative', 'commutative')


class Kind:
    """
    Numbers, or matrices: the predicates of the kind as bits, what follows
    from each, and the compiled rules. Each kind reads an expression in its own
    way, in ``read``, which gives the arguments of the expression, the class
    whose rules it has if they are not those of its own class, and the
    predicates of the kind which are true and which are false of it from the
    start.

    Parameters
    ==========

    tables : module
        The generated tables of the predicates.

    rules : dict
        For each class, the steps from its rules for each predicate.

    general : type
        The class of what holds for any expression of the kind. Its
        superclasses are of another kind.
    """

    # Expressions for which what holds for ``general`` is not used
    not_for = ()

    def __init__(self, tables, rules, general):
        self.bits = {pred: 1 << i for i, pred in enumerate(tables.PREDICATES)}
        self.names = {pred.name: bit for pred, bit in self.bits.items()}
        self.implied_by_true = tables.IMPLIED_BY_TRUE
        self.implied_by_false = tables.IMPLIED_BY_FALSE
        self.deduced = tables.DEDUCED
        self.rules = rules
        self.general = general

    def implied(self, bit, value):
        """What follows from the predicate being true, or false."""
        return (self.implied_by_true if value else self.implied_by_false)[bit]


class Numbers(Kind):
    """
    The predicates of numbers. A symbol has its assumptions, a number such as
    3 or pi what it says of itself, and a power of ``E`` the rules of ``exp``.
    The rules of ``object``, about predicates of the same number, are not used
    for a matrix.
    """

    not_for = MatrixExpr

    def read(self, expr):
        cls = type(expr)
        if issubclass(cls, Symbol):
            return expr.args, None, *_symbol_facts(self, expr)
        if issubclass(cls, ATOMIC_NUMBERS):
            return expr.args, None, *_number_facts(self, expr)
        if cls is Pow and isinstance(expr.args[0], Exp1):
            return expr.args[1:], exp, 0, 0
        return expr.args, None, 0, 0


class Matrices(Kind):
    """
    The predicates of matrices. A product of matrices with a number, such as
    ``2*A*B``, has the arguments ``2`` and ``A*B``, and the rules of ``Mul``
    instead of those of ``MatMul``.
    """

    def read(self, expr):
        args = expr.args
        if isinstance(expr, MatMul):
            matrices = tuple([a for a in args if a.is_Matrix])
            if len(matrices) < len(args):
                coeff = Mul(*[a for a in args if not a.is_Matrix])
                if coeff is not S.One:
                    product = (matrices[0] if len(matrices) == 1
                               else MatMul(*matrices))
                    return (coeff, product), Mul, 0, 0
            args = matrices
        return args, None, 0, 0


def _symbol_facts(kind, symbol):
    true = false = 0
    for name, value in list(symbol._assumptions.items()):
        bit = kind.names.get(name)
        if bit is not None and value is not None:
            t, f = kind.implied(bit, value)
            true |= t
            false |= f
    return true, false


@cacheit
def _number_facts(kind, number):
    true = false = 0
    for name in NUMBER_ASSUMPTIONS:
        value = getattr(number, 'is_' + name)
        if value is not None:
            t, f = kind.implied(kind.names[name], value)
            true |= t
            false |= f
    return true, false


NUMBERS = Numbers(number_tables,
                  {**number_tables.RULES, **matrix_tables.SCALAR_RULES},
                  general=object)

MATRICES = Matrices(matrix_tables, matrix_tables.RULES, general=MatrixExpr)


@cacheit
def read_assumptions(assumptions):
    """
    The predicates of numbers and of matrices which are assumed to be true and
    false of each expression, the numbers with which expressions are
    compared, and the other predicates which are assumed to be true or false,
    such as ``Q.is_true(x)``.
    """
    numbers = {}
    matrices = {}
    compared = {}
    others = {}
    if assumptions is True or assumptions is S.true:
        return numbers, matrices, compared, others
    literals = []
    for part in And.make_args(assumptions):
        atom = part.args[0] if isinstance(part, Not) else part
        if isinstance(atom, AppliedPredicate):
            literals.append((atom, atom is part))
        else:
            for clause in CNF.from_prop(part).clauses:
                if len(clause) == 1:
                    literal, = clause
                    literals.append((literal.lit, not literal.is_Not))
                else:
                    _read_alternatives(clause, numbers)
    for atom, value in literals:
        if not isinstance(atom, AppliedPredicate):
            continue
        pred, args = atom.function, atom.arguments
        if len(args) == 1 and (pred in NUMBERS.bits
                               or pred in MATRICES.bits):
            for kind, assumed in ((NUMBERS, numbers), (MATRICES, matrices)):
                bit = kind.bits.get(pred)
                if bit is not None:
                    t, f = kind.implied(bit, value)
                    true, false = assumed.get(args[0], (0, 0))
                    assumed[args[0]] = (true | t, false | f)
        elif not isinstance(atom, AppliedBinaryRelation):
            others[atom] = value
        else:
            if not value:
                atom = atom.negated
                if not isinstance(atom, AppliedBinaryRelation):
                    continue
            if isinstance(atom.lhs, Number) and atom.reversed != atom:
                atom = atom.reversed
            if isinstance(atom.rhs, Number):
                compared.setdefault(atom.lhs, []).append(
                    (atom.function, atom.rhs))
    for expr, (true, false) in numbers.items():
        # x - 1 is zero, or nonzero
        if isinstance(expr, Add) and (true | false) & ZERO:
            number, rest = expr.as_coeff_Add()
            compared.setdefault(rest, []).append(
                (Q.eq if true & ZERO else Q.ne, -number))
    return numbers, matrices, compared, others


def _read_alternatives(clause, numbers):
    """
    What follows about one expression from each of the predicates of a
    clause, such as ``Q.real(x) | Q.imaginary(x)``.
    """
    atoms = [literal.lit for literal in clause]
    # An empty clause is false: the assumptions contradict each other.
    if not atoms or not all(isinstance(atom, AppliedPredicate)
               and atom.function in NUMBERS.bits
               and atom.arguments == atoms[0].arguments for atom in atoms):
        return
    true = false = ~0
    for literal in clause:
        t, f = NUMBERS.implied(
            NUMBERS.bits[literal.lit.function], not literal.is_Not)
        true &= t
        false &= f
    expr, = atoms[0].arguments
    t, f = numbers.get(expr, (0, 0))
    numbers[expr] = (t | true, f | false)
