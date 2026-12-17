from __future__ import annotations

import ast
from pathlib import Path

from sympy.assumptions import (matrix_rules, matrix_rules_generated,
    number_rules, number_rules_generated)
from sympy.assumptions.ask import Q, _ask_recursive
from sympy.assumptions.facts import get_known_facts_keys
from sympy.assumptions.rule_compiler import (Rule, matrix_rules_source,
    number_rules_source)
from sympy.core import Symbol, Wild
from sympy.matrices.expressions import MatrixSymbol, Trace
from sympy.testing.pytest import raises


def source(module):
    return Path(module.__file__).read_text(encoding='utf-8')


def test_generated_files_are_up_to_date():
    message = 'run bin/ask_update.py'
    assert source(number_rules_generated) == number_rules_source(
        number_rules.rules), message
    assert source(matrix_rules_generated) == matrix_rules_source(
        matrix_rules.rules, matrix_rules.scalar_rules), message


def test_numbers_and_matrices_are_separate():
    numbers = set(number_rules_generated.PREDICATES)
    matrices = set(matrix_rules_generated.PREDICATES)
    assert not numbers & matrices
    assert numbers | matrices == set(get_known_facts_keys()) - {Q.is_true}

    for module in (number_rules, number_rules_generated):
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
