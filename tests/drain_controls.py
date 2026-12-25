"""VE and Cerence as engines of the drain composition (runtime_drain_integration_harness.py)."""

from functools import partial
from types import SimpleNamespace

from runtime_drain_integration_harness import EngineControl
from waiting import HOLD_TIMEOUT
from worldvoice_cancel_wrapper_harness import (
	emit,
	fake_parameters,
	load_real_driver_with_native_stubs,
	real_player,
)


class VocalizerControl(EngineControl):
	native_without_text = frozenset({"index", "break"})

	@classmethod
	def open(cls, engine, monkeypatch, shared):
		env = load_real_driver_with_native_stubs(
			monkeypatch,
			engine,
			rt=shared["rt"],
			voice_base=shared["voice_base"],
			commands=shared["commands"],
			property_setters=True,
		)
		env.commands = shared["commands"]
		fake_parameters(env, monkeypatch)
		monkeypatch.setattr(env.native, "getSpeechDBList", lambda *args: ["default"])
		if engine == "VE":
			# A second VE voice lets a request switch voices within one engine.
			voices = [SimpleNamespace(szVoiceName=name) for name in (b"fake", b"fake2")]
			monkeypatch.setattr(env.native, "getVoiceList", lambda language: voices)
		monkeypatch.setattr(env.native, "close", lambda *args: None)
		monkeypatch.setattr(env.native, "terminate", lambda: None)
		env.core = env.new_core()
		env.core._veCallbackHandler._ensureSonicStream = lambda: False
		return cls(engine, env, env.module, env.original_driver, env.core, real_player(env.core), monkeypatch)

	def _hold_native(self, monkeypatch):
		def speak(instance, text):
			call = self._start(instance, text)
			assert call.release.wait(HOLD_TIMEOUT), "Vocalizer native result was never released"
			indexes = self.indexes(call)
			options = {"index": indexes[0]} if indexes else {}
			emit(self.env, instance, payload=b"pcm-tail", **options)

		monkeypatch.setattr(self.env.native, "processText2Speech", speak)

	def native_voice(self, call):
		return call.instance.pHandleData


OPENERS = {engine: partial(VocalizerControl.open, engine) for engine in ("VE", "Cerence")}
