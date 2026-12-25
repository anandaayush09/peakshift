import pytest

from smartmeters.licences import allowed


@pytest.mark.parametrize(
    "licence, ok",
    [
        ("MIT", True),
        ("BSD-3-Clause AND 0BSD AND CC0-1.0", True),
        ("Apache-2.0 OR GPL-3.0", True),
        ("Mozilla Public License 2.0 (MPL 2.0)", True),
        ("GPL-3.0-only", False),
        ("MIT AND LGPL-3.0", False),
        ("(MIT OR GPL-3.0) AND GPL-2.0", False),
        ("Proprietary", False),
        ("", False),
    ],
)
def test_which_licences_pass(licence, ok):
    assert allowed(licence) is ok
