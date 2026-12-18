"""
Rules from which ``ask`` proves a predicate of a number, such as
``Q.positive``, from predicates of the arguments of the expression. The rules
for matrices are in ``sympy.assumptions.rules.matrices``.

They are written in the language of ``sympy.assumptions.rules.compiler`` and
are only data. After a change, run ``bin/ask_update.py``, which compiles them
into ``sympy.assumptions.rules.numbers_generated``. The engine in
``sympy.assumptions.rules`` answers queries from the compiled rules.

Each rule must hold for all arguments for which the expression is defined,
including infinities and noncommutative objects, which a test checks by putting
in values. What does not fit in a
rule is a handler in ``sympy.assumptions.handlers``. The facts between
predicates of the same object belong in ``sympy.assumptions.facts`` and need no
rule, except for the few at the end.
"""
from __future__ import annotations

from sympy.assumptions.ask import Q
from sympy.assumptions.rules.compiler import (All, Even, Iff, Odd, One, Rule,
    Some, WildSeq)
from sympy.core import Add, I, Mul, Pow, Wild, pi
from sympy.functions import (Abs, acos, acot, asin, atan, cos, cot, exp,
    factorial, im, log, re, sign, sin, tan)

x, y = Wild('x'), Wild('y')
xs = WildSeq('xs')

Sum = Add(*xs)
Product = Mul(*xs)
Power = Pow(x, y)

rules = []

### Sums

rules += [
    Rule(Q.positive(Sum), Some(Q.positive, xs, others=Q.nonnegative),
         also=(Q.zero, Q.nonzero)),
    Rule(Q.negative(Sum), Some(Q.negative, xs, others=Q.nonpositive),
         also=(Q.zero, Q.nonzero)),
    Rule(Q.nonnegative(Sum), All(Q.nonnegative, xs)),
    Rule(Q.nonpositive(Sum), All(Q.nonpositive, xs)),
    Rule(Q.zero(Sum), All(Q.zero, xs)),
    Rule(~Q.positive(Sum), ~Q.real(Sum)),
    Rule(~Q.negative(Sum), ~Q.real(Sum)),
    Rule(~Q.nonzero(Sum), ~Q.real(Sum)),

    Rule(Q.even(Sum), Even(Q.odd, xs, others=Q.even)),
    Rule(Q.odd(Sum), Odd(Q.odd, xs, others=Q.even)),

    Rule(~Q.imaginary(Sum), One((Q.real, ~Q.zero), xs, others=Q.imaginary)),
    Rule(~Q.imaginary(Sum), Q.real(Sum)),

    Rule(Q.extended_positive(Sum),
         Some(Q.extended_positive, xs, others=Q.extended_nonnegative),
         also=(Q.extended_nonzero, Q.negative_infinite, Q.imaginary,
               Q.negative)),
    Rule(Q.extended_negative(Sum),
         Some(Q.extended_negative, xs, others=Q.extended_nonpositive),
         also=(Q.extended_nonzero, Q.positive_infinite, Q.imaginary,
               Q.positive)),
    Rule(Q.extended_nonnegative(Sum), All(Q.extended_nonnegative, xs)),
    Rule(Q.extended_nonpositive(Sum), All(Q.extended_nonpositive, xs)),

    Rule(Q.finite(Sum), All(Q.finite, xs)),
    Rule(~Q.finite(Sum), One(~Q.finite, xs, others=Q.finite)),
]
for p in (Q.integer, Q.rational, Q.algebraic, Q.real, Q.complex, Q.hermitian,
          Q.antihermitian, Q.extended_real):
    rules += [
        Rule(p(Sum), All(p, xs)),
        Rule(~p(Sum), One(~p, xs, others=p)),
    ]

### Products

rules += [
    Rule(Q.positive(Product), Even(Q.negative, xs, others=Q.positive)),
    Rule(Q.negative(Product), Odd(Q.negative, xs, others=Q.positive)),
    Rule(Q.nonzero(Product), All(Q.nonzero, xs)),
    Rule(~Q.nonzero(Product), One(~Q.nonzero, xs, others=Q.nonzero)),
    Rule(~Q.nonzero(Product), Some(~Q.commutative, xs)),
    Rule(~Q.nonzero(Product), Odd(Q.imaginary, xs, others=Q.real)),
    Rule(Q.real(Product), Even(Q.imaginary, xs, others=Q.real),
         also=(Q.imaginary,)),
    Rule(Q.imaginary(Product), Odd(Q.imaginary, xs, others=(Q.real, ~Q.zero))),
    Rule(~Q.real(Product), Odd(Q.imaginary, xs, others=(Q.real, ~Q.zero))),
    # Tried for Q.real after the rules above, which decide it more often.
    Rule(Q.zero(Product), Some(Q.zero, xs), also=(Q.real,)),
    Rule(~Q.zero(Product), All(~Q.zero, xs)),

    Rule(Q.integer(Product), All(Q.integer, xs)),
    Rule(Q.even(Product), Some(Q.even, xs, others=Q.integer)),
    Rule(Q.odd(Product), All(Q.odd, xs), also=(Q.even,)),
    Rule(~Q.integer(Product), One(Q.irrational, xs, others=(Q.integer, ~Q.zero)),
         also=(Q.even,)),
    Rule(~Q.prime(Product), Some(Q.composite, xs, others=Q.integer)),

    Rule(Q.finite(Product), All(Q.finite, xs)),
    Rule(~Q.finite(Product), Some(~Q.finite, xs, others=~Q.zero)),
    Rule(Q.extended_real(Product), All(Q.extended_real, xs)),
    Rule(~Q.extended_real(Product),
         Odd(Q.imaginary, xs, others=(Q.extended_real, ~Q.zero))),
    Rule(Q.extended_positive(Product),
         Even(Q.extended_negative, xs, others=Q.extended_positive),
         also=(Q.negative_infinite,)),
    Rule(Q.extended_negative(Product),
         Odd(Q.extended_negative, xs, others=Q.extended_positive),
         also=(Q.positive_infinite,)),
]
for p in (Q.rational, Q.algebraic, Q.complex):
    rules += [
        Rule(p(Product), All(p, xs)),
        Rule(~p(Product), One(~p, xs, others=(p, ~Q.zero))),
    ]
# Infinite, or nan as for 0*oo. Tried after the rules above, which decide
# these predicates more often.
rules += [
    Rule(~Q.complex(Product), Some(Q.infinite, xs),
         also=(Q.nonzero,)),
]

### Powers

rules += [
    Rule(Q.positive(Power), Q.positive(x), Q.real(y),
         also=(Q.negative, Q.nonzero, Q.real, Q.imaginary)),
    Rule(Q.positive(Power), Q.real(x), ~Q.zero(x), Q.even(y)),
    Rule(~Q.negative(Power), Q.real(x), Q.even(y)),
    Rule(Q.negative(Power), Q.negative(x), Q.odd(y), also=(Q.positive,)),
    Rule(~Q.negative(Power), Q.nonnegative(x), Q.odd(y)),
    Rule(Q.zero(Power), Q.zero(x), Q.extended_positive(y),
         also=(Q.nonzero, Q.positive, Q.negative, Q.real, Q.integer, Q.even)),
    Rule(Q.nonzero(Power), Q.nonzero(x), Q.finite(y), Q.real(Power)),
    Rule(~Q.nonzero(Power), ~Q.real(Power)),
    Rule(Q.positive(Power), Q.zero(y), also=(Q.nonzero,)),

    Rule(Q.real(Power), Q.real(x), ~Q.zero(x), Q.integer(y)),
    Rule(Q.real(Power), Q.real(x), Q.integer(y), ~Q.negative(y)),
    Rule(Q.real(Power), Q.nonnegative(x), Q.positive(y), also=(Q.imaginary,)),
    Rule(~Q.real(Power), Q.zero(x), Q.extended_negative(y),
         also=(Q.positive, Q.negative, Q.integer, Q.rational, Q.even)),
    Rule(Q.real(Power), Q.imaginary(x), Q.even(y), also=(Q.imaginary,)),
    Rule(Q.imaginary(Power), Q.imaginary(x), Q.odd(y), also=(Q.real,)),
    Rule(~Q.imaginary(Power), Q.real(x), Q.real(y), ~Q.rational(y)),
    Rule(~Q.imaginary(Power), Q.real(x), Q.integer(y)),
    Rule(~Q.imaginary(Power), Q.real(x), Q.rational(y), ~Q.integer(2*y)),
    Rule(Q.imaginary(Power), Q.negative(x), ~Q.integer(y), Q.integer(2*y),
         also=(Q.real,)),

    Rule(Q.integer(Power), Q.zero(y), also=(Q.rational,)),
    Rule(Q.integer(Power), Q.integer(x), Q.integer(y), ~Q.negative(y)),
    Rule(Q.integer(Power), Q.eq(x, 1), Q.integer(y)),
    Rule(Q.integer(Power), Q.eq(x, -1), Q.integer(y)),
    Rule(~Q.integer(Power), Q.integer(x), Q.integer(y), Q.negative(y),
         Q.ne(x, 1), Q.ne(x, -1)),
    Rule(Q.even(Power), Q.even(x), Q.integer(y), Q.positive(y)),
    Rule(~Q.even(Power), Q.odd(x), Q.integer(y)),
    Rule(Q.odd(Power), Q.odd(x), Q.integer(y), ~Q.negative(y)),
    Rule(Q.prime(Power), Q.prime(x), Q.eq(y, 1)),
    Rule(~Q.prime(Power), Q.integer(x), ~Q.prime(x), Q.integer(y)),
    Rule(~Q.prime(Power), Q.integer(x), Q.integer(y), Q.ne(y, 1)),

    Rule(Q.rational(Power), Q.rational(x), ~Q.zero(x), Q.integer(y)),
    Rule(Q.rational(Power), Q.rational(x), Q.integer(y), ~Q.negative(y)),
    Rule(Q.rational(Power), Q.eq(x, 1), Q.rational(y)),
    Rule(Q.rational(Power), Q.zero(x), Q.positive(y)),
    Rule(~Q.rational(Power), Q.irrational(x), Q.eq(y, -1)),
    Rule(~Q.rational(Power), Q.rational(y), ~Q.integer(y), Q.prime(x)),
    Rule(Q.algebraic(Power), Q.algebraic(x), ~Q.zero(x), Q.rational(y)),
    Rule(Q.algebraic(Power), Q.algebraic(x), Q.rational(y), ~Q.negative(y)),
    Rule(~Q.algebraic(Power), Q.complex(x), ~Q.algebraic(x), Q.integer(y),
         ~Q.zero(y), also=(Q.rational, Q.even)),
    # Algebraic, or zoo for x = 0 and y < 0
    Rule(~Q.transcendental(Power), Q.algebraic(x), Q.rational(y)),
    Rule(~Q.positive_infinite(Power), Q.algebraic(x), Q.rational(y)),
    Rule(~Q.negative_infinite(Power), Q.algebraic(x), Q.rational(y)),
    # The Gelfond-Schneider theorem
    Rule(~Q.algebraic(Power), Q.algebraic(x), ~Q.zero(x), Q.algebraic(y),
         ~Q.rational(y), Q.ne(x, 1)),

    Rule(Q.complex(Power), Q.complex(x), ~Q.zero(x), Q.complex(y)),
    Rule(Q.complex(Power), Q.complex(x), Q.nonnegative(y)),
    Rule(Q.extended_nonnegative(Power), Q.extended_real(x), Q.even(y),
         Q.positive(y), also=(Q.extended_real, Q.negative_infinite)),
    Rule(Q.extended_nonnegative(Power), Q.positive(x), Q.extended_real(y),
         also=(Q.extended_real,)),
    Rule(Q.extended_positive(Power), Q.positive_infinite(x), Q.positive(y),
         also=(Q.extended_real, Q.negative_infinite, Q.extended_nonnegative)),
    Rule(Q.finite(Power), Q.finite(x), ~Q.zero(x), Q.finite(y)),
    Rule(~Q.zero(Power), Q.finite(x), ~Q.zero(x), Q.finite(y)),
    Rule(Q.finite(Power), Q.finite(x), Q.finite(y), ~Q.negative(y)),
    Rule(~Q.finite(Power), Q.zero(x), Q.extended_negative(y)),
    Rule(~Q.finite(Power), ~Q.finite(x), Q.extended_positive(y),
         also=(Q.positive, Q.negative, Q.zero, Q.real, Q.imaginary, Q.complex,
               Q.integer, Q.rational, Q.algebraic, Q.even)),
    Rule(~Q.finite(Power), ~Q.commutative(x), ~Q.zero(y), also=(Q.complex,)),
    Rule(Q.zero(Power), Q.infinite(x), Q.extended_negative(y),
         also=(Q.finite, Q.nonzero, Q.positive, Q.negative, Q.real,
               Q.integer, Q.even, Q.transcendental)),
]

### The exponential function and logarithm

rules += [
    Rule(Q.positive(exp(x)), Q.real(x), also=(Q.real,)),
    Rule(Q.positive(exp(x)), Q.even(x/(I*pi))),
    Rule(~Q.positive(exp(x)), Q.imaginary(x), ~Q.even(x/(I*pi))),
    Rule(~Q.negative(exp(x)), Q.real(x)),
    # Q.finite is not looked up as is_finite, but Q.complex is looked up as
    # is_complex. Some rules which need a finite argument therefore also have
    # a version for a complex one.
    Rule(~Q.zero(exp(x)), Q.finite(x)),
    Rule(~Q.zero(exp(x)), Q.complex(x)),
    Rule(Q.extended_positive(exp(x)), Q.extended_real(x), ~Q.negative_infinite(x),
         also=(Q.zero, Q.extended_nonzero)),
    Rule(Q.extended_nonnegative(exp(x)), Q.extended_real(x),
         also=(Q.extended_real, Q.extended_negative, Q.negative_infinite,
               Q.negative, Q.imaginary)),
    Rule(~Q.positive_infinite(exp(x)), Q.extended_real(x),
         ~Q.positive_infinite(x)),
    Rule(Q.real(exp(x)), Q.integer(x/(I*pi))),
    Rule(~Q.real(exp(x)), Q.imaginary(x), ~Q.integer(x/(I*pi))),
    Rule(Q.real(exp(x)), Q.complex(x), Q.integer(im(x)/pi)),
    Rule(~Q.real(exp(x)), Q.complex(x), ~Q.integer(im(x)/pi),
         also=(Q.integer,)),
    Rule(Q.imaginary(exp(x)), Q.integer(2*x/(I*pi)), ~Q.integer(x/(I*pi))),
    Rule(~Q.imaginary(exp(x)), Q.real(x)),
    Rule(~Q.imaginary(exp(x)), Q.integer(x/(I*pi))),
    Rule(~Q.imaginary(exp(x)), Q.imaginary(x), ~Q.integer(2*x/(I*pi))),
    Rule(Q.hermitian(exp(x)), Q.hermitian(x)),
    Rule(Q.complex(exp(x)), Q.finite(x), also=(Q.finite,)),
    Rule(Q.complex(exp(x)), Q.complex(x)),
    Rule(Q.zero(exp(x)), Q.negative_infinite(x),
         also=(Q.finite, Q.real, Q.integer)),
    Rule(Q.positive_infinite(exp(x)), Q.positive_infinite(x),
         also=(Q.finite,)),
    Rule(Q.positive(exp(x)), Q.zero(x), also=(Q.real,)),
    Rule(Q.integer(exp(x)), Q.zero(x), also=(Q.rational, Q.algebraic)),
    Rule(~Q.rational(exp(x)), Q.rational(x), ~Q.zero(x), also=(Q.integer,)),
    Rule(~Q.algebraic(exp(x)), Q.algebraic(x), ~Q.zero(x)),

    # TODO: these are also used for a log(x, b) with two arguments which is
    # not evaluated, for which they are false: Q.positive(log(x, 1/2)) given
    # Q.positive(x - 1) is True.
    Rule(Q.real(log(x)), Q.positive(x)),
    Rule(~Q.real(log(x)), ~Q.positive(x)),
    # x - 1 is only built for a number: it raises for a vector.
    Rule(Q.positive(log(x)), Q.commutative(x), Q.positive(x - 1)),
    Rule(~Q.positive(log(x)), Q.commutative(x), Q.negative(x - 1)),
    Rule(~Q.positive(log(x)), ~Q.real(x)),
    Rule(~Q.imaginary(log(x)), Q.positive(x)),
    Rule(Q.complex(log(x)), Q.finite(x), ~Q.zero(x), also=(Q.finite,)),
    Rule(~Q.finite(log(x)), Q.infinite(x), also=(Q.complex,)),
    Rule(~Q.finite(log(x)), Q.zero(x), also=(Q.complex,)),
    Rule(Q.positive_infinite(log(x)), Q.positive_infinite(x)),
    Rule(~Q.negative_infinite(log(x))),
]

### Trigonometric functions

for f in (sin, cos):
    rules += [
        Rule(Q.real(f(x)), Q.real(x)),
        Rule(Q.hermitian(f(x)), Q.hermitian(x)),
        Rule(Q.complex(f(x)), Q.finite(x), also=(Q.finite,)),
        Rule(Q.complex(f(x)), Q.complex(x), also=(Q.finite,)),
    ]
for p in (Q.rational, Q.algebraic):
    for f in (sin, cos, tan, asin, atan):
        rules += [
            Rule(p(f(x)), Q.zero(x)),
            Rule(~p(f(x)), p(x), ~Q.zero(x)),
        ]
    for f in (cot, acot):
        rules += [Rule(~p(f(x)), p(x))]
    for f in (acos, log):
        rules += [
            Rule(p(f(x)), Q.commutative(x), Q.zero(x - 1)),
            Rule(~p(f(x)), p(x), ~Q.zero(x - 1)),
        ]
rules += Iff(Q.positive(atan(x)), Q.extended_positive(x))
rules += [
    Rule(Q.positive(asin(x)), Q.positive(x), Q.nonpositive(x - 1)),
    Rule(~Q.positive(asin(x)), Q.negative(x), Q.nonnegative(x + 1)),
    Rule(Q.positive(acos(x)), Q.commutative(x), Q.negative(x - 1),
         Q.nonnegative(x + 1)),
    Rule(Q.nonnegative(acos(x)), Q.commutative(x), Q.nonpositive(x - 1),
         Q.nonnegative(x + 1)),
    Rule(Q.real(acot(x)), Q.real(x)),
    Rule(~Q.real(acot(x)), Q.complex(x), ~Q.real(x)),
    Rule(Q.positive(acot(x)), Q.nonnegative(x)),
    Rule(Q.negative(acot(x)), Q.negative(x), also=(Q.positive,)),
    Rule(~Q.positive(acot(x)), ~Q.real(x)),
]

### Other functions

rules += [
    Rule(Q.extended_nonnegative(Abs(x)), Q.commutative(x),
         also=(Q.extended_real, Q.extended_negative, Q.negative_infinite,
               Q.negative, Q.imaginary)),
    Rule(Q.extended_positive(Abs(x)), Q.commutative(x), ~Q.zero(x),
         also=(Q.extended_nonzero,)),
    Rule(Q.nonnegative(Abs(x)), Q.finite(x),
         also=(Q.real, Q.imaginary, Q.complex, Q.finite)),
    Rule(Q.nonnegative(Abs(x)), Q.complex(x),
         also=(Q.real, Q.imaginary, Q.complex)),
    Rule(~Q.negative(Abs(x))),
    Rule(Q.integer(Abs(x)), Q.integer(x)),
    Rule(Q.even(Abs(x)), Q.even(x)),
    Rule(~Q.even(Abs(x)), Q.real(x), ~Q.even(x)),
    Rule(Q.even(re(x)), Q.even(x)),
    Rule(~Q.even(re(x)), Q.real(x), ~Q.even(x)),
    Rule(Q.even(im(x)), Q.real(x)),
    Rule(Q.finite(sign(x)), Q.commutative(x)),
    Rule(Q.positive(factorial(x)), Q.integer(x), Q.positive(x)),
]
rules += Iff(Q.zero(Abs(x)), Q.zero(x))
rules += [
    Rule(Q.positive(Abs(x)), Q.finite(x), ~Q.zero(x), also=(Q.nonzero,)),
    Rule(~Q.positive(Abs(x)), Q.zero(x)),
    Rule(~Q.nonzero(Abs(x)), Q.zero(x)),
    Rule(Q.positive_infinite(Abs(x)), Q.infinite(x),
         also=(Q.positive, Q.nonzero, Q.finite)),
]
for f in (re, im):
    rules += [
        Rule(Q.real(f(x)), Q.finite(x), also=(Q.complex,)),
        Rule(Q.real(f(x)), Q.complex(x), also=(Q.complex,)),
        Rule(~Q.imaginary(f(x))),
    ]
rules += [
    Rule(Q.zero(im(x)), Q.extended_real(x),
         also=(Q.real, Q.complex, Q.finite, Q.extended_real)),
    Rule(Q.extended_real(re(x)), Q.extended_real(x)),
]

### Predicates of the same object

# These say which predicates are worth asking about to decide another one.
rules += [
    Rule(Q.nonnegative(x), ~Q.negative(x), Q.real(x)),
    Rule(Q.nonpositive(x), ~Q.positive(x), Q.real(x)),
    Rule(~Q.nonzero(x), ~Q.real(x)),
    Rule(Q.nonzero(x), Q.real(x), ~Q.zero(x)),
    Rule(Q.zero(x), ~Q.nonzero(x), Q.real(x)),
    Rule(~Q.irrational(x), ~Q.real(x)),
    Rule(Q.irrational(x), Q.real(x), ~Q.rational(x)),
    Rule(~Q.irrational(x), Q.rational(x)),
    Rule(~Q.odd(x), ~Q.integer(x)),
    Rule(Q.odd(x), Q.integer(x), ~Q.even(x)),
    Rule(~Q.composite(x), ~Q.positive(x)),
    Rule(~Q.composite(x), ~Q.integer(x)),
    Rule(Q.composite(x), Q.positive(x), Q.integer(x), ~Q.prime(x), Q.ne(x, 1)),
    Rule(~Q.composite(x), Q.eq(x, 1)),
    Rule(~Q.transcendental(x), ~Q.complex(x)),
    Rule(Q.transcendental(x), Q.complex(x), ~Q.algebraic(x)),
    Rule(~Q.transcendental(x), Q.algebraic(x)),
    Rule(Q.hermitian(x), Q.real(x)),
    Rule(~Q.hermitian(x), ~Q.real(x), Q.commutative(x)),
    Rule(Q.antihermitian(x), Q.zero(x)),
    Rule(Q.antihermitian(x), Q.imaginary(x)),
    Rule(~Q.antihermitian(x), ~Q.zero(x), ~Q.imaginary(x), Q.commutative(x)),
    Rule(~Q.infinite(x), Q.finite(x)),
    Rule(Q.infinite(x), Q.commutative(x), ~Q.finite(x)),
    Rule(~Q.positive_infinite(x), Q.finite(x)),
    Rule(~Q.negative_infinite(x), Q.finite(x)),
    Rule(~Q.positive_infinite(x), Q.complex(x)),
    Rule(~Q.negative_infinite(x), Q.complex(x)),
]
for p, finite, infinite in (
        (Q.extended_positive, (Q.positive,), (Q.positive_infinite,)),
        (Q.extended_negative, (Q.negative,), (Q.negative_infinite,)),
        (Q.extended_nonzero, (Q.positive, Q.negative),
            (Q.positive_infinite, Q.negative_infinite)),
        (Q.extended_nonnegative, (Q.positive, Q.zero), (Q.positive_infinite,)),
        (Q.extended_nonpositive, (Q.negative, Q.zero), (Q.negative_infinite,)),
        (Q.extended_real, (Q.real, Q.positive),
            (Q.positive_infinite, Q.negative_infinite))):
    rules += [Rule(p(x), q(x)) for q in finite + infinite]
    rules += [Rule(~p(x), *[~q(x) for q in finite + infinite])]
