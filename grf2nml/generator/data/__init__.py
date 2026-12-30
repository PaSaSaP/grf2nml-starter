"""Vendored reference tables used by the generator.

Most files are parsed with :mod:`ast` and are never executed at runtime.
``global_constants.py`` is also imported directly by Action79 handling to keep
its raw constant-name/value mapping.  All data live inside the package so the
generator does not depend on the separate ``external_doc`` directory.
"""
