"""The engine wrappers keep the contract of engine_contract.py."""

import os

import pytest
from addon_loader import REF
from engine_contract import *
from engine_contract_harness import EspeakAdapter, OneCoreAdapter, SAPI5Adapter, nvda_driver_folders
from nvda_releases import WORKING_TREE

ADAPTERS = {
	"OneCore": OneCoreAdapter,
	"SAPI5": SAPI5Adapter,
	"Espeak": EspeakAdapter,
}


@pytest.fixture(params=ADAPTERS.values(), ids=ADAPTERS)
def engine(request, monkeypatch, tmp_path):
	adapter = request.param()
	adapter.open(monkeypatch, tmp_path)
	yield adapter
	adapter.close()


def test_the_drivers_are_those_of_the_chosen_release(engine):
	release = os.environ.get("WORLDVOICE_NVDA_RELEASE") or WORKING_TREE
	working_tree = str(REF / "nvda/source/synthDrivers")
	folder = working_tree if release == WORKING_TREE else f"release-{release}/synthDrivers"
	assert nvda_driver_folders(engine) == {folder}
