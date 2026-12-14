import pytest

from mandate.engine import Mandate
from mandate.ledger import Ledger
from mandate.world import World


@pytest.fixture(scope="session")
def world():
    return World.load()


@pytest.fixture
def ledger(tmp_path):
    return Ledger(tmp_path / "receipts.jsonl")


@pytest.fixture(scope="session")
def engine(world, tmp_path_factory):
    return Mandate(world, ledger=Ledger(tmp_path_factory.mktemp("l") / "r.jsonl"))
