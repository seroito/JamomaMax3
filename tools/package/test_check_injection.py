# SPDX-License-Identifier: BSD-3-Clause
# SPDX-FileCopyrightText: 2026 The Jamoma Group, http://jamoma.org
"""Tests for check_injection.py and check_workflow.py, and both checks on this repository
(run with `python3 -m unittest discover -s tools/package`)."""

import contextlib
import glob
import importlib.util
import io
import os
import unittest

import check_injection


def quiet(function, *args):
    with contextlib.redirect_stdout(io.StringIO()) as out:
        result = function(*args)
    return result, out.getvalue()


class CheckInjection(unittest.TestCase):
    """No hidden instructions, planted commands or unpinned actions in the tracked files."""

    def test_the_tool_passes_its_own_tests(self):
        self.assertEqual(*self.zero(check_injection.self_test))

    def test_this_repository(self):
        self.assertEqual(*self.zero(check_injection.main, ["--tracked"]))

    @staticmethod
    def zero(function, *args):
        result, out = quiet(function, *args)
        return result, 0, out


@unittest.skipUnless(importlib.util.find_spec("yaml"), "PyYAML is not installed")
class CheckWorkflow(unittest.TestCase):
    """The workflows have none of the mistakes that fail silently."""

    def test_this_repository(self):
        import check_workflow

        files = glob.glob(os.path.join(check_injection.REPO, ".github", "workflows", "*.yml"))
        self.assertGreater(len(files), 0)
        for path in files:
            result, out = quiet(check_workflow.check, path)
            self.assertEqual(result, 0, out)


if __name__ == "__main__":
    unittest.main()
