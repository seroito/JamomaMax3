# SPDX-License-Identifier: BSD-3-Clause
# SPDX-FileCopyrightText: 2026 The Jamoma Group, http://jamoma.org
"""Tests for check_links.py and patcher_text.py, and the link check itself on this repository's package
(run with `python3 -m unittest discover -s tools/package`)."""

import contextlib
import io
import os
import unittest

import check_links
import patcher_text

PACKAGE = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "package")

# The source named in a licence notice, with the day it was read: a notice is not changed when the page is gone.
NOTICES = ("tecgraf.puc-rio.br/~mgattass",)


class CheckLinks(unittest.TestCase):
    """No link of the package leads to a page known to be gone, or to a missing file."""

    def test_the_tools_pass_their_own_tests(self):
        for tool in (check_links, patcher_text):
            with contextlib.redirect_stdout(io.StringIO()) as out:
                result = tool.self_test()
            self.assertEqual(result, 0, out.getvalue())

    def test_no_dead_links_in_the_package(self):
        web, problems = check_links.scan([PACKAGE], check_links.known(check_links.KNOWN)["dead"])
        self.assertGreater(len(web), 0, "no web address found: wrong folder?")
        self.assertEqual([p for p in problems if not any(n in p for n in NOTICES)], [])


if __name__ == "__main__":
    unittest.main()
