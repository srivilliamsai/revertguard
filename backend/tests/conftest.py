import pytest
from revertguard.service import RecoveryService
from revertguard.store import Store


def pytest_addoption(parser):
    parser.addoption(
        "--update-characterization",
        action="store_true",
        help="Explicitly recapture local API characterization baselines for review.",
    )


@pytest.fixture
def service(tmp_path):
    return RecoveryService(Store(str(tmp_path / "test.sqlite3")))
