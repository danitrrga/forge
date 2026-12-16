"""The one test the kit's first commit carries, so CI's `uv run pytest` collects something (pytest
exits 5 on none). Replace it with the project's own."""


def test_the_test_runner_runs():
    assert 1 + 1 == 2
