"""Default test runs never require a live legacy database."""

import pytest


def pytest_addoption(parser):
    parser.addoption(
        "--legacy-db",
        action="store_true",
        default=False,
        help="Opt in to PostgreSQL integration tests.",
    )


def pytest_collection_modifyitems(config, items):
    if config.getoption("--legacy-db"):
        return
    marker = pytest.mark.skip(reason="Legacy database tests require --legacy-db")
    for item in items:
        if "legacy_db" in item.keywords:
            item.add_marker(marker)
