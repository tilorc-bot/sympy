"""
Answers queries by backward chaining over compiled rules.

To decide a predicate of an expression, the rules for the class of the
expression are tried. Their premises are predicates of its arguments, or of the
expression itself, which are decided in the same way.

The rules are the tables of ``number_rules_generated`` and
``matrix_rules_generated``. There is no matching or substitution: a premise is
the index of an argument and the predicates which it must have, as the bits of
integers.

Numbers and matrices have different predicates. Each kind has its own tables,
``NUMBERS`` and ``MATRICES``, and during a query its own ``Prover``. The search
is the same for both, and the two provers only ask each other about the few
rules which connect a matrix and a number.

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
from sympy.assumptions.number_rules_generated import (ACROSS, COMMUTATIVE,
    CONSTANTS, COUNT, TERMS, WHEN, ZERO)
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
HANDLER, OLD_ASSUMPTION = 3, 4

COMPARE = {Q.gt: gt, Q.ge: ge, Q.lt: lt, Q.le: le}

# Matrices without a shape
SHAPELESS = (GenericIdentity, GenericZeroMatrix)

# Other subclasses of Symbol can define their own properties.
PLAIN_SYMBOLS = (Symbol, Dummy, Wild)

ATOMIC_NUMBERS = (Number, NumberSymbol, ImaginaryUnit, ComplexInfinity)

# The predicates which are known of a number such as 3 or pi.
NUMBER_ASSUMPTIONS = (
    'positive', 'negative', 'zero', 'real', 'imaginary', 'complex',
    'algebraic', 'transcendental', 'integer', 'rational', 'irrational',
    'even', 'odd', 'finite', 'infinite', 'extended_real',
    'extended_positive', 'extended_negative', 'commutative')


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


class Kind:
    """
    Numbers, or matrices: the tables of the predicates of the kind, and what
    to try in order to decide them for the expressions of a class.

    Parameters
    ==========

    tables : module
        The generated tables of the predicates.

    rules : dict
        For each class, the steps from its rules for each predicate.

    general : type
        The class of what holds for any expression of the kind. Its
        superclasses are of another kind.

    read : function
        Gives the arguments of an expression, the class whose rules it has
        if they are not those of its own class, and the predicates which are
        true and which are false of it from the start.

    not_for : type, optional
        Expressions for which the rules of ``general`` are not used.

    old_assumptions : tuple of str, optional
        The predicates of an expression which are looked up as
        ``expr.is_<name>`` if no class below ``Expr`` has a handler or rules
        for them.

    passed_on : dict, optional
        The predicates of some classes which are decided as for a class
        without rules and then by the rules of the class.
    """

    def __init__(self, tables, rules, general, read, not_for=(),
                 old_assumptions=(), passed_on=None):
        self.bits = {pred: 1 << i for i, pred in enumerate(tables.PREDICATES)}
        self.names = {pred.name: bit for pred, bit in self.bits.items()}
        self.implied_by_true = tables.IMPLIED_BY_TRUE
        self.implied_by_false = tables.IMPLIED_BY_FALSE
        self.deduced = tables.DEDUCED
        self.rules = rules
        self.general = general
        self.read = read
        self.not_for = not_for
        self.old_assumptions = old_assumptions
        self.passed_on = passed_on or {}

    def implied(self, bit, value):
        """What follows from the predicate being true, or false."""
        return (self.implied_by_true if value else self.implied_by_false)[bit]

    def steps_for(self, expr_class, rules_of=None):
        """
        For each predicate, what to try in order to decide it for expressions
        of the class. The rules of ``rules_of``, if it is given, take the
        place of those of the class itself.
        """
        by_kind = steps_cache.get(expr_class)
        if by_kind is None:
            by_kind = steps_cache[expr_class] = {}
        steps = by_kind.get((self, rules_of))
        if steps is None:
            steps = {}
            for pred, bit in self.bits.items():
                found = (self.specific_steps(pred, bit, expr_class,
                                             rules_of or expr_class)
                         + self.general_steps(pred, bit, expr_class))
                if found:
                    steps[bit] = tuple(found)
            by_kind[self, rules_of] = steps
        return steps

    def specific_steps(self, pred, bit, expr_class, rules_of, start=0,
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
                       if issubclass(expr_class, c) and c is not self.general
                       and c not in declined), None)

        def handler(c):
            passed_to = self.specific_steps(pred, bit, expr_class, rules_of, i,
                                            declined + (c,))
            return (HANDLER, pred.handler.funcs[c,], tuple(passed_to))

        steps = []
        i = start
        for c in expr_class.__mro__[start:]:
            if c is self.general or (chosen is not None
                                     and not issubclass(c, chosen)):
                break
            i += 1
            if c is Expr and c is not chosen:
                steps += self.old_assumption(expr_class, pred)
            rules = self.class_rules(c, bit, expr_class, rules_of)
            if c is chosen:
                return steps + [handler(c)] + rules
            if rules and pred.name in self.passed_on.get(c, ()):
                return steps + self.specific_steps(
                    pred, bit, expr_class, rules_of, i, declined) + rules
            if rules:
                return steps + rules
        if chosen is not None:
            steps.append(handler(chosen))
        return steps

    def class_rules(self, c, bit, expr_class, rules_of):
        """
        The rules of the class ``c`` for expressions of ``expr_class``. A
        matrix without a shape has no arguments. Of the rules of its
        superclass, only those about the matrix itself apply to it.
        """
        rules = list(self.rules.get(rules_of if c is expr_class else c, {})
                     .get(bit, ()))
        if issubclass(expr_class, SHAPELESS):
            return [rule for rule in rules if rule[0] == WHEN
                    and all(p[0] == -1 for p in rule[1] + rule[2])]
        return rules

    def general_steps(self, pred, bit, expr_class):
        """What holds for any expression of the kind, last."""
        if (not issubclass(expr_class, self.general)
                or issubclass(expr_class, self.not_for)):
            return []
        handler = pred.handler.funcs.get((self.general,))
        steps = [] if handler is None else [(HANDLER, handler, ())]
        return steps + list(self.rules.get(self.general, {}).get(bit, ()))

    def old_assumption(self, expr_class, pred):
        """
        The lookup of ``expr.is_<name>``. That of a plain symbol is already in
        its facts, and a subclass of Symbol can say more of itself in
        is_<name> than its assumptions.
        """
        name = pred.name
        if ((name in self.old_assumptions or issubclass(expr_class, Symbol))
                and expr_class not in PLAIN_SYMBOLS
                and hasattr(expr_class, 'is_' + name)):
            return [(OLD_ASSUMPTION, 'is_' + name)]
        return []


def _read_number(expr):
    cls = type(expr)
    if issubclass(cls, Symbol):
        return expr.args, None, *_symbol_facts(expr)
    if issubclass(cls, ATOMIC_NUMBERS):
        return expr.args, None, *_number_facts(expr)
    if cls is Pow and isinstance(expr.args[0], Exp1):
        return expr.args[1:], exp, 0, 0
    return expr.args, None, 0, 0


def _read_matrix(expr):
    """
    A product of matrices with a number, such as ``2*A*B``, has the
    arguments ``2`` and ``A*B``, and the rules for ``Mul`` instead of
    those for ``MatMul``.
    """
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


def _symbol_facts(symbol):
    true = false = 0
    for name, value in list(symbol._assumptions.items()):
        bit = NUMBERS.names.get(name)
        if bit is not None and value is not None:
            t, f = NUMBERS.implied(bit, value)
            true |= t
            false |= f
    return true, false


@cacheit
def _number_facts(number):
    if isinstance(number, NaN):
        return COMMUTATIVE, 0
    true = false = 0
    for name in NUMBER_ASSUMPTIONS:
        value = getattr(number, 'is_' + name)
        if value is not None:
            t, f = NUMBERS.implied(NUMBERS.names[name], value)
            true |= t
            false |= f
    return true, false


# The rules about predicates of the same object, which are those of
# ``object``, are not used for a matrix.
NUMBERS = Kind(
    number_tables, {**number_tables.RULES, **matrix_tables.SCALAR_RULES},
    general=object, read=_read_number, not_for=MatrixExpr,
    old_assumptions=(
        'positive', 'negative', 'zero', 'nonzero', 'nonnegative',
        'nonpositive', 'real', 'imaginary', 'complex', 'integer', 'rational',
        'irrational', 'transcendental', 'even', 'odd', 'prime', 'composite'),
    # is_<name> and the handler of Basic decide more of these than the rules,
    # and is_<name> is cached between queries.
    passed_on={
        Add: ('zero', 'nonnegative', 'nonpositive', 'odd'),
        Mul: ('odd',),
        Pow: ('zero', 'odd', 'transcendental'),
        acot: ('negative',),
        exp: ('negative',),
    })

MATRICES = Kind(matrix_tables, matrix_tables.RULES, general=MatrixExpr,
                read=_read_matrix)


class Prover:
    """Decides the predicates of one kind, during one query."""

    def __init__(self, kind, query, assumed):
        self.kind = kind
        self.query = query
        self.assumed = assumed
        self.facts = {}

    def facts_of(self, expr):
        facts = self.facts.get(expr)
        if facts is None:
            kind = self.kind
            args, rules_of, t, f = kind.read(expr)
            true, false = self.assumed.get(expr, (0, 0))
            # The assumptions of the query take precedence.
            facts = self.facts[expr] = Facts(
                expr, args, kind.steps_for(type(expr), rules_of),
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
        assumed = _read_assumptions(assumptions)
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
