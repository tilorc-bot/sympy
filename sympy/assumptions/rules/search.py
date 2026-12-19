"""
Answers queries by backward chaining over compiled rules.

This is the last part of answering a query. ``reading`` gives what is known
from the start, and ``dispatch`` what to try for each class of expressions.

To decide a predicate of an expression, the rules for the class of the
expression are tried. Their premises are predicates of its arguments, or of the
expression itself, which are decided in the same way.

The rules are the tables of ``numbers_generated`` and ``matrices_generated``.
There is no matching or substitution: a premise is the index of an argument and
the predicates which it must have, as the bits of integers.

Numbers and matrices have different predicates. During a query each kind has
its own ``Prover``. The search is the same for both, and the two provers only
ask each other about the few rules which connect a matrix and a number.

What is found out about an expression is kept in its ``Facts`` for as long as
the query lasts, together with what it implies, so nothing is proved twice. A
predicate which is being decided, or could not be, is marked in
``Facts.tried``. This also ends the search when a question leads back to
itself.

``sympy.assumptions.rules.compiler`` explains how rules are written. Handlers
registered to a predicate (``sympy.assumptions.handlers``) are used together
with the rules of the same class, as ``dispatch`` describes.
"""
from __future__ import annotations

from contextvars import ContextVar
from operator import ge, gt, le, lt

from sympy.assumptions.ask import Q
from sympy.assumptions.assume import AppliedPredicate, Predicate
from sympy.assumptions.rules.dispatch import HANDLER, OLD_ASSUMPTION, steps_for
from sympy.assumptions.rules.numbers_generated import (ACROSS, CONSTANTS,
    COUNT, TERMS, WHEN)
from sympy.assumptions.rules.reading import (MATRICES, NUMBERS,
    read_assumptions)
from sympy.core.numbers import Number
from sympy.core.relational import Relational
from sympy.logic.boolalg import (And, BooleanFalse, BooleanTrue, Equivalent,
    Implies, Not, Or)
from sympy.multipledispatch import MDNotImplementedError


COMPARE = {Q.gt: gt, Q.ge: ge, Q.lt: lt, Q.le: le}


class Facts:
    """What is known about an expression: one bit for each predicate."""

    __slots__ = ('expr', 'args', 'steps', 'true', 'false', 'tried')

    def __init__(self, expr, args, steps, true, false):
        self.expr = expr
        self.args = args
        self.steps = steps
        self.true = true
        self.false = false
        self.tried = 0


class Prover:
    """Decides the predicates of one kind, during one query."""

    def __init__(self, kind, query, assumed):
        self.kind = kind
        self.query = query
        self.assumed = assumed
        self.facts = {}

    def facts_of(self, expr):
        """
        The facts of an expression. The first time, these are what the kind
        reads of it and the steps which ``dispatch`` gives for its class.
        """
        facts = self.facts.get(expr)
        if facts is None:
            kind = self.kind
            args, rules_of, t, f = kind.read(expr)
            true, false = self.assumed.get(expr, (0, 0))
            # The assumptions of the query take precedence.
            facts = self.facts[expr] = Facts(
                expr, args, steps_for(kind, type(expr), rules_of),
                true | t & ~false, false | f & ~true)
        return facts

    def learn(self, facts, bit, value):
        true, false = self.kind.implied(bit, value)
        facts.true |= true
        facts.false |= false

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
            for true, false, value in self.kind.deduced.get(bit, ()):
                if facts.true & true == true and facts.false & false == false:
                    self.learn(facts, bit, value)
                    return value

        return self._try(facts.steps.get(bit, ()), bit, facts)

    def _try(self, steps, bit, facts):
        """Try the steps in order until the predicate is decided."""
        for step in steps:
            kind = step[0]
            if kind == WHEN:
                _, premises, equalities, conclusion = step
                if ((not premises or self._hold(premises, facts))
                        and (not equalities
                             or self._equalities_hold(equalities, facts))):
                    facts.true |= conclusion[0]
                    facts.false |= conclusion[1]
            elif kind == COUNT:
                self._count(step, facts)
            elif kind == HANDLER:
                try:
                    value = step[1](facts.expr,
                                    assumptions=self.query.assumptions)
                except MDNotImplementedError:
                    self._try(step[2], bit, facts)
                    value = None
                except NotImplementedError:
                    value = None
                if value is not None:
                    self.learn(facts, bit, value)
            elif kind == OLD_ASSUMPTION:
                value = getattr(facts.expr, step[1])
                if value is not None:
                    self.learn(facts, bit, value)
            elif kind == ACROSS:
                _, premises, _, conclusion, across = step
                other = self.query.other(self.kind)
                if (other._hold_for(across, facts.args)
                        and self._hold(premises, facts)):
                    facts.true |= conclusion[0]
                    facts.false |= conclusion[1]
            # Also if the rule does not apply, since trying its premises can
            # have decided the predicate.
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

    def _hold_for(self, premises, args):
        """Like ``_hold``, for arguments of an expression of the other kind."""
        return all(self._has(self.facts_of(args[index]), prop)
                   for index, *prop in premises)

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
        return all(
            self.query.equals(facts.args[index] if index >= 0 else facts.expr,
                              CONSTANTS[constant]) is value
            for index, constant, value in equalities)


class Query:
    """Decides propositions under fixed assumptions."""

    def __init__(self, assumptions):
        self.assumptions = assumptions
        assumed = read_assumptions(assumptions)
        (self.assumed_numbers, self.assumed_matrices, self.compared,
         assumed_others) = assumed
        self._numbers = None
        self._matrices = None
        self.others = dict(assumed_others)

    @property
    def numbers(self):
        if self._numbers is None:
            self._numbers = Prover(NUMBERS, self, self.assumed_numbers)
        return self._numbers

    @property
    def matrices(self):
        if self._matrices is None:
            self._matrices = Prover(MATRICES, self, self.assumed_matrices)
        return self._matrices

    def other(self, kind):
        """The prover of the other kind."""
        return self.matrices if kind is NUMBERS else self.numbers

    def decide(self, pred, args):
        """Decide a predicate of the arguments."""
        if len(args) == 1:
            bit = NUMBERS.bits.get(pred)
            if bit is not None:
                return self.numbers.ask(bit, self.numbers.facts_of(args[0]))
            bit = MATRICES.bits.get(pred)
            if bit is not None:
                return self.matrices.ask(bit, self.matrices.facts_of(args[0]))
            if pred == Q.is_true and not args[0].is_Symbol:
                value = self.others.get(Q.is_true(args[0]))
                return self.prove(args[0]) if value is None else value
        proposition = pred(*args)
        if proposition not in self.others:
            self.others[proposition] = None
            if type(pred).eval is Predicate.eval:
                value = self._call_dispatcher(pred, args)
            else:
                value = proposition._eval_ask(self.assumptions)
            self.others[proposition] = None if value is None else bool(value)
        return self.others[proposition]

    def equals(self, expr, number):
        """
        Whether ``expr`` is equal to a rational number. A number is not
        evaluated, since evaluating one such as a divergent sum raises.
        """
        if isinstance(expr, Number):
            return (expr - number).is_zero
        for relation, other in self.compared.get(expr, ()):
            if relation == Q.eq:
                return (other - number).is_zero
            if relation == Q.ne:
                if (other - number).is_zero:
                    return False
            elif relation not in COMPARE:
                continue
            elif other.is_extended_real and not COMPARE[relation](number, other):
                return False
        numbers = self.numbers
        facts, other = numbers.facts_of(expr), numbers.facts_of(number)
        if facts.true & other.false or facts.false & other.true:
            return False
        if expr.is_number:
            return (expr - number).is_zero
        return None

    def prove(self, proposition):
        """Decide a proposition, which may be built from several predicates."""
        if isinstance(proposition, AppliedPredicate):
            return self.decide(proposition.function, proposition.arguments)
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
        if isinstance(proposition, Relational):
            # Q.is_true makes a Q.eq, Q.lt and so on of it.
            return self.prove(Q.is_true(proposition))
        value = self._call_dispatcher(Q.is_true, (proposition,))
        return None if value is None else bool(value)

    def _call_dispatcher(self, pred, args):
        if pred.handler is None:
            return None
        try:
            return pred.handler(*args, assumptions=self.assumptions)
        except NotImplementedError:
            return None


def _build(template, args):
    if type(template) is int:
        return args[template]
    if type(template) is tuple:
        return template[0](*[_build(t, args) for t in template[1:]])
    return template


# The query which is being answered. Handlers get the assumptions as an argument
# and ask again, and those questions are part of the same query.
_current: ContextVar[Query | None] = ContextVar('query', default=None)


def _in_query(assumptions, method, *args):
    query = _current.get()
    if query is not None and (query.assumptions is assumptions
                              or query.assumptions == assumptions):
        return getattr(query, method)(*args)
    query = Query(assumptions)
    token = _current.set(query)
    try:
        return getattr(query, method)(*args)
    finally:
        _current.reset(token)


def prove(proposition, assumptions=True):
    """
    Decide a proposition from the rules, the handlers and the assumptions, as
    ``True``, ``False`` or ``None``.
    """
    return _in_query(assumptions, 'prove', proposition)


def decide(pred, args, assumptions=True):
    """Like ``prove``, for ``pred(*args)``."""
    return _in_query(assumptions, 'decide', pred, args)
