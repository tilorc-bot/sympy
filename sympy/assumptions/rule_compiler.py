"""
The language in which the rules of ``sympy.assumptions.rules`` are written, and
the compiler which turns them into the tables of
``sympy.assumptions.rules_generated``.

A rule is a head and the premises from which it follows, as in Prolog:

    Rule(Q.positive(exp(x)), Q.real(x))
    Rule(~Q.positive(x**y), Q.negative(x), Q.odd(y))

The head is a predicate, or the negation of a predicate, of a pattern. A
pattern is a class applied to wildcards. ``WildSeq`` stands for any number of
arguments, and the premises about it are ``All``, ``One``, ``Some``, ``Even``
and ``Odd``:

    Rule(Q.integer(Add(*xs)), All(Q.integer, xs))
    Rule(Q.negative(Mul(*xs)), Odd(Q.negative, xs, others=Q.positive))

This module is only used by ``bin/ask_update.py`` and by tests. Nothing in it
runs when a query is answered. The compiler does the following.

- Each predicate becomes one bit of an integer. What is known about an
  expression is two integers, the predicates which are true and those which are
  false.
- The facts between predicates (``sympy.assumptions.facts``) are applied to the
  head, so that proving ``Q.positive`` also proves ``Q.real``, and to the
  premises, so that those which follow from others are dropped.
- A wildcard becomes the index of an argument.
- Rules which read the arguments of a sum or product in the same way are merged
  into one loop.
- Rules are indexed by class and by predicate, cheapest first.
"""
from __future__ import annotations

from collections import defaultdict

from sympy.assumptions.ask import Q
from sympy.assumptions.cnf import CNF
from sympy.assumptions.facts import (get_known_facts_keys, get_matrix_facts,
    get_number_facts)
from sympy.core.add import Add
from sympy.core.mul import Mul
from sympy.core.symbol import Symbol, Wild
from sympy.logic.boolalg import Not
from sympy.matrices.expressions.matexpr import MatrixExpr, MatrixSymbol


SELF = -1

#: What follows about finiteness is only used for a sum or product of finite
#: arguments. ``1/x`` is infinite at 0, and a rule such as
#: ``Q.complex(exp(x))`` has no premise which excludes an infinite ``x``.
FINITENESS = ('finite', 'infinite', 'commutative')


def WildMatrix(name):
    """A wildcard for a matrix. Every ``MatrixSymbol`` in a rule is one."""
    n = Symbol('n', integer=True, positive=True)
    return MatrixSymbol(name, n, n)


class WildSeq:
    """
    A wildcard for all of the arguments of an expression, used as ``Add(*xs)``.
    """

    def __init__(self, name, kind=Wild):
        self.name = name
        self.markers = (kind(name + '_0'), kind(name + '_1'))

    def __iter__(self):
        return iter(self.markers)


class Count:
    """
    The premise that each argument has the property ``each`` or the property
    ``others``, and that the number of arguments with ``each`` is in
    ``counts``: a subset of 0, 1, 2 (any even number above 0) and 3 (any odd
    number above 1).

    A property is a predicate, the negation of one, or a tuple of those.
    """

    def __init__(self, each, others, counts):
        self.each = each
        self.others = others
        self.counts = counts


def All(prop, xs):
    """Every argument has the property."""
    return Count(_negate(prop), prop, (0,))


def One(prop, xs, others):
    """Exactly one argument has the property."""
    return Count(prop, others, (1,))


def Some(prop, xs, others=()):
    """At least one argument has the property."""
    return Count(prop, others, (1, 2, 3))


def Even(prop, xs, others):
    """The number of arguments which have the property is even."""
    return Count(prop, others, (0, 2))


def Odd(prop, xs, others):
    """The number of arguments which have the property is odd."""
    return Count(prop, others, (1, 3))


def _negate(prop):
    # The negation of several properties is not a property, and an argument
    # which is not known to have them all ends the loop either way.
    return None if isinstance(prop, tuple) else ~prop


class Rule:
    """The premises in ``body`` together imply ``head``."""

    def __init__(self, head, *body):
        self.head = head
        self.body = body

    def __repr__(self):
        return f'Rule({self.head}, {", ".join(map(str, self.body))})'


def Iff(head, premise):
    """``head`` is true, or false, exactly when ``premise`` is."""
    return [Rule(head, premise), Rule(~head, ~premise)]


class Facts:
    """
    The consequences of the facts between predicates, found by going through
    all of the ways in which an object can have or not have each of them.
    """

    def __init__(self):
        keys = [p for p in get_known_facts_keys() if p != Q.is_true]
        x = Symbol('x')
        groups = []
        for fact in (get_number_facts(x), get_matrix_facts(x)):
            clauses = [[(lit.arg.function, not lit.is_Not) for lit in clause]
                       for clause in CNF.to_CNF(fact).clauses]
            used = {p for clause in clauses for p, _ in clause}
            groups.append((clauses, [p for p in keys if p in used]))
        grouped = [p for _, preds in groups for p in preds]
        grouped += [p for p in keys if p not in grouped]
        self.predicates = tuple(grouped)
        self.bits = {p: 1 << i for i, p in enumerate(grouped)}
        self.groups = []
        for clauses, preds in groups:
            mask = sum(self.bits[p] for p in preds)
            masks = []
            for clause in clauses:
                pos = sum(self.bits[p] for p, value in clause if value)
                neg = sum(self.bits[p] for p, value in clause if not value)
                masks.append((pos, neg))
            self.groups.append((mask, self._models(masks, preds)))

    def _models(self, clauses, preds):
        models = []
        def search(i, true, false):
            for pos, neg in clauses:
                if pos & false == pos and neg & true == neg:
                    return
            if i == len(preds):
                models.append(true)
                return
            bit = self.bits[preds[i]]
            search(i + 1, true | bit, false)
            search(i + 1, true, false | bit)
        search(0, 0, 0)
        return models

    def closure(self, true, false):
        """All that follows from the given predicates being true and false."""
        for mask, models in self.groups:
            if not (true | false) & mask:
                continue
            all_true, any_true = mask, 0
            t, f = true & mask, false & mask
            for m in models:
                if m & t == t and not m & f:
                    all_true &= m
                    any_true |= m
            if all_true & ~any_true:
                raise ValueError('the facts contradict each other')
            true |= all_true
            false |= mask & ~any_true
        return true, false

    def literals(self, true, false):
        for bit in self.bits.values():
            if true & bit:
                yield bit, True
            if false & bit:
                yield bit, False

    def reduce(self, true, false):
        """Drop what follows from the rest."""
        target = self.closure(true, false)
        for bit, value in sorted(self.literals(true, false), reverse=True):
            t = true & ~bit if value else true
            f = false if value else false & ~bit
            if self.closure(t, f) == target:
                true, false = t, f
        return true, false

    def deductions(self):
        """
        For each predicate, the pairs of facts about the same object which
        decide it while neither of the two does.
        """
        ret = defaultdict(list)
        for mask, _ in self.groups:
            literals = [(bit, v) for bit in self.bits.values() if bit & mask
                        for v in (True, False)]
            single = {lit: self.closure(*self._masks([lit])) for lit in literals}
            for i, a in enumerate(literals):
                for b in literals[i + 1:]:
                    if a[0] == b[0] or single[a][b[1]] & b[0]:
                        continue
                    t, f = self._masks([a, b])
                    ct, cf = self.closure(t, f)
                    new_t = ct & ~(single[a][0] | single[b][0])
                    new_f = cf & ~(single[a][1] | single[b][1])
                    for bit, value in self.literals(new_t, new_f):
                        ret[bit].append((t, f, value, single[a], single[b]))
        return {bit: self._weakest(found) for bit, found in ret.items()}

    @staticmethod
    def _masks(literals):
        return (sum(b for b, v in literals if v),
                sum(b for b, v in literals if not v))

    @staticmethod
    def _weakest(found):
        # (t, f) is superfluous if its closure contains another pair which
        # gives the same answer.
        ret = []
        for i, (t, f, value, a, b) in enumerate(found):
            ct, cf = a[0] | b[0], a[1] | b[1]
            for j, (t2, f2, value2, a2, b2) in enumerate(found):
                if i == j or value != value2 or t2 & ct != t2 or f2 & cf != f2:
                    continue
                mutual = (t & (a2[0] | b2[0]) == t and f & (a2[1] | b2[1]) == f)
                if not mutual or j < i:
                    break
            else:
                ret.append((t, f, value))
        return ret


class Compiler:

    def __init__(self, rules):
        self.facts = Facts()
        self.bits = self.facts.bits
        self.terms = []
        self.constants = []
        self.declared = defaultdict(int)
        self.table = defaultdict(lambda: defaultdict(list))
        merged = {}
        for rule in rules:
            cls, key, conclusion, declared = self.compile_rule(rule)
            self.declared[cls] |= declared
            counted = key[2]
            if counted is None:
                merged[cls, key, conclusion] = [conclusion]
                continue
            each, others, counts = counted
            outcomes = merged.setdefault(
                (cls, (key[0], key[1], (each, others)), None), [(0, 0)]*4)
            for n in counts:
                t, f = outcomes[n]
                outcomes[n] = self.facts.closure(
                    t | conclusion[0], f | conclusion[1])
        for (cls, (premises, equalities, counted), _), outcomes in merged.items():
            if counted is None:
                t, f = outcomes[0]
                node = ('WHEN', premises, equalities, t, f)
            else:
                node = ('COUNT', *counted, premises,
                        self.stop(counted[1], outcomes), tuple(outcomes))
            for bit in self.goals(cls, node, outcomes):
                self.table[cls][bit].append(node)
        for by_bit in self.table.values():
            for nodes in by_bit.values():
                nodes.sort(key=self.cost)

    @staticmethod
    def stop(others, outcomes):
        """
        The number of arguments having the property at which the loop can end
        early, since the outcome is known. 0 if there is none.
        """
        if others is None and len(set(outcomes[1:])) == 1:
            return 1
        if outcomes[2] == outcomes[3] == (0, 0):
            return 2
        return 0

    def goals(self, cls, node, outcomes):
        """
        The predicates for which the rule is tried: those which it decides, if
        there are rules written for them for this class or a superclass. A
        rule without premises is tried for all that it decides.
        """
        true = false = 0
        for t, f in outcomes:
            true |= t
            false |= f
        if node[:3] == ('WHEN', (), ()):
            own = -1
        elif cls is object:
            own = self.declared[object]
        else:
            own = 0
            for c in cls.__mro__[:-1]:
                own |= self.declared.get(c, 0)
        return [bit for bit in self.bits.values() if bit & own & (true | false)]

    @staticmethod
    def cost(node):
        premises = node[1] if node[0] == 'WHEN' else node[3]
        return (any(p[0] < SELF for p in premises), node[0] == 'COUNT')

    def literal(self, prop):
        if isinstance(prop, Not):
            return prop.args[0], False
        return prop, True

    def compile_rule(self, rule):
        head, value = self.literal(rule.head)
        pattern = head.arguments[0]
        if isinstance(pattern, Wild):
            cls, args = object, ()
        elif isinstance(pattern, MatrixSymbol):
            cls, args = MatrixExpr, ()
        else:
            cls, args = type(pattern), pattern.args
        index = {arg: i for i, arg in enumerate(args)
                 if isinstance(arg, (Wild, MatrixSymbol))}
        index[pattern] = SELF

        wanted = defaultdict(lambda: [0, 0])
        equalities = []
        counted = None
        for premise in rule.body:
            if isinstance(premise, Count):
                if counted is not None:
                    raise ValueError(f'two loops over the arguments in {rule}')
                counted = (self.property(premise.each),
                           self.property(premise.others), premise.counts)
                continue
            lit, positive = self.literal(premise)
            if lit.function in (Q.eq, Q.ne):
                arg, constant = lit.arguments
                equalities.append((index[arg], self.constant(constant),
                                   positive == (lit.function == Q.eq)))
                continue
            arg = lit.arguments[0]
            where = index[arg] if arg in index else self.term(arg, index)
            wanted[where][0 if positive else 1] |= self.bits[lit.function]

        if cls is object:
            all_finite = True
        elif counted is None or cls not in (Add, Mul):
            all_finite = False
        else:
            each, others, counts = counted
            all_finite = self.finite(others) and (
                counts == (0,) or self.finite(each))

        premises = tuple((where,) + self.goal_masks(t, f)
                         for where, (t, f) in wanted.items())
        bit = self.bits[head.function]
        conclusion = self.facts.closure(*((bit, 0) if value else (0, bit)))
        if not all_finite and head.function.name not in FINITENESS:
            drop = sum(self.bits[getattr(Q, name)] for name in FINITENESS)
            conclusion = conclusion[0] & ~drop, conclusion[1] & ~drop
        return cls, (premises, tuple(equalities), counted), conclusion, bit

    def finite(self, masks):
        return bool(masks) and bool(
            self.facts.closure(*masks[:2])[0] & self.bits[Q.finite])

    def property(self, prop):
        if prop is None or prop == ():
            return None
        t = f = 0
        for p in prop if isinstance(prop, tuple) else (prop,):
            p, positive = self.literal(p)
            if positive:
                t |= self.bits[p]
            else:
                f |= self.bits[p]
        return self.goal_masks(t, f)

    def goal_masks(self, true, false):
        t, f = self.facts.reduce(true, false)
        return t, f, tuple(self.facts.literals(t, f))

    def constant(self, value):
        if value not in self.constants:
            self.constants.append(value)
        return self.constants.index(value)

    def term(self, expr, index):
        """The number of the template which builds ``expr``."""
        def template(e):
            if e in index:
                return index[e]
            if not e.has(Wild):
                return e
            return (e.func,) + tuple(template(a) for a in e.args)
        ret = template(expr)
        if ret not in self.terms:
            self.terms.append(ret)
        return SELF - 1 - self.terms.index(ret)

    def to_python(self):
        """The source of ``rules_generated.py``."""
        names = {bit: p.name.upper() for p, bit in self.bits.items()}
        classes = set()

        def mask(m):
            return '|'.join(names[b] for b in self.bits.values() if m & b) or '0'

        def goals(gs):
            return '(' + ''.join(f'({names[b]}, {v}), ' for b, v in gs) + ')'

        def masks(m):
            return 'None' if m is None else f'({mask(m[0])}, {mask(m[1])}, {goals(m[2])})'

        def premises(ps):
            return '(' + ''.join(
                f'({p[0]}, {mask(p[1])}, {mask(p[2])}, {goals(p[3])}), '
                for p in ps) + ')'

        def conclusion(t, f):
            key = (t, f)
            if key not in conclusions:
                conclusions[key] = f'C{len(conclusions)}'
            return conclusions[key]

        def node(n):
            if n[0] == 'WHEN':
                return (f'(WHEN, {premises(n[1])}, {n[2]}, '
                        f'{conclusion(n[3], n[4])})')
            outcomes = ', '.join(conclusion(t, f) for t, f in n[5])
            return (f'(COUNT, {masks(n[1])}, {masks(n[2])}, {premises(n[3])}, '
                    f'{n[4]}, ({outcomes}))')

        def template(t):
            if isinstance(t, tuple):
                classes.add(t[0])
                return '(' + ', '.join([t[0].__name__] + [template(a) for a in t[1:]]) + ')'
            return str(t) if isinstance(t, int) else f'sympify({str(t)!r})'

        conclusions = {}
        nodes = {}
        table = []
        for cls in sorted(self.table, key=lambda c: c.__name__):
            classes.add(cls)
            table.append(f'    {cls.__name__}: {{')
            for bit, entries in self.table[cls].items():
                table.append(f'        {names[bit]}: (')
                for n in entries:
                    text = node(n)
                    name = nodes.setdefault(text, f'R{len(nodes)}')
                    table.append(f'            {name},')
                table.append('        ),')
            table.append('    },')

        terms = ''.join(f'    {template(t)},\n' for t in self.terms)
        constants = ''.join(f'    sympify({str(c)!r}),\n' for c in self.constants)
        one = [(b, v) for b in self.bits.values() for v in (True, False)]
        implied = {v: ''.join(
            '    {}: ({}, {}),\n'.format(names[b], *map(mask, self.facts.closure(
                *((b, 0) if v else (0, b)))))
            for b, w in one if w is v) for v in (True, False)}
        deduced = []
        for bit, found in self.facts.deductions().items():
            deduced.append(f'    {names[bit]}: (')
            deduced += [f'        ({mask(t)}, {mask(f)}, {v}),' for t, f, v in found]
            deduced.append('    ),')
        declared = ''.join(f'    {c.__name__}: {mask(self.declared[c])},\n'
                           for c in sorted(self.declared, key=lambda c: c.__name__))
        imports = defaultdict(list)
        for c in classes - {object}:
            imports[c.__module__].append(c.__name__)
        lines = [
            '"""',
            'Do NOT manually edit this file.',
            'Instead, edit ./sympy/assumptions/rules.py and run ./bin/ask_update.py.',
            '"""',
            'from sympy.assumptions.ask import Q',
            'from sympy.core.sympify import sympify',
        ]
        lines += [f'from {m} import {", ".join(sorted(ns))}'
                  for m, ns in sorted(imports.items())]
        lines += ['', '']
        lines += [f'{names[b]} = 1 << {i}' for i, b in enumerate(self.bits.values())]
        lines += ['', 'PREDICATES = (']
        lines += [f'    Q.{p.name},' for p in self.bits]
        lines += [')', '', 'WHEN, COUNT = 0, 1', '',
                  'IMPLIED_BY_TRUE = {', implied[True] + '}', '',
                  'IMPLIED_BY_FALSE = {', implied[False] + '}', '',
                  'DEDUCED = {', *deduced, '}', '',
                  'TERMS = (', terms + ')', '',
                  'CONSTANTS = (', constants + ')', '',
                  'DECLARED = {', declared + '}', '']
        lines += [f'{name} = ({mask(t)}, {mask(f)})'
                  for (t, f), name in conclusions.items()]
        lines += ['']
        lines += [f'{name} = {text}' for text, name in nodes.items()]
        lines += ['', 'RULES = {', *table, '}', '']
        return '\n'.join(line.rstrip() for line in lines)
