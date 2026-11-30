"""Verify the world selected by the integration runner through a fresh login."""

import os


def test_fixture_temple(connect):
    conn = connect("Test Four")
    selected = os.environ.get("JAMERA_TEST_WORLD")
    if selected == "small":
        assert tuple(conn.position) == (128, 128, 7)
    elif selected == "full":
        # A nearby wandering NPC can occupy the Thais temple square.
        assert abs(conn.position.x - 32369) <= 2
        assert abs(conn.position.y - 32241) <= 2
        assert conn.position.z == 7
    else:
        # Direct pytest against an existing stack can use either world.
        assert conn.position.z == 7
