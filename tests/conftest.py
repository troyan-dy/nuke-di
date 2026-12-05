import pytest

pytest_plugins = ["pytester"]

pytest.register_assert_rewrite("tests.sequences")
