"""
Which steps decide a predicate for the expressions of a class: the rules, the
handlers and the old assumptions, in the order in which they are tried.

This is the second part of answering a query, after ``reading`` and before
``search``. It depends only on the class of an expression, so the steps are
worked out once for each class and kept in ``steps_cache``.

As with multiple dispatch, only the handler and the rules of the most specific
class which has either are used, or those of the next class if the handler
raises ``MDNotImplementedError``, followed by what holds for any number, or any
matrix.
"""
from __future__ import annotations

from sympy.assumptions.assume import steps_cache
from sympy.assumptions.rules.numbers_generated import WHEN
from sympy.core.add import Add
from sympy.core.expr import Expr
from sympy.core.mul import Mul
from sympy.core.power import Pow
from sympy.core.symbol import Dummy, Symbol, Wild
from sympy.functions.elementary.exponential import exp
from sympy.functions.elementary.trigonometric import acot
from sympy.matrices.expressions.special import GenericIdentity, GenericZeroMatrix


# Kinds of steps which are not in the generated tables
HANDLER, OLD_ASSUMPTION = 3, 4

# Matrices without a shape
SHAPELESS = (GenericIdentity, GenericZeroMatrix)

# Other subclasses of Symbol can define their own properties.
PLAIN_SYMBOLS = (Symbol, Dummy, Wild)

# The predicates which are looked up as ``expr.is_<name>`` if no class below
# ``Expr`` has a handler or rules for them.
OLD_ASSUMPTIONS = frozenset((
    'positive', 'negative', 'zero', 'nonzero', 'nonnegative', 'nonpositive',
    'real', 'imaginary', 'complex', 'integer', 'rational', 'irrational',
    'transcendental', 'even', 'odd', 'prime', 'composite'))

# The predicates of some classes which are decided as for a class without
# rules and then by the rules of the class. is_<name> and the handler of Basic
# decide more of these than the rules, and is_<name> is cached between queries.
PASSED_ON = {
    Add: ('zero', 'nonnegative', 'nonpositive', 'odd'),
    Mul: ('odd',),
    Pow: ('zero', 'odd', 'transcendental'),
    acot: ('negative',),
    exp: ('negative',),
}

def steps_for(kind, expr_class, rules_of=None):
    """
    For each predicate of the kind, what to try in order to decide it for
    expressions of the class. The rules of ``rules_of``, if it is given, take
    the place of those of the class itself.
    """
    by_kind = steps_cache.get(expr_class)
    if by_kind is None:
        by_kind = steps_cache[expr_class] = {}
    steps = by_kind.get((kind, rules_of))
    if steps is None:
        steps = {}
        for pred, bit in kind.bits.items():
            found = (specific_steps(kind, pred, bit, expr_class,
                                    rules_of or expr_class)
                     + general_steps(kind, pred, bit, expr_class))
            if found:
                steps[bit] = tuple(found)
        by_kind[kind, rules_of] = steps
    return steps


def specific_steps(kind, pred, bit, expr_class, rules_of, start=0,
                   declined=()):
    """
    The handler and the rules of the most specific class which has either for
    the predicate, with the rules of ``rules_of`` for the class itself. The
    handler is the one which the dispatcher of the predicate chooses. Above
    ``Expr`` there are no rules, and ``expr.is_<name>`` is looked up before the
    handler.

    If the handler raises ``MDNotImplementedError``, what the next class would
    have had is tried: the classes from ``start`` in the MRO, without the
    handlers of the classes in ``declined``. For the predicates in
    ``PASSED_ON``, that comes before the rules of the class.
    """
    chosen = next((c for c, in pred.handler.ordering
                   if issubclass(expr_class, c) and c is not kind.general
                   and c not in declined), None)

    def handler(c):
        passed_to = specific_steps(kind, pred, bit, expr_class, rules_of, i,
                                   declined + (c,))
        return (HANDLER, pred.handler.funcs[c,], tuple(passed_to))

    steps = []
    i = start
    for c in expr_class.__mro__[start:]:
        if c is kind.general or (chosen is not None
                                 and not issubclass(c, chosen)):
            break
        i += 1
        if c is Expr and c is not chosen:
            steps += old_assumption(expr_class, pred)
        rules = class_rules(kind, c, bit, expr_class, rules_of)
        if c is chosen:
            return steps + [handler(c)] + rules
        if rules and pred.name in PASSED_ON.get(c, ()):
            return steps + specific_steps(
                kind, pred, bit, expr_class, rules_of, i, declined) + rules
        if rules:
            return steps + rules
    if chosen is not None:
        steps.append(handler(chosen))
    return steps


def class_rules(kind, c, bit, expr_class, rules_of):
    """
    The rules of the class ``c`` for expressions of ``expr_class``. A matrix
    without a shape has no arguments. Of the rules of its superclass, only
    those about the matrix itself apply to it.
    """
    rules = list(kind.rules.get(rules_of if c is expr_class else c, {})
                 .get(bit, ()))
    if issubclass(expr_class, SHAPELESS):
        return [rule for rule in rules if rule[0] == WHEN
                and all(p[0] == -1 for p in rule[1] + rule[2])]
    return rules


def general_steps(kind, pred, bit, expr_class):
    """
    What holds for any expression of the kind, last, except for the
    expressions in ``kind.not_for``.
    """
    if (not issubclass(expr_class, kind.general)
            or issubclass(expr_class, kind.not_for)):
        return []
    handler = pred.handler.funcs.get((kind.general,))
    steps = [] if handler is None else [(HANDLER, handler, ())]
    return steps + list(kind.rules.get(kind.general, {}).get(bit, ()))


def old_assumption(expr_class, pred):
    """
    The lookup of ``expr.is_<name>``. That of a plain symbol is already in its
    facts, and a subclass of Symbol can say more of itself in is_<name> than
    its assumptions.
    """
    name = pred.name
    if ((name in OLD_ASSUMPTIONS or issubclass(expr_class, Symbol))
            and expr_class not in PLAIN_SYMBOLS
            and hasattr(expr_class, 'is_' + name)):
        return [(OLD_ASSUMPTION, 'is_' + name)]
    return []
