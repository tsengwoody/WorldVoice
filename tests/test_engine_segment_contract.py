"""The engine wrappers keep the contract of engine_contract.py."""

import pytest
from engine_adapters import CerenceAdapter, RHVoiceAdapter, VEAdapter
from engine_contract import *
from engine_contract_harness import EspeakAdapter, OneCoreAdapter, SAPI5Adapter

ADAPTERS = {
	"VE": VEAdapter,
	"Cerence": CerenceAdapter,
	"OneCore": OneCoreAdapter,
	"RHVoice": RHVoiceAdapter,
	"SAPI5": SAPI5Adapter,
	"Espeak": EspeakAdapter,
}


@pytest.fixture(params=ADAPTERS.values(), ids=ADAPTERS)
def engine(request, monkeypatch, tmp_path):
	adapter = request.param()
	adapter.open(monkeypatch, tmp_path)
	yield adapter
	adapter.close()
