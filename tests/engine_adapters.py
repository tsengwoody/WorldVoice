"""RHVoice, VE and Cerence as adapters of the engine contract tests (engine_contract_harness.py)."""

from threading import Event

from engine_contract_harness import EngineAdapter, fresh_lifecycle_module
from rhvoice_drain_harness import finish as finish_rhvoice, load_rhvoice
from waiting import HOLD_TIMEOUT
from worldvoice_cancel_wrapper_harness import Token, emit, load_real_driver_with_native_stubs, real_player


class RHVoiceAdapter(EngineAdapter):
	engine = "RHVoice"
	audio_modes = (("default", True), ("wasapi", True), ("unknown", True))

	def open(self, monkeypatch, tmp_path):
		fresh_lifecycle_module(monkeypatch)
		env = load_rhvoice(monkeypatch, tmp_path)
		self.bind(env, env.driver)

	def complete(self):
		self.env.native.wait_call()
		self.env.native.release()

	def native_call_count(self):
		return len(self.env.native.calls)

	def _player(self):
		return self.core._SynthDriver__player

	def close(self):
		finish_rhvoice(self.env)


class _NuanceAdapter(EngineAdapter):
	pause_after_terminate = RuntimeError

	@property
	def outer(self):
		return self.env.module

	def open(self, monkeypatch, tmp_path):
		fresh_lifecycle_module(monkeypatch)
		env = load_real_driver_with_native_stubs(monkeypatch, self.engine)
		core = env.new_core()
		env.core = core
		core._veCallbackHandler._ensureSonicStream = lambda: False
		monkeypatch.setattr(env.original_driver.synthIndexReached, "notify", lambda **kwargs: None)
		monkeypatch.setattr(env.original_driver.synthDoneSpeaking, "notify", lambda **kwargs: None)
		# The fake SDK has no native resources to release on terminate.
		monkeypatch.setattr(env.native, "close", lambda instance: None)
		monkeypatch.setattr(env.native, "terminate", lambda: None)
		self.idle_release = Event()
		real_player(core).idle = lambda: self.idle_release.wait(HOLD_TIMEOUT)
		real_player(core).stop = self.idle_release.set
		self.calls = []

		def native(instance, text):
			self.calls.append(text)
			emit(env, instance)

		monkeypatch.setattr(env.native, "processText2Speech", native)
		self.bind(env, core)

	def new_token(self):
		return Token()

	def complete(self):
		self.idle_release.set()

	def native_call_count(self):
		return len(self.calls)

	def _player(self):
		return real_player(self.core)

	def close(self):
		self.idle_release.set()
		self.core.terminate()


class VEAdapter(_NuanceAdapter):
	engine = "VE"


class CerenceAdapter(_NuanceAdapter):
	engine = "Cerence"
