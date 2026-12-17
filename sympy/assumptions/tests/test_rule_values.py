"""
Checks each rule by putting in numbers or matrices. What is true of a value is
found without ``ask``: from the value, or from ``value.is_<name>``.
"""
from __future__ import annotations

from itertools import product

from sympy.assumptions.ask import Q
from sympy.assumptions.matrix_rules import rules as matrix_rules, scalar_rules
from sympy.assumptions.number_rules import rules as number_rules
from sympy.assumptions.rule_compiler import (All, Count, Odd, Rule,
    WildMatrix, WildSeq)
from sympy.core import Add, I, Mul, Rational, S, Wild, pi
from sympy.functions import acos, sqrt
from sympy.logic.boolalg import Not
from sympy.matrices import Matrix, MatrixBase, eye, zeros
from sympy.matrices.expressions import (Inverse, MatMul, MatPow,
    MatrixSymbol)


half = Rational(1, 2)
NUMBERS = [S(n) for n in (0, 1, -1, 2, -2, 3, 4)] + [
    half, -half, Rational(1, 3), sqrt(2), -sqrt(2), sqrt(2)/2, pi,
    I, -I, 2*I, I/2, 1 + I, sqrt(2)*I, I*pi, I*pi/2, I*pi/4, 2*I*pi]
INFINITE = [S.Infinity, S.NegativeInfinity, S.ComplexInfinity]
FEW_NUMBERS = [S(n) for n in (0, 1, -1, 2, 4)] + [
    half, sqrt(2), -sqrt(2), pi, I, -2*I, 1 + I]
MATRICES = [
    eye(2), -eye(2), zeros(2, 2), Matrix([[2, 0], [0, 3]]),
    Matrix([[2, 1], [1, 2]]), Matrix([[0, 1], [1, 0]]),
    Matrix([[0, -1], [1, 0]]), Matrix([[1, 2], [0, 3]]),
    Matrix([[1, 0], [half, 1]]), Matrix([[0, 1], [0, 0]]),
    Matrix([[1, 1], [1, 1]]), Matrix([[I, 0], [0, 1]]),
    Matrix([[0, I], [-I, 0]]), Matrix([[sqrt(2), 0], [1, 1]])]
FEW_MATRICES = MATRICES[:8] + MATRICES[-4:]
INFINITE_MATRIX = Matrix([[S.ComplexInfinity, 0], [0, 1]])
EXPONENTS = [S(n) for n in (0, 1, 2, 3, -1, -2)] + [half]
RECTANGLES = [Matrix([[1, 2, 3], [4, 5, 6]]), zeros(3, 2)]

# Rules with these predicates are also checked for infinite arguments.
ABOUT_INFINITY = {
    Q.finite, Q.infinite, Q.positive_infinite, Q.negative_infinite,
    Q.extended_positive, Q.extended_negative, Q.extended_nonzero,
    Q.extended_nonnegative, Q.extended_nonpositive}

MATRIX_PROPERTIES = {
    'symmetric': lambda m: m == m.T,
    'square': lambda m: m.is_square,
    'invertible': lambda m: m.is_square and m.rank() == m.rows,
    'singular': lambda m: not (m.is_square and m.rank() == m.rows),
    'fullrank': lambda m: m.rank() == min(m.shape),
    'orthogonal': lambda m: m.is_square and _is_identity(m*m.T)
        and all(e.is_real for e in m),
    'unitary': lambda m: m.is_square and _is_identity(m*m.H),
    'positive_definite': lambda m: m.is_positive_definite and m == m.H,
    'upper_triangular': lambda m: m.is_upper,
    'lower_triangular': lambda m: m.is_lower,
    'diagonal': lambda m: m.is_square and m.is_diagonal(),
    'integer_elements': lambda m: all(e.is_integer for e in m),
    'real_elements': lambda m: all(e.is_real for e in m),
    'complex_elements': lambda m: all(e.is_complex for e in m),
}


def _is_identity(m):
    return m.expand() == eye(m.rows)


def _key(value):
    if isinstance(value, MatrixBase):
        return value.shape, tuple(value)
    return value


def _memoize(f):
    """
    Like ``cacheit``, but faster for matrices, which are hashed only by their
    shape.
    """
    values = {}

    def wrapper(*args):
        key = tuple(map(_key, args))
        if key not in values:
            values[key] = f(*args)
        return values[key]
    return wrapper


@_memoize
def truth(pred, value):
    """``None`` if it is not known whether the value has the property."""
    if isinstance(value, MatrixBase):
        return bool(MATRIX_PROPERTIES[pred.name](value))
    if pred.name.endswith('_elements'):
        return truth(getattr(Q, pred.name[:-len('_elements')]), value)
    if pred == Q.positive_infinite:
        return value is S.Infinity
    if pred == Q.negative_infinite:
        return value is S.NegativeInfinity
    if pred == Q.hermitian:
        return value.is_real
    if pred == Q.antihermitian:
        return value.is_zero or value.is_imaginary
    known = getattr(value, 'is_' + pred.name)
    if known is None and pred in (Q.real, Q.imaginary) and value.is_number:
        if all(abs(part.evalf(15)) > 10**-6 for part in value.as_real_imag()):
            return False
    return known


def literal(prop):
    return (prop.args[0], False) if isinstance(prop, Not) else (prop, True)


def has(value, props):
    known = [(truth(p, value), wanted) for p, wanted in
             map(literal, props if isinstance(props, tuple) else (props,))]
    return all(t is wanted for t, wanted in known)


def premise_holds(premise, args, put_in):
    if isinstance(premise, Count):
        n = 0
        for arg in args:
            if premise.each is not None and has(arg, premise.each):
                n += 1
            elif premise.others is None or not has(arg, premise.others):
                return False
        return min(n, 2 + n % 2) in premise.counts
    prop, wanted = literal(premise)
    values = [put_in(a) for a in prop.arguments]
    if prop.function in (Q.eq, Q.ne):
        return (values[0] == values[1]) == (wanted == (prop.function == Q.eq))
    return truth(prop.function, values[0]) is wanted


def choices(rule, pattern, loop):
    """The wildcards of the rule, and what to put in for them."""
    used = [literal(p) for p in (rule.head, *rule.body) if not isinstance(p, Count)]
    used = [(p.function, wanted) for p, wanted in used]
    for p in rule.body:
        if isinstance(p, Count):
            for props in (p.each, p.others):
                if props is not None:
                    used += map(literal, props if isinstance(props, tuple) else (props,))
    about_infinity = any(p in ABOUT_INFINITY or (p, wanted) == (Q.complex, False)
                         for p, wanted in used)
    infinite = INFINITE if about_infinity else []
    infinite_matrix = [INFINITE_MATRIX] if (Q.complex_elements, False) in used else []
    if loop:
        values = (FEW_MATRICES + infinite_matrix if isinstance(pattern.args[0], MatrixSymbol)
                  else FEW_NUMBERS + infinite)
        triples = values[::3] if infinite_matrix or values[0].is_Matrix else values
        return (), [*product(values, repeat=2), *product(triples, repeat=3)]
    if isinstance(pattern, MatrixSymbol):
        return (pattern,), [(m,) for m in MATRICES + RECTANGLES]
    matrices = pattern.atoms(MatrixSymbol)
    wilds = sorted(pattern.atoms(Wild) | matrices, key=str)
    if pattern.is_Matrix and not matrices:
        # Identity(y) and the like
        return wilds, [(S(n),) for n in (1, 2, 3)]
    numbers = EXPONENTS if matrices else NUMBERS + infinite
    return wilds, product(*[
        MATRICES + infinite_matrix if w in matrices else numbers for w in wilds])


def counterexamples(rule):
    """
    The arguments for which the premises hold and the head does not, and the
    number of those for which both do.
    """
    head, wanted = literal(rule.head)
    pattern = head.arguments[0]
    loop = any(isinstance(p, Count) for p in rule.body)
    wilds, possible = choices(rule, pattern, loop)
    wrong, right = [], 0
    for args in possible:
        replace = dict(zip(wilds, args))

        def put_in(expr):
            return evaluate(expr, args if loop and expr == pattern else None, replace)

        value = put_in(pattern)
        if value is None or value is S.NaN:
            continue
        if value is S.ComplexInfinity and head.function in (Q.complex, Q.algebraic):
            # 1/0 and log(0) are not values which could have these.
            continue
        if not all(premise_holds(p, args, put_in) for p in rule.body):
            continue
        answer = truth(head.function, value)
        if answer is wanted:
            right += 1
        elif answer is not None:
            wrong.append((args, value))
    return wrong, right


def evaluate(expr, args, replace):
    if args is None:
        if expr in replace:
            return replace[expr]
        if not expr.args or not (expr.has(Wild) or expr.has(MatrixSymbol)):
            return expr
        args = [evaluate(a, None, replace) for a in expr.args]
    return _apply(expr.func, *args)


@_memoize
def _apply(func, *args):
    if any(isinstance(a, MatrixBase) for a in args) and (
            func is Inverse or func is MatPow and args[1] not in (0, 1, 2, 3)):
        if args[0].det() == 0:
            return None
    value = func(*args)
    if hasattr(value, 'as_explicit'):
        value = value.doit()
        value = value.as_explicit() if hasattr(value, 'as_explicit') else value
    elif not isinstance(value, MatrixBase):
        value = value.doit()
    if isinstance(value, MatrixBase):
        return value.as_immutable().expand()
    return value.expand()


def test_rules():
    for rule in number_rules + matrix_rules + scalar_rules:
        wrong, right = counterexamples(rule)
        assert not wrong, (rule, wrong[:3])
        assert right, f'no value which the test puts in is an example of {rule}'


def test_false_rules_are_found():
    x, y = Wild('x'), Wild('y')
    xs, Xs = WildSeq('xs'), WildSeq('Xs', WildMatrix)
    for rule in (
            Rule(Q.positive(x**2), Q.real(x)),
            Rule(Q.real(x**y), Q.real(x), Q.integer(y)),
            Rule(Q.positive(acos(x)), Q.nonpositive(x - 1), Q.nonnegative(x + 1)),
            Rule(Q.imaginary(Mul(*xs)), Odd(Q.imaginary, xs, others=Q.real)),
            Rule(Q.finite(Add(*xs)), All(Q.extended_real, xs)),
            Rule(Q.symmetric(MatMul(*Xs)), All(Q.symmetric, Xs))):
        wrong, _ = counterexamples(rule)
        assert wrong, rule
