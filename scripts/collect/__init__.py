"""Readers for agents-wrapped.

Each reader turns one tool's local files into a plain dict of events and
counters (see ``common.new_source``). ``metrics`` turns those dicts into
``stats.json`` and ``digest.json``. Standard library only, Python 3.9+.
"""
