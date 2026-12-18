"""
The rules from which ``ask`` proves predicates, and the engine which answers
queries from them.

The rules are written in ``numbers`` and ``matrices``, in the language of
``compiler``, which compiles them into ``numbers_generated`` and
``matrices_generated``. Run ``bin/ask_update.py`` after a change.

A query is answered in three parts. ``reading`` finds what is known from the
start, from the assumptions and from each expression. ``dispatch`` works out
which rules and handlers to try for each class of expressions. ``search``
tries them, chaining backwards from the query.
"""
