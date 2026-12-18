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
with the rules of the same class.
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
    CONSTANTS, COUNT, INTEGER, PRIME, TERMS, WHEN, ZERO)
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
from sympy.logic.boolalg import (And, BooleanFalse, BooleanTrue, Equivalent,
    Implies, Not, Or)
from sympy.matrices.expressions.matexpr import MatrixExpr
from sympy.matrices.expressions.matmul import MatMul
from sympy.matrices.expressions.special import GenericIdentity, GenericZeroMatrix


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

    #: Classes whose rules are not used for their subclasses.
    not_inherited: tuple[type, ...] = ()
    #: The number of arguments of the patterns of each class with rules,
    #: unless it can have any number of them.
    arity: dict[type, int] = {}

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

        for step in facts.steps.get(bit, ()):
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
                value = self._call(step[1], facts.expr)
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

    def _call(self, handler, expr):
        try:
            value = handler(expr, assumptions=self.query.assumptions)
        except NotImplementedError:
            return None
        return None if value is None else bool(value)

    @classmethod
    def steps_for(cls, expr_class, rules_of=None, nargs=None):
        """
        For each predicate, what to try in order to decide it for expressions
        of the class. The rules of ``rules_of``, if it is given, take the
        place of those of the class itself.

        If ``nargs`` is given, the rules of a class whose patterns have
        another number of arguments, such as those for ``log(x)`` when the
        expression is ``log(x, b)``, are left out.
        """
        by_prover = steps_cache.get(expr_class)
        if by_prover is None:
            by_prover = steps_cache[expr_class] = {}
        steps = by_prover.get((cls, rules_of, nargs))
        if steps is None:
            classes = (rules_of or expr_class,) + expr_class.__mro__[1:]
            if nargs is not None and all(
                    cls.arity.get(c, nargs) == nargs for c in classes):
                steps = cls.steps_for(expr_class, rules_of)
            else:
                steps = {bit: [] for bit in cls.bits.values()}
                cls.collect_steps(
                    expr_class, steps, rules_of or expr_class, nargs)
                steps = {bit: tuple(s) for bit, s in steps.items() if s}
            by_prover[cls, rules_of, nargs] = steps
        return steps

    @classmethod
    def collect_steps(cls, expr_class, steps, rules_of, nargs=None):
        """
        Add the handlers and rules of the class and its superclasses to
        ``steps``, with the rules of ``rules_of`` for the class itself. For
        ``Expr`` and what is above it there are only handlers, which are used
        if there is none for a more specific class.
        """
        specific = handled = 0
        # Virtual superclasses, such as abstract base classes, come after the
        # classes which are their subclasses.
        virtual = []
        for pred, bit in cls.bits.items():
            for types, handler in pred.handler.funcs.items():
                if (len(types) == 1 and types[0] not in expr_class.__mro__
                        and issubclass(expr_class, types[0])):
                    virtual.append((types[0], bit, handler))
        for c in expr_class.__mro__:
            general = issubclass(Expr, c)
            for v in virtual[:]:
                if not issubclass(c, v[0]):
                    steps[v[1]].append((HANDLER, v[2]))
                    handled |= v[1]
                    virtual.remove(v)
            if c is Expr:
                cls.add_old_assumptions(expr_class, steps, specific)
            elif c in (Add, Mul, Pow):
                cls.add_compound_old_assumptions(c, steps)
            found = 0
            for pred, bit in cls.bits.items():
                handler = pred.handler.funcs.get((c,))
                if handler is not None and not (general and handled & bit):
                    steps[bit].append((HANDLER, handler))
                    found |= bit
            if not general:
                handled |= found
                specific |= found
                rules_class = rules_of if c is expr_class else c
                if c not in cls.not_inherited and (
                        nargs is None
                        or cls.arity.get(rules_class, nargs) == nargs):
                    specific |= cls.declared.get(rules_class, 0)
                    for bit, rules in cls.rules.get(rules_class, {}).items():
                        steps[bit].extend(rules)
        for _, bit, handler in virtual:
            steps[bit].append((HANDLER, handler))

    @classmethod
    def add_old_assumptions(cls, expr_class, steps, specific):
        pass

    @classmethod
    def add_compound_old_assumptions(cls, compound, steps):
        pass


class NumberProver(Prover):
    """Decides predicates of numbers, such as ``Q.positive``."""

    bits = {pred: 1 << i for i, pred in enumerate(number_tables.PREDICATES)}
    names = {pred.name: bit for pred, bit in bits.items()}
    implied_by_true = number_tables.IMPLIED_BY_TRUE
    implied_by_false = number_tables.IMPLIED_BY_FALSE
    deduced = number_tables.DEDUCED
    declared = {**number_tables.DECLARED, **matrix_tables.SCALAR_DECLARED}
    rules = {**number_tables.RULES, **matrix_tables.SCALAR_RULES}
    arity = {**number_tables.ARITY, **matrix_tables.SCALAR_ARITY}

    # The predicates of an expression which are looked up as
    # ``expr.is_<name>`` if there is no rule for its class.
    old_assumptions = (
        'positive', 'negative', 'zero', 'nonzero', 'nonnegative',
        'nonpositive', 'real', 'imaginary', 'complex', 'integer', 'rational',
        'irrational', 'transcendental', 'even', 'odd', 'prime', 'composite')

    # Those which are looked up for a sum, product or power before the
    # handlers and rules of Add, Mul and Pow. The value is cached on the
    # expression. Whether a product is zero is decided from its factors.
    compound_old_assumptions = (
        'zero', 'nonnegative', 'nonpositive', 'irrational', 'transcendental',
        'odd', 'composite')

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
            return Facts(expr, expr.args,
                         self.steps_for(cls, None, len(expr.args)), true, false)
        # The assumptions of the query take precedence.
        return Facts(expr, expr.args, self.steps_for(cls),
                     true | t & ~false, false | f & ~true)

    @classmethod
    def collect_steps(cls, expr_class, steps, rules_of, nargs=None):
        """
        Last come the rules about predicates of the same object.
        """
        super().collect_steps(expr_class, steps, rules_of, nargs)
        if not issubclass(expr_class, MatrixExpr):
            for bit, rules in cls.rules[object].items():
                steps[bit].extend(rules)

    @classmethod
    def add_compound_old_assumptions(cls, compound, steps):
        """
        For a sum, product or power, some predicates are looked up before
        the handlers and rules of ``Add``, ``Mul`` and ``Pow``, after those of
        a subclass.
        """
        for name in cls.compound_old_assumptions:
            if name != 'zero' or compound is not Mul:
                steps[cls.names[name]].append((OLD_ASSUMPTION, 'is_' + name))

    @classmethod
    def add_old_assumptions(cls, expr_class, steps, specific):
        if issubclass(expr_class, (Add, Mul, Pow)):
            if issubclass(expr_class, Add):
                steps[PRIME].append((OLD_ASSUMPTION, 'is_prime'))
        elif expr_class not in PLAIN_SYMBOLS:
            # A subclass of Symbol can say more of itself than its
            # assumptions, in is_<name>.
            names = (cls.names if issubclass(expr_class, Symbol)
                     else cls.old_assumptions)
            for name in names:
                if (not specific & cls.names[name]
                        and hasattr(expr_class, 'is_' + name)):
                    steps[cls.names[name]].append((OLD_ASSUMPTION, 'is_' + name))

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
    declared = matrix_tables.DECLARED
    rules = matrix_tables.RULES
    arity = matrix_tables.ARITY
    # MatMul is a subclass of Mul, whose rules are for a number times a matrix.
    not_inherited = (Mul,)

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
        return Facts(expr, args, self.steps_for(cls, None, len(args)), true,
                     false)

    @classmethod
    def collect_steps(cls, expr_class, steps, rules_of, nargs=None):
        """Whether a matrix expression is square is seen from its shape."""
        super().collect_steps(expr_class, steps, rules_of, nargs)
        if (issubclass(expr_class, MatrixExpr)
                and not issubclass(expr_class, SHAPELESS)):
            steps[SQUARE].append((SHAPE,))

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
    """
    The facts of a symbol from its assumptions. Those of a plain symbol
    follow from the assumptions it was created with and are kept for each set
    of them.
    """
    if type(symbol) not in PLAIN_SYMBOLS:
        return _stored_facts(symbol)
    key = symbol._assumptions0
    facts = _plain_symbol_facts.get(key)
    if facts is None:
        facts = _plain_symbol_facts[key] = _stored_facts(symbol)
    return facts


_plain_symbol_facts: dict[tuple, tuple[int, int]] = {}


def _stored_facts(symbol):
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
