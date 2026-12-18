"""
Answers queries by backward chaining over compiled rules.

To decide a predicate of an expression, the rules for the class of the
expression are tried. Their premises are predicates of its arguments, or of the
expression itself, which are decided in the same way.

The rules are the tables of ``number_rules_generated`` and
``matrix_rules_generated``. There is no matching or substitution: a premise is
the index of an argument and the predicates which it must have, as the bits of
integers.

Numbers and matrices have different predicates, and each kind has its own
prover, ``NumberProver`` and ``MatrixProver``. They share the search, which is
in ``Prover``, and only ask each other about the few rules which connect a
matrix and a number.

What is found out about an expression is kept in its ``Facts`` for as long as
the query lasts, together with what it implies, so nothing is proved twice. A
predicate which is being decided, or could not be, is marked in
``Facts.tried``. This also ends the search when a question leads back to
itself.

``sympy.assumptions.rule_compiler`` explains how rules are written. Handlers
registered to a predicate (``sympy.assumptions.handlers``) are used together
with the rules of the same class. As with multiple dispatch, only the handler
and the rules of the most specific class which has either are used, or those
of the next class if the handler raises ``MDNotImplementedError``, followed
by what holds for any number, or any matrix.
"""
from __future__ import annotations

from contextvars import ContextVar
from operator import ge, gt, le, lt

from sympy.assumptions import matrix_rules_generated as matrix_tables
from sympy.assumptions import number_rules_generated as number_tables
from sympy.assumptions.ask import Q
from sympy.assumptions.assume import AppliedPredicate, Predicate, steps_cache
from sympy.assumptions.cnf import CNF
from sympy.assumptions.matrix_rules_generated import SQUARE
from sympy.assumptions.number_rules_generated import (ACROSS, COMMUTATIVE,
    CONSTANTS, COUNT, INTEGER, TERMS, WHEN, ZERO)
from sympy.assumptions.relation.binrel import AppliedBinaryRelation
from sympy.core.add import Add
from sympy.core.cache import cacheit
from sympy.core.expr import Expr
from sympy.core.mul import Mul
from sympy.core.numbers import (ComplexInfinity, Exp1, ImaginaryUnit, NaN,
    Number, NumberSymbol)
from sympy.core.power import Pow
from sympy.core.singleton import S
from sympy.core.relational import Relational
from sympy.core.symbol import Dummy, Symbol, Wild
from sympy.functions.elementary.exponential import exp
from sympy.functions.elementary.trigonometric import acot
from sympy.logic.boolalg import (And, BooleanFalse, BooleanTrue, Equivalent,
    Implies, Not, Or)
from sympy.matrices.expressions.matexpr import MatrixExpr
from sympy.matrices.expressions.matmul import MatMul
from sympy.matrices.expressions.special import GenericIdentity, GenericZeroMatrix
from sympy.multipledispatch import MDNotImplementedError


# Kinds of steps which are not in the generated tables
HANDLER, OLD_ASSUMPTION, SHAPE = 3, 4, 5

COMPARE = {Q.gt: gt, Q.ge: ge, Q.lt: lt, Q.le: le}

# Matrices without a shape
SHAPELESS = (GenericIdentity, GenericZeroMatrix)

# Other subclasses of Symbol can define their own properties.
PLAIN_SYMBOLS = (Symbol, Dummy, Wild)

ATOMIC_NUMBERS = (Number, NumberSymbol, ImaginaryUnit, ComplexInfinity)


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
    """
    Decides the predicates of one kind, during one query.

    Subclasses have the tables of their kind as class attributes.
    """

    #: The class of what holds for any expression of the kind. Its
    #: superclasses are of another kind.
    general: type
    #: The predicates of some classes which are decided as for a class
    #: without rules and then by the rules of the class.
    passed_on: dict[type, tuple[str, ...]] = {}

    def __init__(self, query, assumed):
        self.query = query
        self.assumed = assumed
        self.facts = {}

    def facts_of(self, expr):
        facts = self.facts.get(expr)
        if facts is None:
            facts = self.facts[expr] = self.new_facts(expr)
        return facts

    @classmethod
    def implied(cls, bit, value):
        """What follows from the predicate being true, or false."""
        return (cls.implied_by_true if value else cls.implied_by_false)[bit]

    def learn(self, facts, bit, value):
        true, false = self.implied(bit, value)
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
            for true, false, value in self.deduced.get(bit, ()):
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
                if (self.other()._hold_for(across, facts.args)
                        and self._hold(premises, facts)):
                    facts.true |= conclusion[0]
                    facts.false |= conclusion[1]
            else:
                self.evaluate(bit, facts)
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
        return all(self._equals(facts.args[index] if index >= 0 else facts.expr,
                                CONSTANTS[constant]) is value
                   for index, constant, value in equalities)

    @classmethod
    def steps_for(cls, expr_class, rules_of=None):
        """
        For each predicate, what to try in order to decide it for expressions
        of the class. The rules of ``rules_of``, if it is given, take the
        place of those of the class itself.
        """
        by_prover = steps_cache.get(expr_class)
        if by_prover is None:
            by_prover = steps_cache[expr_class] = {}
        steps = by_prover.get((cls, rules_of))
        if steps is None:
            steps = {}
            for pred, bit in cls.bits.items():
                found = (cls.specific_steps(pred, bit, expr_class,
                                            rules_of or expr_class)
                         + cls.general_steps(pred, bit, expr_class))
                if found:
                    steps[bit] = tuple(found)
            by_prover[cls, rules_of] = steps
        return steps

    @classmethod
    def specific_steps(cls, pred, bit, expr_class, rules_of, start=0,
                       declined=()):
        """
        The handler and the rules of the most specific class which has either
        for the predicate, with the rules of ``rules_of`` for the class itself.
        The handler is the one which the dispatcher of the predicate chooses.
        Above ``Expr`` there are no rules, and ``expr.is_<name>`` is looked up
        before the handler.

        If the handler raises ``MDNotImplementedError``, what the next class
        would have had is tried: the classes from ``start`` in the MRO,
        without the handlers of the classes in ``declined``. For the
        predicates in ``passed_on``, that comes before the rules of the class.
        """
        chosen = next((c for c, in pred.handler.ordering
                       if issubclass(expr_class, c) and c is not cls.general
                       and c not in declined), None)

        def handler(c):
            passed_to = cls.specific_steps(pred, bit, expr_class, rules_of, i,
                                           declined + (c,))
            return (HANDLER, pred.handler.funcs[c,], tuple(passed_to))

        steps = []
        i = start
        for c in expr_class.__mro__[start:]:
            if c is cls.general or (chosen is not None
                                    and not issubclass(c, chosen)):
                break
            i += 1
            if c is Expr and c is not chosen:
                steps += cls.old_assumption(expr_class, pred)
            rules = cls.class_rules(c, bit, expr_class, rules_of)
            if c is chosen:
                return steps + [handler(c)] + rules
            if rules and pred.name in cls.passed_on.get(c, ()):
                return steps + cls.specific_steps(
                    pred, bit, expr_class, rules_of, i, declined) + rules
            if rules:
                return steps + rules
        if chosen is not None:
            steps.append(handler(chosen))
        return steps

    @classmethod
    def class_rules(cls, c, bit, expr_class, rules_of):
        """The rules of the class ``c`` for expressions of ``expr_class``."""
        return list(cls.rules.get(rules_of if c is expr_class else c, {})
                    .get(bit, ()))

    @classmethod
    def general_steps(cls, pred, bit, expr_class):
        """What holds for any expression of the kind, last."""
        handler = pred.handler.funcs.get((cls.general,))
        steps = [] if handler is None else [(HANDLER, handler, ())]
        return steps + list(cls.rules.get(cls.general, {}).get(bit, ()))

    @classmethod
    def old_assumption(cls, expr_class, pred):
        return []


class NumberProver(Prover):
    """Decides predicates of numbers, such as ``Q.positive``."""

    bits = {pred: 1 << i for i, pred in enumerate(number_tables.PREDICATES)}
    names = {pred.name: bit for pred, bit in bits.items()}
    implied_by_true = number_tables.IMPLIED_BY_TRUE
    implied_by_false = number_tables.IMPLIED_BY_FALSE
    deduced = number_tables.DEDUCED
    rules = {**number_tables.RULES, **matrix_tables.SCALAR_RULES}
    general = object

    # The predicates of an expression which are looked up as
    # ``expr.is_<name>`` if no class below Expr has a handler or rules for
    # them.
    old_assumptions = (
        'positive', 'negative', 'zero', 'nonzero', 'nonnegative',
        'nonpositive', 'real', 'imaginary', 'complex', 'integer', 'rational',
        'irrational', 'transcendental', 'even', 'odd', 'prime', 'composite')

    # Those which have rules for these classes, but are first decided as
    # for a class without rules, by is_<name> and the handler of Basic. These
    # decide more of them than the rules, and is_<name> is cached between
    # queries.
    passed_on = {
        Add: ('zero', 'nonnegative', 'nonpositive', 'odd'),
        Mul: ('odd',),
        Pow: ('zero', 'odd', 'transcendental'),
        acot: ('negative',),
        exp: ('negative',),
    }

    # Those which are known of a number such as 3 or pi.
    number_assumptions = (
        'positive', 'negative', 'zero', 'real', 'imaginary', 'complex',
        'algebraic', 'transcendental', 'integer', 'rational', 'irrational',
        'even', 'odd', 'finite', 'infinite', 'extended_real',
        'extended_positive', 'extended_negative', 'commutative')

    def other(self):
        return self.query.matrices

    def new_facts(self, expr):
        true, false = self.assumed.get(expr, (0, 0))
        cls = type(expr)
        if issubclass(cls, Symbol):
            t, f = _symbol_facts(expr)
        elif issubclass(cls, ATOMIC_NUMBERS):
            t, f = _number_facts(expr)
        elif cls is Pow and isinstance(expr.args[0], Exp1):
            return Facts(expr, expr.args[1:], self.steps_for(Pow, exp), true,
                         false)
        else:
            return Facts(expr, expr.args, self.steps_for(cls), true, false)
        # The assumptions of the query take precedence.
        return Facts(expr, expr.args, self.steps_for(cls),
                     true | t & ~false, false | f & ~true)

    @classmethod
    def general_steps(cls, pred, bit, expr_class):
        """
        Last come the rules about predicates of the same object, which are
        not used for a matrix.
        """
        if issubclass(expr_class, MatrixExpr):
            return []
        return super().general_steps(pred, bit, expr_class)

    @classmethod
    def old_assumption(cls, expr_class, pred):
        """
        The lookup of ``expr.is_<name>``. That of a plain symbol is already in
        its facts, and a subclass of Symbol can say more of itself in
        is_<name> than its assumptions.
        """
        name = pred.name
        if ((name in cls.old_assumptions or issubclass(expr_class, Symbol))
                and expr_class not in PLAIN_SYMBOLS
                and hasattr(expr_class, 'is_' + name)):
            return [(OLD_ASSUMPTION, 'is_' + name)]
        return []

    def _equals(self, expr, number):
        """
        Whether ``expr`` is equal to a rational number. Another number is
        only evaluated if it is known to be an integer, since evaluating a
        number such as a divergent sum raises.
        """
        if isinstance(expr, Number):
            return (expr - number).is_zero
        for relation, other in self.query.compared.get(expr, ()):
            if relation == Q.eq:
                return (other - number).is_zero
            if relation == Q.ne:
                if (other - number).is_zero:
                    return False
            elif relation not in COMPARE:
                continue
            elif other.is_extended_real and not COMPARE[relation](number, other):
                return False
        facts, other = self.facts_of(expr), self.facts_of(number)
        if facts.true & other.false or facts.false & other.true:
            return False
        if expr.is_number and facts.true & INTEGER:
            return expr.equals(number)
        return None


class MatrixProver(Prover):
    """Decides predicates of matrices, such as ``Q.invertible``."""

    bits = {pred: 1 << i for i, pred in enumerate(matrix_tables.PREDICATES)}
    implied_by_true = matrix_tables.IMPLIED_BY_TRUE
    implied_by_false = matrix_tables.IMPLIED_BY_FALSE
    deduced = matrix_tables.DEDUCED
    rules = matrix_tables.RULES
    general = MatrixExpr

    def other(self):
        return self.query.numbers

    def new_facts(self, expr):
        """
        A product of matrices with a number, such as ``2*A*B``, has the
        arguments ``2`` and ``A*B``, and the rules for ``Mul`` instead of
        those for ``MatMul``.
        """
        true, false = self.assumed.get(expr, (0, 0))
        cls = type(expr)
        args = expr.args
        if issubclass(cls, MatMul):
            matrices = tuple([a for a in args if a.is_Matrix])
            if len(matrices) < len(args):
                coeff = Mul(*[a for a in args if not a.is_Matrix])
                if coeff is not S.One:
                    product = (matrices[0] if len(matrices) == 1
                               else MatMul(*matrices))
                    return Facts(expr, (coeff, product),
                                 self.steps_for(cls, Mul), true, false)
            args = matrices
        return Facts(expr, args, self.steps_for(cls), true, false)

    @classmethod
    def class_rules(cls, c, bit, expr_class, rules_of):
        """
        A matrix without a shape has no arguments. Of the rules of its
        superclass, only those about the matrix itself apply to it.
        """
        rules = super().class_rules(c, bit, expr_class, rules_of)
        if issubclass(expr_class, SHAPELESS):
            return [rule for rule in rules if rule[0] == WHEN
                    and all(p[0] == -1 for p in rule[1] + rule[2])]
        return rules

    @classmethod
    def general_steps(cls, pred, bit, expr_class):
        """Whether a matrix expression is square is seen from its shape."""
        if not issubclass(expr_class, MatrixExpr):
            return []
        steps = super().general_steps(pred, bit, expr_class)
        if bit == SQUARE and not issubclass(expr_class, SHAPELESS):
            steps.append((SHAPE,))
        return steps

    def evaluate(self, bit, facts):
        rows, cols = facts.expr.shape
        self.learn(facts, SQUARE,
                   rows == cols or S(rows - cols).expand().is_zero is True)


class Query:
    """Decides propositions under fixed assumptions."""

    def __init__(self, assumptions):
        self.assumptions = assumptions
        assumed = _read_assumptions(assumptions)
        (self.assumed_numbers, self.assumed_matrices, self.compared,
         assumed_others) = assumed
        self._numbers = None
        self._matrices = None
        self.others = dict(assumed_others)

    @property
    def numbers(self):
        if self._numbers is None:
            self._numbers = NumberProver(self, self.assumed_numbers)
        return self._numbers

    @property
    def matrices(self):
        if self._matrices is None:
            self._matrices = MatrixProver(self, self.assumed_matrices)
        return self._matrices

    def decide(self, pred, args):
        """Decide a predicate of the arguments."""
        if len(args) == 1:
            bit = NumberProver.bits.get(pred)
            if bit is not None:
                return self.numbers.ask(bit, self.numbers.facts_of(args[0]))
            bit = MatrixProver.bits.get(pred)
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


# What is known from the start

@cacheit
def _read_assumptions(assumptions):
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
        if len(args) == 1 and (pred in NumberProver.bits
                               or pred in MatrixProver.bits):
            for prover, assumed in ((NumberProver, numbers), (MatrixProver, matrices)):
                bit = prover.bits.get(pred)
                if bit is not None:
                    t, f = prover.implied(bit, value)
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
               and atom.function in NumberProver.bits
               and atom.arguments == atoms[0].arguments for atom in atoms):
        return
    true = false = ~0
    for literal in clause:
        t, f = NumberProver.implied(
            NumberProver.bits[literal.lit.function], not literal.is_Not)
        true &= t
        false &= f
    expr, = atoms[0].arguments
    t, f = numbers.get(expr, (0, 0))
    numbers[expr] = (t | true, f | false)


def _symbol_facts(symbol):
    true = false = 0
    for name, value in list(symbol._assumptions.items()):
        bit = NumberProver.names.get(name)
        if bit is not None and value is not None:
            t, f = NumberProver.implied(bit, value)
            true |= t
            false |= f
    return true, false


@cacheit
def _number_facts(number):
    if isinstance(number, NaN):
        return COMMUTATIVE, 0
    true = false = 0
    for name in NumberProver.number_assumptions:
        value = getattr(number, 'is_' + name)
        if value is not None:
            t, f = NumberProver.implied(NumberProver.names[name], value)
            true |= t
            false |= f
    return true, false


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
