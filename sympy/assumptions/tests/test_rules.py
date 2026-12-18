from __future__ import annotations

import ast
import gc
import weakref
from abc import ABC
from pathlib import Path

from sympy.assumptions.rules import (matrices, matrices_generated, numbers,
    numbers_generated)
from sympy.assumptions.ask import Q, _ask_recursive
from sympy.assumptions.assume import Predicate, steps_cache
from sympy.assumptions.facts import get_known_facts_keys
from sympy.assumptions.rules.compiler import (Rule, matrix_rules_source,
    number_rules_source)
from sympy.assumptions.rules.numbers_generated import ZERO
from sympy.assumptions.rules.search import Query
from sympy.assumptions.relation.binrel import BinaryRelation
from sympy.core import Add, E, Eq, Expr, I, Mul, Pow, Symbol, Wild, symbols
from sympy.core.cache import clear_cache
from sympy.functions.elementary.exponential import exp
from sympy.matrices.expressions import MatrixSymbol, Trace
from sympy.multipledispatch import MDNotImplementedError
from sympy.testing.pytest import raises


def source(module):
    return Path(module.__file__).read_text(encoding='utf-8')


def test_generated_files_are_up_to_date():
    message = 'run bin/ask_update.py'
    assert source(numbers_generated) == number_rules_source(
        numbers.rules), message
    assert source(matrices_generated) == matrix_rules_source(
        matrices.rules, matrices.scalar_rules), message


def test_numbers_and_matrices_are_separate():
    number_predicates = set(numbers_generated.PREDICATES)
    matrix_predicates = set(matrices_generated.PREDICATES)
    assert not number_predicates & matrix_predicates
    assert number_predicates | matrix_predicates == set(
        get_known_facts_keys()) - {Q.is_true}

    for module in (numbers, numbers_generated):
        imported = [node.module for node in ast.walk(ast.parse(source(module)))
                    if isinstance(node, ast.ImportFrom)]
        assert not [name for name in imported if 'matri' in name]

    x = Wild('x')
    raises(ValueError, lambda: number_rules_source(
        [Rule(Q.positive(x), Q.invertible(x))]))


def test_rules_which_connect_a_matrix_and_a_number():
    X = MatrixSymbol('X', 3, 3)
    n = Symbol('n')
    assert _ask_recursive(Q.positive(Trace(X)), Q.positive_definite(X)) is True
    assert _ask_recursive(Q.symmetric(X**n), Q.symmetric(X)) is None
    assert _ask_recursive(
        Q.symmetric(X**n), Q.symmetric(X) & Q.positive(n) & Q.integer(n)) is True
    assert _ask_recursive(
        Q.symmetric(X**n), Q.symmetric(X) & Q.integer(n) & Q.invertible(X)) is True


def test_predicate_without_facts():
    x = Symbol('x')
    assert _ask_recursive(Q.noninteger(x), Q.noninteger(x)) is True
    assert _ask_recursive(Q.noninteger(x)) is None


def test_handlers_of_users():
    x, y = symbols('x y')

    class MyExpr(Expr):
        pass

    class MyAdd(Add):
        pass

    class MySymbol(Symbol):
        def _eval_is_integer(self):
            return True

    class Abstract(ABC):
        pass

    class Virtual(Expr):
        pass

    Abstract.register(Virtual)

    class Delegating(Predicate):
        name = 'delegating'

        def eval(self, args, assumptions=True):
            return super().eval(args, assumptions)

    class MyRelation(BinaryRelation):
        name = 'myrelation'

    Q.positive.register(MyExpr)(lambda expr, *, assumptions: True)
    Q.positive.register(MyAdd)(lambda expr, assumptions: False)
    Q.real.register(Abstract)(lambda expr, assumptions: True)
    Delegating.register(Symbol)(lambda expr, assumptions: True)

    assert _ask_recursive(Q.positive(MyExpr())) is True
    assert _ask_recursive(
        Q.positive(MyAdd(x, y)), Q.positive(x) & Q.positive(y)) is False
    assert _ask_recursive(Q.real(Virtual())) is True
    assert _ask_recursive(Delegating()(x)) is True
    assert _ask_recursive(Q.integer(MySymbol('n', positive=True))) is True
    assert _ask_recursive(
        Q.integer(1/x), Q.integer(x) & MyRelation()(x, 2)) is None


def test_handlers_of_a_more_specific_class_come_first():
    class Abstract(ABC):
        pass

    class Concrete(Expr):
        pass

    Abstract.register(Concrete)
    Q.positive.register(Abstract)(lambda expr, assumptions: False)
    Q.positive.register(Concrete)(lambda expr, assumptions: True)
    assert _ask_recursive(Q.positive(Concrete())) is True

    class MyAdd(Add):
        pass

    class MyMul(Mul):
        pass

    class MyPow(Pow):
        pass

    t = Symbol('t', positive=True)
    Q.zero.register(MyAdd)(lambda expr, assumptions: True)
    Q.nonnegative.register(MyMul)(lambda expr, assumptions: False)
    Q.nonnegative.register(MyPow)(lambda expr, assumptions: False)
    assert _ask_recursive(Q.zero(MyAdd(t, 2))) is True
    assert _ask_recursive(Q.nonnegative(MyMul(t, 2))) is False
    assert _ask_recursive(Q.nonnegative(MyPow(t, 2))) is False


def test_a_handler_which_declines_passes_the_question_on():
    class MyAdd(Add):
        pass

    class MyMul(Mul):
        pass

    class MyPow(Pow):
        pass

    def decline(expr, assumptions):
        raise MDNotImplementedError

    s, t = symbols('s t', positive=True)
    for cls in (MyAdd, MyMul, MyPow):
        Q.real.register(cls)(decline)
        assert _ask_recursive(Q.real(cls(s, t))) is True


def test_held_power_of_e_uses_the_handlers_of_pow():
    e = Pow(E, Symbol('t'), evaluate=False)
    handler = Q.algebraic.handler
    Q.algebraic.register(Pow)(lambda expr, assumptions: True)
    Q.algebraic.register(exp)(lambda expr, assumptions: False)
    try:
        assert _ask_recursive(Q.algebraic(e)) is True
    finally:
        for types in ((Pow,), (exp,)):
            del handler.funcs[types]
        handler._cache.clear()
        handler.reorder()
        steps_cache.clear()
    assert _ask_recursive(Q.algebraic(e)) is None


def test_steps_do_not_keep_classes_alive():
    cls = type('Temporary', (Expr,), {})
    assert _ask_recursive(Q.algebraic(cls())) is None
    reference = weakref.ref(cls)
    del cls
    clear_cache()
    gc.collect()
    assert reference() is None


def test_relations():
    x, y = symbols('x y')
    assert _ask_recursive(Eq(x, x, evaluate=False)) is True
    assert _ask_recursive(x > y, x > y) is True


def test_sums_are_not_asked_for_their_legacy_finiteness():
    e = Add(*symbols('w:3'))
    assert _ask_recursive(Q.finite(e)) is None
    assert 'finite' not in e._assumptions
    e = Add(*symbols('w:3', positive=True))
    assert _ask_recursive(Q.finite(e)) is True
    assert 'finite' not in e._assumptions


def test_real_product_is_decided_before_asking_for_zero_factors():
    x, y = symbols('x y', real=True)
    query = Query(True)
    assert query.prove(Q.real(x*y)) is True
    assert not query.numbers.facts[x].tried & ZERO
    v = symbols('v:3', real=True)
    assert _ask_recursive(Q.real(Mul(I, *v)), Q.zero(v[0])) is True



def test_old_assumption_of_a_sum_is_looked_up_before_its_rules():
    p = symbols('p:3', positive=True)
    query = Query(True)
    assert query.prove(Q.zero(Add(*p))) is False
    assert p[0] not in query.numbers.facts
