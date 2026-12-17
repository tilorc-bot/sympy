"""
The language in which ``sympy.assumptions.number_rules`` and
``sympy.assumptions.matrix_rules`` are written, and the compiler which turns
them into the tables of ``number_rules_generated`` and
``matrix_rules_generated``.

Predicates of numbers and of matrices are separate: each kind has its own facts,
its own bits and its own file. Rules about numbers do not mention matrices.
Rules about matrices can have premises about numbers, such as the exponent of a
power.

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
- The number of arguments of the patterns of a class is recorded, unless it
  is a ``WildSeq``, so that rules such as those for ``log(x)`` are not used
  for ``log(x, b)``.
"""
from __future__ import annotations

import re
from collections import defaultdict
from textwrap import wrap

from sympy.assumptions.ask import Q
from sympy.assumptions.assume import AppliedPredicate
from sympy.assumptions.cnf import CNF
from sympy.assumptions.facts import (get_known_facts_keys, get_matrix_facts,
    get_number_facts)
from sympy.core.symbol import Symbol, Wild
from sympy.logic.boolalg import Not
from sympy.matrices.expressions.matexpr import MatrixExpr, MatrixSymbol


SELF = -1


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
    """
    The premises in ``body`` together imply ``head``.

    The rule is tried when the predicate of ``head`` is asked about, or one of
    ``also``, which are other predicates that ``head`` decides. If ``x**y`` is
    positive it is also real:

        Rule(Q.positive(x**y), Q.positive(x), Q.real(y), also=(Q.real,))
    """

    def __init__(self, head, *body, also=()):
        self.head = head
        self.body = body
        self.also = also

    def __repr__(self):
        return f'Rule({self.head}, {", ".join(map(str, self.body))})'


def Iff(head, premise):
    """``head`` is true, or false, exactly when ``premise`` is."""
    return [Rule(head, premise), Rule(~head, ~premise)]


class Facts:
    """
    The consequences of the facts between predicates of one kind, found by
    going through all of the ways in which an object can have or not have each
    of them.
    """

    def __init__(self, fact, predicates):
        clauses = [[(lit.arg.function, not lit.is_Not) for lit in clause]
                   for clause in CNF.to_CNF(fact).clauses]
        self.predicates = predicates
        self.bits = {p: 1 << i for i, p in enumerate(self.predicates)}
        self.names = {bit: p.name.upper() for p, bit in self.bits.items()}
        self.mask = sum(self.bits.values())
        self.models = self._models(
            [tuple(sum(self.bits[p] for p, value in clause if value is sign)
                   for sign in (True, False)) for clause in clauses])

    def _models(self, clauses):
        models = []
        bits = list(self.bits.values())
        def search(i, true, false):
            for pos, neg in clauses:
                if pos & false == pos and neg & true == neg:
                    return
            if i == len(bits):
                models.append(true)
                return
            search(i + 1, true | bits[i], false)
            search(i + 1, true, false | bits[i])
        search(0, 0, 0)
        return models

    def closure(self, true, false):
        """All that follows from the given predicates being true and false."""
        all_true, any_true = self.mask, 0
        for m in self.models:
            if m & true == true and not m & false:
                all_true &= m
                any_true |= m
        if all_true & ~any_true:
            raise ValueError('the facts contradict each other')
        return all_true, self.mask & ~any_true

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
        literals = [(bit, v) for bit in self.bits.values() for v in (True, False)]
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
    """
    Compiles the rules for predicates of one kind. Premises can also be about
    predicates of the ``other`` kind.
    """

    def __init__(self, rules, facts, other=None):
        self.facts = facts
        self.other = other
        self.bits = self.facts.bits
        self.terms = []
        self.constants = []
        self.declared = defaultdict(int)
        self.arity = {}
        heads = defaultdict(int)
        self.table = defaultdict(lambda: defaultdict(list))
        merged = {}
        for rule in rules:
            cls, key, conclusion, declared = self.compile_rule(rule)
            for pred in rule.also:
                if not (conclusion[0] | conclusion[1]) & self.bits[pred]:
                    raise ValueError(f'{rule} does not decide {pred}')
                declared |= self.bits[pred]
            self.declared[cls] |= declared
            premises, equalities, across, counted = key
            self.record_arity(cls, rule, counted)
            if counted is None:
                merged[cls, key, conclusion] = [conclusion]
                heads[cls, key, conclusion] |= declared
                continue
            each, others, counts = counted
            loop = cls, (premises, equalities, across, (each, others)), None
            outcomes = merged.setdefault(loop, [(0, 0)]*4)
            heads[loop] |= declared
            for n in counts:
                t, f = outcomes[n]
                outcomes[n] = self.facts.closure(
                    t | conclusion[0], f | conclusion[1])
        for rule, outcomes in merged.items():
            cls, (premises, equalities, across, counted), _ = rule
            if counted is None:
                node = ('ACROSS' if across else 'WHEN', premises, equalities,
                        outcomes[0], across)
            else:
                node = ('COUNT', *counted, premises,
                        self.stop(counted[1], outcomes), tuple(outcomes))
            for bit in self.goals(node, outcomes, heads[rule]):
                self.table[cls][bit].append(node)
        for by_bit in self.table.values():
            for nodes in by_bit.values():
                nodes.sort(key=self.cost)

    def record_arity(self, cls, rule, counted):
        """
        The number of arguments of the pattern, or ``None`` for a class with a
        loop over its arguments, which can have any number of them.
        """
        if cls in (object, MatrixExpr) or self.arity.get(cls, 0) is None:
            return
        head, _ = self.literal(rule.head)
        n = None if counted is not None else len(head.arguments[0].args)
        if n is not None and self.arity.setdefault(cls, n) != n:
            raise ValueError(f'{rule} has another number of arguments')
        self.arity[cls] = n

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

    def goals(self, node, outcomes, heads):
        """
        The predicates for which the rule is tried: those it was written for.
        A rule without premises is tried for all that it decides.

        Trying each rule for all that follows from it would prove a little
        more, but asks several times as many questions when there is no proof.
        """
        if node[0] == 'WHEN' and not node[1] and not node[2]:
            (true, false), = outcomes
            heads = true | false
        return [bit for bit in self.bits.values() if bit & heads]

    @staticmethod
    def cost(node):
        premises = node[3] if node[0] == 'COUNT' else node[1]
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
        across = defaultdict(lambda: [0, 0])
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
            if lit.function in self.bits:
                wanted[where][0 if positive else 1] |= self.bits[lit.function]
            elif self.other is not None:
                across[where][0 if positive else 1] |= self.other.bits[lit.function]
            else:
                raise ValueError(f'a predicate of another kind in {rule}')
        if counted is not None and (equalities or across):
            raise ValueError(f'a loop with other kinds of premises in {rule}')

        premises = tuple((where,) + goal_masks(self.facts, t, f)
                         for where, (t, f) in wanted.items())
        across = tuple((where,) + goal_masks(self.other, t, f)
                       for where, (t, f) in across.items())
        bit = self.bits[head.function]
        conclusion = self.facts.closure(*((bit, 0) if value else (0, bit)))
        return cls, (premises, tuple(equalities), across, counted), conclusion, bit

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
        return goal_masks(self.facts, t, f)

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


def goal_masks(facts, true, false):
    t, f = facts.reduce(true, false)
    return t, f, tuple(facts.literals(t, f))


HEADER = '''"""
Do NOT manually edit this file.
Instead, edit ./sympy/assumptions/{source}.py and run ./bin/ask_update.py.
"""
from sympy.assumptions.ask import Q
'''


class Writer:
    """Writes the source of a generated file."""

    def __init__(self):
        self.classes = set()
        self.conclusions = {}
        self.nodes = {}

    def mask(self, facts, m):
        return '|'.join(n for b, n in facts.names.items() if m & b) or '0'

    def condition(self, facts, true, false, goals):
        goals = ''.join(f'({facts.names[b]}, {v}), ' for b, v in goals)
        return f'{self.mask(facts, true)}, {self.mask(facts, false)}, ({goals})'

    def premises(self, facts, premises):
        return '(' + ''.join(f'({p[0]}, {self.condition(facts, *p[1:])}), '
                             for p in premises) + ')'

    def conclusion(self, facts, masks):
        text = '({}, {})'.format(*(self.mask(facts, m) for m in masks))
        return self.conclusions.setdefault(text, f'C{len(self.conclusions)}')

    def node(self, compiler, node):
        facts = compiler.facts
        if node[0] == 'COUNT':
            _, each, others, premises, stop, outcomes = node
            each, others = ('None' if p is None else f'({self.condition(facts, *p)})'
                            for p in (each, others))
            outcomes = ', '.join(self.conclusion(facts, o) for o in outcomes)
            text = (f'(COUNT, {each}, {others}, '
                    f'{self.premises(facts, premises)}, {stop}, ({outcomes}))')
        else:
            kind, premises, equalities, conclusion, across = node
            text = (f'({kind}, {self.premises(facts, premises)}, {equalities}, '
                    f'{self.conclusion(facts, conclusion)}')
            if across:
                text += f', {self.premises(compiler.other, across)}'
            text += ')'
        return self.nodes.setdefault(text, f'R{len(self.nodes)}')

    def template(self, t):
        if isinstance(t, tuple):
            self.classes.add(t[0])
            return f'({", ".join([t[0].__name__] + [self.template(a) for a in t[1:]])})'
        return str(t) if isinstance(t, int) else f'sympify({str(t)!r})'

    def block(self, name, entries):
        """A dictionary or tuple with one entry on each line."""
        opening, closing = '{}' if isinstance(entries, dict) else '()'
        if isinstance(entries, dict):
            entries = [f'{key}: {value}' for key, value in entries.items()]
        lines = [line for entry in entries for line in wrap(
            f'{entry},', width=100, initial_indent='    ',
            subsequent_indent=' '*8, break_long_words=False)]
        return '\n'.join([f'{name} = {opening}', *lines, closing, ''])

    def facts(self, facts):
        """The predicates and the facts between them."""
        bits = facts.bits.values()
        ret = ['']
        ret += [f'{facts.names[b]} = 1 << {i}' for i, b in enumerate(bits)]
        ret += ['', self.block('PREDICATES', [f'Q.{p.name}' for p in facts.bits])]
        for name, value in (('IMPLIED_BY_TRUE', True), ('IMPLIED_BY_FALSE', False)):
            ret.append(self.block(name, {
                facts.names[b]: '({}, {})'.format(*(
                    self.mask(facts, m)
                    for m in facts.closure(*((b, 0) if value else (0, b)))))
                for b in bits}))
        ret.append(self.block('DEDUCED', {
            facts.names[bit]: '({},)'.format(', '.join(
                f'({self.mask(facts, t)}, {self.mask(facts, f)}, {v})'
                for t, f, v in found))
            for bit, found in facts.deductions().items()}))
        return '\n'.join(ret)

    def rules(self, compiler, prefix=''):
        """The tables of rules, to be written after ``definitions``."""
        by_name = sorted(compiler.table, key=lambda c: c.__name__)
        self.classes.update(by_name)
        declared = {c.__name__: self.mask(compiler.facts, compiler.declared[c])
                    for c in by_name}
        lines = [f'{prefix}RULES = {{']
        for cls in by_name:
            lines.append(f'    {cls.__name__}: {{')
            for bit, nodes in compiler.table[cls].items():
                names = ', '.join(self.node(compiler, n) for n in nodes)
                lines += wrap(f'{compiler.facts.names[bit]}: ({names},),',
                              width=100, initial_indent=' '*8,
                              subsequent_indent=' '*12)
            lines.append('    },')
        arity = {c.__name__: n for c in by_name
                 if (n := compiler.arity.get(c)) is not None}
        return '\n'.join([self.block(f'{prefix}DECLARED', declared),
                          self.block(f'{prefix}ARITY', arity), *lines, '}', ''])

    def definitions(self):
        """What the tables of rules refer to."""
        lines = ['WHEN, COUNT, ACROSS = 0, 1, 2', '']
        lines += [f'{name} = {text}' for text, name in self.conclusions.items()]
        lines += ['']
        lines += [f'{name} = {text}' for text, name in self.nodes.items()]
        return '\n'.join(lines + [''])

    def imports(self):
        modules = defaultdict(list)
        for c in self.classes - {object}:
            modules[c.__module__].append(c.__name__)
        return ''.join(f'from {m} import {", ".join(sorted(names))}\n'
                       for m, names in sorted(modules.items()))


def number_and_matrix_facts():
    """
    The facts of each kind. A predicate is about matrices if there is a fact
    about it in ``get_matrix_facts``, and about numbers otherwise.
    """
    x = Symbol('x')
    numbers, matrices = get_number_facts(x), get_matrix_facts(x)
    about_matrices = {p.function for p in matrices.atoms(AppliedPredicate)}
    keys = [p for p in get_known_facts_keys() if p != Q.is_true]
    return (Facts(numbers, [p for p in keys if p not in about_matrices]),
            Facts(matrices, [p for p in keys if p in about_matrices]))


def _clean(text):
    return '\n'.join(line.rstrip() for line in text.split('\n'))


def number_rules_source(rules):
    """The source of ``number_rules_generated.py``."""
    numbers, _ = number_and_matrix_facts()
    compiler = Compiler(rules, numbers)
    writer = Writer()
    facts = writer.facts(compiler.facts)
    tables = writer.rules(compiler)
    terms = writer.block('TERMS', [writer.template(t) for t in compiler.terms])
    constants = writer.block('CONSTANTS', [writer.template(c) for c in compiler.constants])
    return _clean('\n'.join([
        HEADER.format(source='number_rules')
        + 'from sympy.core.sympify import sympify\n' + writer.imports(),
        facts, terms, constants, writer.definitions(), tables]))


def matrix_rules_source(rules, scalar_rules):
    """The source of ``matrix_rules_generated.py``."""
    numbers, matrices = number_and_matrix_facts()
    compiler = Compiler(rules, matrices, other=numbers)
    scalar_compiler = Compiler(scalar_rules, numbers, other=matrices)
    if any(c.terms or c.constants for c in (compiler, scalar_compiler)):
        raise ValueError('rules about matrices cannot build expressions')
    writer = Writer()
    facts = writer.facts(matrices)
    tables = writer.rules(compiler), writer.rules(scalar_compiler, 'SCALAR_')
    definitions = writer.definitions()
    body = definitions + ''.join(tables)
    used = [n for n in numbers.names.values() if re.search(rf'\b{n}\b', body)]
    names = '\n'.join(wrap(', '.join(used), width=90, initial_indent='    ',
                           subsequent_indent='    '))
    return _clean('\n'.join([
        HEADER.format(source='matrix_rules')
        + f'from sympy.assumptions.number_rules_generated import (\n{names})\n'
        + writer.imports(),
        facts, definitions, *tables]))
