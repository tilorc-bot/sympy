"""
Answers queries by backward chaining over compiled rules.

To decide a predicate of an expression, the rules for the class of the
expression are tried. Their premises are predicates of its arguments, or of the
expression itself, which are decided in the same way.

The rules are the tables of ``sympy.assumptions.rules_generated``. There is no
matching or substitution: a premise is the index of an argument and the
predicates which it must have, as the bits of integers.

What is found out about an expression is kept in its ``Facts`` for as long as
the query lasts, together with what it implies, so nothing is proved twice. A
predicate which is being decided, or could not be, is marked in
``Facts.tried``. This also ends the search when a question leads back to
itself.

``sympy.assumptions.rules`` has the rules, and
``sympy.assumptions.rule_compiler`` explains how they are written. Handlers
registered to a predicate (``sympy.assumptions.handlers``) are used together
with the rules of the same class.
"""
from __future__ import annotations

from contextvars import ContextVar
from operator import ge, gt, le, lt

from sympy.assumptions.ask import Q
from sympy.assumptions.assume import AppliedPredicate, Predicate, steps_cache
from sympy.assumptions.cnf import CNF
from sympy.assumptions.handlers.numeric import (is_even_number,
    is_integer_number, is_prime_number, sign_and_reality)
from sympy.assumptions.relation.binrel import AppliedBinaryRelation
from sympy.assumptions.rules_generated import (CONSTANTS, DECLARED, DEDUCED,
    IMPLIED_BY_FALSE, IMPLIED_BY_TRUE, PREDICATES, RULES, TERMS, WHEN, COUNT,
    COMMUTATIVE, EVEN, IMAGINARY, INTEGER,
    NEGATIVE, POSITIVE, PRIME, RATIONAL, REAL, SQUARE, ZERO)
from sympy.core.add import Add
from sympy.core.cache import cacheit
from sympy.core.expr import Expr
from sympy.core.mul import Mul
from sympy.core.numbers import (ComplexInfinity, Exp1, ImaginaryUnit, NaN,
    Number, NumberSymbol, Rational)
from sympy.core.power import Pow
from sympy.core.singleton import S
from sympy.core.symbol import Symbol
from sympy.functions.elementary.exponential import exp
from sympy.logic.boolalg import (And, BooleanFalse, BooleanTrue, Equivalent,
    Implies, Not, Or)
from sympy.matrices.expressions.matexpr import MatrixExpr
from sympy.matrices.expressions.matmul import MatMul


# Kinds of steps which are not in the generated tables
HANDLER, OLD_ASSUMPTION, NUMBER = 2, 3, 4

BITS = {pred: 1 << i for i, pred in enumerate(PREDICATES)}
NAMES = {pred.name: bit for pred, bit in BITS.items()}

# The predicates of an expression which are looked up as ``expr.is_<name>`` if
# there is no rule for its class.
OLD_ASSUMPTIONS = tuple((NAMES[name], 'is_' + name) for name in (
    'positive', 'negative', 'zero', 'nonzero', 'nonnegative', 'nonpositive',
    'real', 'imaginary', 'complex', 'integer', 'rational', 'irrational',
    'transcendental', 'even', 'odd', 'prime', 'composite'))

# Those which are known of a number such as 3 or pi.
NUMBER_ASSUMPTIONS = tuple((NAMES[name], 'is_' + name) for name in (
    'positive', 'negative', 'zero', 'real', 'imaginary', 'complex',
    'algebraic', 'transcendental', 'integer', 'rational', 'irrational', 'even',
    'odd', 'finite', 'infinite', 'extended_real', 'extended_positive',
    'extended_negative', 'commutative'))

COMPARE = {Q.gt: gt, Q.ge: ge, Q.lt: lt, Q.le: le}

ATOMIC_NUMBERS = (Number, NumberSymbol, ImaginaryUnit, ComplexInfinity)


class Facts:
    """What is known about an expression: one bit for each predicate."""

    __slots__ = ('expr', 'args', 'steps', 'true', 'false', 'tried', 'is_number')

    def __init__(self, expr, args, steps, true, false):
        self.expr = expr
        self.args = args
        self.steps = steps
        self.true = true
        self.false = false
        self.tried = 0
        self.is_number = None

    def learn(self, bit, value):
        true, false = (IMPLIED_BY_TRUE if value else IMPLIED_BY_FALSE)[bit]
        self.true |= true
        self.false |= false


class Prover:
    """Decides predicates under fixed assumptions."""

    def __init__(self, assumptions):
        self.assumptions = assumptions
        self.assumed, self.compared = _read_assumptions(assumptions)
        self.facts = {}
        self.others = {}

    def facts_of(self, expr):
        facts = self.facts.get(expr)
        if facts is None:
            facts = self.facts[expr] = self._new_facts(expr)
        return facts

    def _new_facts(self, expr):
        true, false = self.assumed.get(expr, (0, 0))
        cls = type(expr)
        args = expr.args
        if issubclass(cls, Symbol):
            t, f = _symbol_facts(expr)
        elif issubclass(cls, ATOMIC_NUMBERS):
            t, f = _number_facts(expr)
        elif cls is Pow and isinstance(args[0], Exp1):
            return Facts(expr, args[1:], _steps(exp), true, false)
        elif issubclass(cls, MatrixExpr):
            if issubclass(cls, MatMul):
                args = tuple([a for a in args if a.is_Matrix])
            rows, cols = expr.shape
            t, f = (IMPLIED_BY_TRUE if rows == cols else IMPLIED_BY_FALSE)[SQUARE]
        else:
            return Facts(expr, args, _steps(cls), true, false)
        # The assumptions of the query take precedence.
        return Facts(expr, args, _steps(cls), true | t & ~false, false | f & ~true)

    def ask(self, bit, facts):
        """Whether the predicate holds, as ``True``, ``False`` or ``None``."""
        if facts.true & bit:
            return True
        if facts.false & bit:
            return False
        if facts.tried & bit:
            return None
        facts.tried |= bit

        if facts.true | facts.false:
            for true, false, value in DEDUCED.get(bit, ()):
                if facts.true & true == true and facts.false & false == false:
                    facts.learn(bit, value)
                    return value

        for step in facts.steps.get(bit, ()):
            kind = step[0]
            if kind == WHEN:
                _, premises, equalities, conclusion = step
                if premises and not self._hold(premises, facts):
                    continue
                if equalities and not self._equalities_hold(equalities, facts):
                    continue
                facts.true |= conclusion[0]
                facts.false |= conclusion[1]
            elif kind == COUNT:
                self._count(step, facts)
            elif kind == HANDLER:
                value = self._call(step[1], facts.expr)
                if value is not None:
                    # Only the answer itself is kept, not what it implies.
                    if value:
                        facts.true |= bit
                    else:
                        facts.false |= bit
            elif kind == OLD_ASSUMPTION:
                value = getattr(facts.expr, step[1])
                if value is not None:
                    facts.learn(bit, value)
            else:
                self._evaluate(bit, facts)
            if facts.true & bit:
                return True
            if facts.false & bit:
                return False
        return None

    def _has(self, facts, prop):
        true, false, goals = prop
        if facts.true & true == true and facts.false & false == false:
            return True
        if facts.true & false or facts.false & true:
            return False
        for bit, value in goals:
            if self.ask(bit, facts) is not value:
                return False
        return True

    def _hold(self, premises, facts):
        for index, true, false, goals in premises:
            if index >= 0:
                other = self.facts_of(facts.args[index])
            elif index == -1:
                other = facts
            else:
                other = self.facts_of(_build(TERMS[-2 - index], facts.args))
            if other.true & true == true and other.false & false == false:
                continue
            if other.true & false or other.false & true:
                return False
            for bit, value in goals:
                if self.ask(bit, other) is not value:
                    return False
        return True

    def _count(self, step, facts):
        _, each, others, premises, stop, outcomes = step
        n = 0
        for arg in facts.args:
            arg = self.facts_of(arg)
            if each is not None and self._has(arg, each):
                n += 1
                if n == stop:
                    break
            elif others is not None and not self._has(arg, others):
                return
        true, false = outcomes[n if n < 3 else 2 + n % 2]
        if (true or false) and (not premises or self._hold(premises, facts)):
            facts.true |= true
            facts.false |= false

    def _equalities_hold(self, equalities, facts):
        return all(self._equals(facts.args[index] if index >= 0 else facts.expr,
                                CONSTANTS[constant]) is value
                   for index, constant, value in equalities)

    def _equals(self, expr, number):
        """Whether ``expr`` is equal to a rational number."""
        if expr == number:
            return True
        if isinstance(expr, Rational):
            return False
        for relation, other in self.compared.get(expr, ()):
            if relation == Q.eq:
                return bool(other == number)
            if relation == Q.ne:
                if other == number:
                    return False
            elif other.is_extended_real and not COMPARE[relation](number, other):
                return False
        facts, other = self.facts_of(expr), self.facts_of(number)
        if facts.true & other.false or facts.false & other.true:
            return False
        if expr.is_number:
            return expr.equals(number)
        return None

    def _call(self, handler, expr):
        try:
            value = handler(expr, self.assumptions)
        except NotImplementedError:
            return None
        return None if value is None else bool(value)

    def _call_dispatcher(self, pred, args):
        if pred.handler is None:
            return None
        try:
            return pred.handler(*args, assumptions=self.assumptions)
        except NotImplementedError:
            return None

    def _evaluate(self, bit, facts):
        expr = facts.expr
        if facts.is_number is None:
            facts.is_number = expr.is_number
            if facts.is_number:
                for known, value in sign_and_reality(expr):
                    facts.learn(NAMES[known], value)
        if not facts.is_number or (facts.true | facts.false) & bit:
            return
        if bit == INTEGER:
            value = is_integer_number(expr)
        elif bit == EVEN:
            value = is_even_number(expr)
        elif bit == PRIME:
            value = is_prime_number(expr)
        else:
            return
        if value is not None:
            facts.learn(bit, value)

    def prove(self, proposition):
        """Decide a proposition, which may be built from several predicates."""
        if isinstance(proposition, AppliedPredicate):
            pred, args = proposition.function, proposition.arguments
            bit = BITS.get(pred)
            if bit is not None and len(args) == 1:
                return self.ask(bit, self.facts_of(args[0]))
            if pred == Q.is_true and not args[0].is_Symbol:
                return self.prove(args[0])
            if proposition not in self.others:
                self.others[proposition] = None
                if type(pred).eval is Predicate.eval:
                    value = self._call_dispatcher(pred, args)
                else:
                    value = proposition._eval_ask(self.assumptions)
                self.others[proposition] = None if value is None else bool(value)
            return self.others[proposition]
        if isinstance(proposition, (bool, BooleanTrue, BooleanFalse)):
            return bool(proposition)
        if isinstance(proposition, Not):
            value = self.prove(proposition.args[0])
            return None if value is None else not value
        if isinstance(proposition, (And, Or)):
            decisive = isinstance(proposition, Or)
            result = not decisive
            for arg in proposition.args:
                value = self.prove(arg)
                if value is decisive:
                    return decisive
                if value is None:
                    result = None
            return result
        if isinstance(proposition, Implies):
            p, q = proposition.args
            return self.prove(~p | q)
        if isinstance(proposition, Equivalent):
            values = {self.prove(arg) for arg in proposition.args}
            return None if None in values else len(values) == 1
        value = self._call_dispatcher(Q.is_true, (proposition,))
        return None if value is None else bool(value)


def _build(template, args):
    if type(template) is int:
        return args[template]
    if type(template) is tuple:
        return template[0](*[_build(t, args) for t in template[1:]])
    return template


# The steps for a class of expressions

def _steps(cls):
    steps = steps_cache.get(cls)
    if steps is None:
        steps = steps_cache[cls] = _collect_steps(cls)
    return steps


def _collect_steps(cls):
    """
    For each predicate, what to try in order to decide it: the rules and
    handlers of the class and its superclasses, the assumptions system of
    ``expr.is_<name>``, numerical evaluation, and the rules about predicates
    of the same object.
    """
    steps = {bit: [] for bit in BITS.values()}
    declared = 0
    for c in cls.__mro__:
        if c is not object:
            declared |= DECLARED.get(c, 0)
            for bit, rules in RULES.get(c, {}).items():
                steps[bit].extend(rules)
        for pred, bit in BITS.items():
            handler = pred.handler.funcs.get((c,))
            if handler is not None:
                steps[bit].append((HANDLER, handler))
    if issubclass(cls, Expr):
        if not issubclass(cls, Symbol):
            for bit, name in OLD_ASSUMPTIONS:
                if not declared & bit and not issubclass(cls, (Add, Mul, Pow)):
                    steps[bit].append((OLD_ASSUMPTION, name))
        if not issubclass(cls, (Symbol, MatrixExpr) + ATOMIC_NUMBERS):
            for bit in (POSITIVE, NEGATIVE, ZERO, REAL, IMAGINARY, RATIONAL,
                        INTEGER, EVEN, PRIME):
                steps[bit].append((NUMBER,))
    if not issubclass(cls, MatrixExpr):
        for bit, rules in RULES[object].items():
            steps[bit].extend(rules)
    return {bit: tuple(s) for bit, s in steps.items() if s}


# What is known from the start

@cacheit
def _read_assumptions(assumptions):
    """
    The predicates which are assumed to be true and false of each expression,
    and the numbers with which expressions are compared.
    """
    assumed = {}
    compared = {}
    if assumptions is True or assumptions is S.true:
        return assumed, compared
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
    for atom, value in literals:
        if not isinstance(atom, AppliedPredicate):
            continue
        pred, args = atom.function, atom.arguments
        bit = BITS.get(pred)
        if bit is not None and len(args) == 1:
            t, f = (IMPLIED_BY_TRUE if value else IMPLIED_BY_FALSE)[bit]
            true, false = assumed.get(args[0], (0, 0))
            assumed[args[0]] = (true | t, false | f)
        elif isinstance(atom, AppliedBinaryRelation):
            if not value:
                atom = atom.negated
                if not isinstance(atom, AppliedBinaryRelation):
                    continue
            if isinstance(atom.lhs, Number) and atom.reversed != atom:
                atom = atom.reversed
            if isinstance(atom.rhs, Number):
                compared.setdefault(atom.lhs, []).append(
                    (atom.function, atom.rhs))
    for expr, (true, false) in assumed.items():
        # x - 1 is zero, or nonzero
        if isinstance(expr, Add) and (true | false) & ZERO:
            number, rest = expr.as_coeff_Add()
            compared.setdefault(rest, []).append(
                (Q.eq if true & ZERO else Q.ne, -number))
    return assumed, compared


def _symbol_facts(symbol):
    true = false = 0
    for name, value in symbol._assumptions.items():
        bit = NAMES.get(name)
        if bit is not None and value is not None:
            t, f = (IMPLIED_BY_TRUE if value else IMPLIED_BY_FALSE)[bit]
            true |= t
            false |= f
    return true, false


@cacheit
def _number_facts(number):
    if isinstance(number, NaN):
        return COMMUTATIVE, 0
    true = false = 0
    for bit, name in NUMBER_ASSUMPTIONS:
        value = getattr(number, name)
        if value is not None:
            t, f = (IMPLIED_BY_TRUE if value else IMPLIED_BY_FALSE)[bit]
            true |= t
            false |= f
    return true, false


# The prover of the query which is being answered. Handlers get the assumptions
# as an argument and ask again, and those questions are part of the same query.
_current: ContextVar[Prover | None] = ContextVar('prover', default=None)


def prove(proposition, assumptions=True):
    """
    Decide a proposition from the rules, the handlers and the assumptions, as
    ``True``, ``False`` or ``None``.
    """
    prover = _current.get()
    if prover is not None and (prover.assumptions is assumptions
                               or prover.assumptions == assumptions):
        return prover.prove(proposition)
    prover = Prover(assumptions)
    token = _current.set(prover)
    try:
        return prover.prove(proposition)
    finally:
        _current.reset(token)
