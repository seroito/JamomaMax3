# SPDX-License-Identifier: BSD-3-Clause
# SPDX-FileCopyrightText: 2026 The Jamoma Group, http://jamoma.org
"""Tests for check_method_types.py, and the check itself on this repository's sources
(run with `python3 -m unittest discover -s tools/package`)."""

import contextlib
import io
import os
import unittest

import check_method_types

REPOSITORY = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class CheckMethodTypes(unittest.TestCase):
    """Handlers registered with class_addmethod() take what Max passes them."""

    def test_the_rules_find_the_known_faults(self):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            result = check_method_types.self_test()
        self.assertEqual(result, 0, out.getvalue())

    def test_the_handlers_of_the_externals_match_their_registration(self):
        handlers = 0
        for path in check_method_types.source_files([os.path.join(REPOSITORY, d) for d in ("externals", "core")]):
            with open(path, encoding="utf-8", errors="replace") as f:
                problems, checked, _ = check_method_types.check_code(check_method_types.strip_comments(f.read()))
            handlers += checked
            self.assertEqual([p for p in problems if p[0] == "ERROR"], [], path)
        self.assertGreater(handlers, 0, "no class_addmethod() found: wrong folder?")


if __name__ == "__main__":
    unittest.main()
