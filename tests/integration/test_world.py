"""Verify the world selected by the integration runner through a fresh login."""

import os


def test_fixture_temple(connect):
    conn = connect("Test Four")
    if os.environ.get("JAMERA_TEST_WORLD", "small") == "small":
        assert tuple(conn.position) == (128, 128, 7)
    else:
        # Town 3 temple in the shipped world.
        assert tuple(conn.position) == (32369, 32240, 7)
