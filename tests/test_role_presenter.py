"""The role panel's state and transaction, without wx."""

import sys
import threading
import types

import pytest
from voice_binding_harness import bind_core
from waiting import HOLD_TIMEOUT, WAIT_TIMEOUT, stays_unset
from worldvoice_harness import (
	RecordingCore,
	create_f4_voices,
	init_policies,
	load_f4_voice_manager,
	load_presenter,
	settings_baseline,
)


@pytest.fixture
def env(monkeypatch):
	module = load_f4_voice_manager(monkeypatch)
	config = sys.modules["config"]
	conf = config.conf
	conf["WorldVoice"]["autoLanguageSwitching"].update(
		keepMainLocaleEngineConsistent=False,
		keepMainLocaleVoiceConsistent=False,
		keepMainLocaleParameterConsistent=False,
	)
	conf["WorldVoice"]["role"] = {"en": {"voice": "A:a"}}
	a, b = create_f4_voices(monkeypatch, config)
	# Real engine classes declare their engine; the harness base class does not.
	monkeypatch.setattr(type(a), "engine", "A")
	c = type(a)(type(a._state.spec)("c", "A:c", "A:c", "en", "A", "en"), a._binding)
	voices = {voice.name: voice for voice in (a, b, c)}
	manager = object.__new__(module.VoiceManager)
	init_policies(manager)
	manager.settings = a._binding.settings
	manager._instance_cache = dict(voices)
	manager.catalog = module.VoiceCatalog.from_specs(voice._state.spec for voice in voices.values())
	manager._default_voice_instance = a
	manager.get_voice_instance = voices.__getitem__
	manager.get_voice_capabilities = lambda name: types.SimpleNamespace(settings=frozenset())
	conf["speech"] = {"WorldVoice": {"voice": a.name}}
	switched = []

	def set_main_voice(name):
		switched.append(name)
		manager.default_voice_name = name
		conf["speech"]["WorldVoice"]["voice"] = name

	voice_settings = sys.modules[module.__package__.removesuffix(".voices") + ".runtime.voiceSettings"]
	presenter = load_presenter(monkeypatch, voice_settings)(
		manager,
		speechSection=lambda: conf["speech"]["WorldVoice"],
		setMainVoice=set_main_voice,
	)
	return types.SimpleNamespace(
		presenter=presenter,
		manager=manager,
		conf=conf,
		a=a,
		b=b,
		c=c,
		switched=switched,
		config=config,
	)


def test_parameter_preview_is_undone_by_discard(env):
	env.presenter.setParameterConsistency(True)
	env.presenter.setParameter(env.a.name, "rate", 72)
	assert (env.a.rate, env.b.rate) == (72, 72)
	env.presenter.discard()
	assert (env.a.rate, env.b.rate) == (50, 50)
	assert env.conf["WorldVoice"]["voices"] == {}


def test_set_variant_previews_and_discard_restores(env):
	before = env.b.variant
	env.presenter.setVariant(env.b.name, "v2")
	assert env.b.variant == "v2"
	env.presenter.discard()
	assert env.b.variant == before != "v2"


def test_a_parameter_without_consistency_changes_only_that_voice(env):
	assert env.presenter.keepParameters is False
	env.presenter.setParameter(env.b.name, "rate", 70)
	assert (env.a.rate, env.b.rate, env.c.rate) == (50, 70, 50)


def test_enabling_parameter_consistency_twice_keeps_the_first_snapshot(env):
	env.b.rate = 64
	env.presenter.setParameterConsistency(True)
	env.presenter.setParameter(env.a.name, "rate", 72)
	assert (env.b.rate, env.c.rate) == (72, 72)
	env.presenter.setParameterConsistency(True)
	assert env.presenter.keepParameters is True
	env.presenter.setParameterConsistency(False)
	# Back to the values from before the first enable, not the previewed ones.
	assert (env.b.rate, env.c.rate) == (64, 50)


def test_apply_without_a_speech_section_still_saves(env):
	# The presenter's speechSection reads conf["speech"]["WorldVoice"]: without it, it raises KeyError.
	del env.conf["speech"]
	env.a.rate = 72
	env.presenter.selectVoice("fr", env.b.name)
	env.presenter.setVoiceConsistency(True)
	env.presenter.apply()
	assert env.conf["WorldVoice"]["role"]["fr"] == {"voice": env.b.name}
	assert env.conf["WorldVoice"]["autoLanguageSwitching"]["keepMainLocaleVoiceConsistent"] is True
	assert env.conf["WorldVoice"]["voices"][env.a.name]["rate"] == 72
	assert "speech" not in env.conf


def test_unticking_parameter_consistency_restores_the_previewed_voices(env):
	env.b.rate = 64
	env.presenter.setParameterConsistency(True)
	assert env.b.rate == env.a.rate == 50
	env.presenter.setParameterConsistency(False)
	assert env.b.rate == 64
	env.presenter.apply()
	assert env.conf["WorldVoice"]["voices"][env.b.name]["rate"] == 64
	assert env.conf["WorldVoice"]["autoLanguageSwitching"]["keepMainLocaleParameterConsistent"] is False


def test_unticking_a_consistency_that_was_already_on_changes_nothing(env):
	env.conf["WorldVoice"]["autoLanguageSwitching"]["keepMainLocaleParameterConsistent"] = True
	env.presenter.discard()  # re-read pending flags from config
	env.b.rate = 64
	env.presenter.setParameterConsistency(False)
	assert env.b.rate == 64
	env.presenter.setParameterConsistency(True)
	assert env.b.rate == 50


def test_turning_parameter_consistency_off_stores_the_values_the_voices_have(env):
	# A voice loaded while the option is on follows the main voice without storing its values.
	# Turned off, the voices keep them, so a restart must find them too.
	env.a.rate = 72
	env.a.commit()
	env.conf["WorldVoice"]["autoLanguageSwitching"]["keepMainLocaleParameterConsistent"] = True
	env.manager.settings.set_inheritance(
		lambda spec: env.manager.parameter_consistency.inherited(env.manager.settings, env.a.name),
	)
	late = env.manager.settings.ensure(type(env.a._state.spec)("late", "A:late", "A:late", "en", "A", "en"))
	env.presenter.discard()  # re-read pending flags from config
	env.presenter.apply()
	assert "A:late" not in env.conf["WorldVoice"]["voices"]
	env.presenter.setParameterConsistency(False)
	env.presenter.apply()
	assert env.conf["WorldVoice"]["voices"]["A:late"] == {"rate": 72}
	env.manager.settings.reload("A:late")
	assert late.get("rate") == 72


@pytest.mark.parametrize("optional", [frozenset(), frozenset({"inflection", "rateBoost"})])
def test_apply_writes_nvdas_section_only_what_the_main_voice_supports(env, optional):
	env.manager.get_voice_capabilities = lambda name: types.SimpleNamespace(settings=optional)
	env.presenter.apply()
	section = env.conf["speech"]["WorldVoice"]
	assert set(section) == {"voice", "variant", "rate", "pitch", "volume", *optional}


def test_apply_gives_nvda_the_variant_of_a_main_voice_without_variants(env):
	# The synth offers NVDA the variant for every engine, so an engine without variants must not
	# leave the previous main voice's there.
	env.conf["speech"]["WorldVoice"]["variant"] = "old"
	env.presenter.apply()
	assert env.conf["speech"]["WorldVoice"]["variant"] == "default"


def test_engine_consistency_preview_cancel_and_apply(env):
	env.conf["WorldVoice"]["role"]["fr"] = {"voice": env.b.name}
	env.presenter.setEngineConsistency(True)
	assert env.manager.engine_consistency.preview is True
	assert [locale for locale, _ in env.presenter.locales()] == ["en"]
	assert env.conf["WorldVoice"]["role"]["fr"]["voice"] == env.b.name
	assert env.conf["WorldVoice"]["autoLanguageSwitching"]["keepMainLocaleEngineConsistent"] is False
	env.presenter.discard()
	assert env.manager.engine_consistency.preview is None
	assert [locale for locale, _ in env.presenter.locales()] == ["en", "fr"]
	env.presenter.setEngineConsistency(True)
	env.presenter.apply()
	assert env.conf["WorldVoice"]["autoLanguageSwitching"]["keepMainLocaleEngineConsistent"] is True
	# The other engine's role is kept, and only skipped while engine consistency is on.
	assert env.conf["WorldVoice"]["role"]["fr"] == {"voice": env.b.name}
	assert env.manager.get_voice_name_for_language("fr") == env.a.name
	env.presenter.discard()
	assert env.manager.engine_consistency.enabled is True
	assert env.manager.engine_consistency.preview is None


def test_apply_empties_a_legacy_full_locale_role(env):
	# A full-locale key (en_US) from before 2026-07-28 is not shown in the panel and would
	# shadow the panel's en role; OK empties it.
	env.conf["WorldVoice"]["role"]["en_US"] = {"voice": env.c.name}
	assert env.manager.get_voice_name_for_language("en_US") == env.c.name
	env.presenter.apply()
	assert env.conf["WorldVoice"]["role"] == {"en": {"voice": env.a.name}, "en_US": {"voice": ""}}
	assert env.manager.get_voice_name_for_language("en_US") == env.a.name


def keep_engine_saved(env):
	env.conf["WorldVoice"]["autoLanguageSwitching"]["keepMainLocaleEngineConsistent"] = True
	env.presenter.discard()  # re-read pending flags from config


def test_apply_keeps_an_untouched_role_of_another_engine(env):
	keep_engine_saved(env)
	env.conf["WorldVoice"]["role"]["fr"] = {"voice": env.b.name}
	# The panel lists only the main engine's voices, so fr shows no selection.
	assert env.presenter.voices("fr") == []
	assert env.presenter.selectedVoice("fr") == env.b.name
	env.presenter.selectVoice("en", env.c.name)
	env.presenter.apply()
	assert env.conf["WorldVoice"]["role"] == {"en": {"voice": env.c.name}, "fr": {"voice": env.b.name}}


def test_apply_writes_only_the_changed_locales(env):
	keep_engine_saved(env)
	env.conf["WorldVoice"]["role"]["fr"] = {"voice": env.b.name}
	env.presenter.selectVoice("fr", "")
	env.presenter.apply()
	assert env.conf["WorldVoice"]["role"] == {"en": {"voice": env.a.name}, "fr": {"voice": ""}}
	assert env.presenter.selectedVoice("fr") == ""


def test_discard_after_apply_rereads_saved_flags(env):
	env.presenter.setEngineConsistency(True)
	env.presenter.apply()
	assert env.manager.engine_consistency.preview is None
	env.presenter.setEngineConsistency(False)
	assert env.manager.engine_consistency.preview is False
	env.presenter.discard()
	assert env.manager.engine_consistency.preview is None
	assert env.presenter.keepEngine is True


def test_late_voice_is_restored_on_discard(env):
	late = env.manager.settings.ensure(
		type(env.a._state.spec)("late", "Fake:late", "Fake:late", "en", "Fake", "en"),
	)
	late.update(rate=81)
	env.b.rate = 72
	env.presenter.discard()
	assert late.get("rate") == 50
	assert env.b.rate == 50
	assert env.conf["WorldVoice"]["voices"] == {}


def test_apply_rebases_voice_and_role_edit_state(env):
	env.a.rate = 72
	env.b.rate = 64
	env.presenter.selectVoice("fr", env.b.name)
	env.presenter.apply()
	assert env.conf["WorldVoice"]["voices"][env.b.name]["rate"] == 64
	assert env.conf["WorldVoice"]["role"]["fr"] == {"voice": env.b.name}
	env.a.rate = 81
	env.b.rate = 90
	env.presenter.selectVoice("fr", "")
	env.presenter.discard()
	assert (env.a.rate, env.b.rate) == (72, 64)
	assert env.conf["WorldVoice"]["role"]["fr"] == {"voice": env.b.name}
	assert env.presenter.selectedVoice("fr") == env.b.name


def test_main_locale_voice_consistency_switches_then_mirrors_new_voice(env):
	env.conf["WorldVoice"]["role"]["fr"] = {"voice": env.b.name}
	env.presenter.setVoiceConsistency(True)
	env.presenter.selectVoice("en", env.c.name)
	env.c.rate = 72
	env.presenter.apply()
	assert env.switched == [env.c.name]
	assert env.manager.default_voice_name == env.c.name
	assert env.conf["speech"]["WorldVoice"]["voice"] == env.c.name
	assert env.conf["speech"]["WorldVoice"]["rate"] == 72  # D4: mirrored from the new main voice
	assert env.conf["WorldVoice"]["role"] == {"en": {"voice": env.c.name}, "fr": {"voice": env.b.name}}

	env.presenter.apply()
	assert env.switched == [env.c.name]

	env.presenter.selectVoice("en", env.a.name)
	env.presenter.selectVoice("fr", "")
	env.c.rate = 81
	env.presenter.discard()
	assert env.c.rate == 72
	assert env.manager.default_voice_name == env.c.name
	assert env.conf["WorldVoice"]["role"] == {"en": {"voice": env.c.name}, "fr": {"voice": env.b.name}}


def test_save_failure_writes_nothing_else_and_keeps_pending(env, monkeypatch):
	env.presenter.selectVoice("fr", env.b.name)
	env.presenter.setEngineConsistency(True)
	env.a.rate = 72

	def fail_save(*args):
		raise OSError("save failed")

	monkeypatch.setattr(env.manager.settings._repository, "save", fail_save)
	speech_before = dict(env.conf["speech"]["WorldVoice"])
	with pytest.raises(OSError, match="save failed"):
		env.presenter.apply()
	assert env.a.rate == 72
	assert settings_baseline(env.a, "rate") == 50
	assert env.conf["WorldVoice"]["role"] == {"en": {"voice": env.a.name}}
	assert env.conf["WorldVoice"]["autoLanguageSwitching"]["keepMainLocaleEngineConsistent"] is False
	assert env.conf["speech"]["WorldVoice"] == speech_before
	assert env.presenter.selectedVoice("fr") == env.b.name
	env.presenter.discard()
	assert env.a.rate == 50
	assert env.manager.engine_consistency.enabled is False
	assert env.manager.engine_consistency.preview is None


def test_a_failed_save_leaves_the_parameter_flag_unsaved(env, monkeypatch):
	env.presenter.setParameterConsistency(True)

	def fail_save(*args):
		raise OSError("save failed")

	monkeypatch.setattr(env.manager.settings._repository, "save", fail_save)
	env.a.rate = 72
	with pytest.raises(OSError, match="save failed"):
		env.presenter.apply()
	assert env.conf["WorldVoice"]["autoLanguageSwitching"]["keepMainLocaleParameterConsistent"] is False


def test_a_second_apply_writes_only_new_choices(env):
	env.presenter.selectVoice("fr", env.b.name)
	env.presenter.apply()
	env.conf["WorldVoice"]["role"]["fr"]["voice"] = env.c.name
	assert env.presenter.selectedVoice("fr") == env.c.name
	env.presenter.apply()
	assert env.conf["WorldVoice"]["role"]["fr"]["voice"] == env.c.name


def test_unticking_after_apply_keeps_the_applied_values(env):
	env.presenter.setParameterConsistency(True)
	env.presenter.setParameter(env.a.name, "rate", 72)
	env.presenter.apply()
	env.presenter.setParameterConsistency(False)
	assert (env.a.rate, env.b.rate) == (72, 72)


def test_apply_previews_consistency_before_saving(env):
	env.presenter.setParameterConsistency(True)
	env.a.rate = 66  # edited after the preview, e.g. via the main synth
	env.presenter.apply()
	assert env.conf["WorldVoice"]["voices"][env.b.name]["rate"] == 66
	env.b.rate = 90
	env.presenter.discard()
	assert env.b.rate == 66


def test_queries_go_through_the_manager(env):
	env.manager.get_voice_capabilities = lambda key: types.SimpleNamespace(
		settings={"rateBoost", "inflection"},
	)
	env.manager.get_voice_variants = lambda key: ({"id": "bright", "name": "Bright"},)
	assert env.presenter.capabilities(env.a.name) == {"rateBoost", "inflection"}
	assert env.presenter.variants(env.a.name) == ["default", "bright"]
	assert env.presenter.voices("en") == [(env.a.name, env.a.name), (env.c.name, env.c.name)]
	assert env.presenter.selectedVoice("en") == env.a.name
	assert env.presenter.selectedVoice("fr") == ""


def test_select_voice_copies_main_parameters_atomically(env, monkeypatch):
	env.a.updateSettings(rate=72, pitch=61, volume=73, inflection=44, rateBoost=True)
	core = RecordingCore()
	bind_core(core, env.a, env.b)
	env.presenter.setParameterConsistency(True)
	rate_written, release_copy, worker_done = threading.Event(), threading.Event(), threading.Event()
	errors = []
	original_update = env.b._state.update

	def gated_update(**values):
		with env.b._state._lock:
			original_update(**values)
			if values.get("rate") == 72 and not rate_written.is_set():
				rate_written.set()
				release_copy.wait(HOLD_TIMEOUT)

	env.b.rate = 10
	monkeypatch.setattr(env.b._state, "update", gated_update)

	def activate_b():
		try:
			env.b._binding.session.activate(env.b.name)
		except Exception as error:  # noqa: BLE001 - collected and asserted in the test thread
			errors.append(error)
		finally:
			worker_done.set()

	ui_thread = threading.Thread(target=lambda: env.presenter.selectVoice("fr", env.b.name))
	worker_thread = threading.Thread(target=activate_b)
	ui_thread.start()
	try:
		assert rate_written.wait(WAIT_TIMEOUT)
		worker_thread.start()
		stays_unset(worker_done, message="worker observed settings during the UI copy")
	finally:
		release_copy.set()
		ui_thread.join(WAIT_TIMEOUT)
		if worker_thread.ident is not None:
			worker_thread.join(WAIT_TIMEOUT)
	assert errors == []


def test_preview_b_while_a_is_playing_then_discard_restores_next_segment(env):
	a, b = env.a, env.b

	class BlockingCore(RecordingCore):
		def __init__(self):
			super().__init__()
			self.entered = threading.Event()
			self.release = threading.Event()

		def speak(self, text):
			super().speak(text)
			self.entered.set()
			self.release.wait(HOLD_TIMEOUT)

	core = BlockingCore()
	bind_core(core, a, b)
	a._binding.session.activate(a.name)
	playback = threading.Thread(target=core.speak, args=("A is speaking",))
	playback.start()
	assert core.entered.wait(WAIT_TIMEOUT)
	current_writes = list(core.writes)
	try:
		env.presenter.setParameterConsistency(True)
		env.presenter.setParameter(b.name, "rate", 72)
		assert (a.rate, b.rate) == (72, 72)
		assert playback.is_alive()
		assert core.spoken == ["A is speaking"]
		assert core.writes == current_writes
	finally:
		core.release.set()
		playback.join(WAIT_TIMEOUT)
	assert not playback.is_alive()
	b._binding.session.activate(b.name)
	assert (core.voice, core.rate) == ("b", 72)
	env.presenter.discard()
	assert (a.rate, b.rate) == (50, 50)
	b._binding.session.activate(b.name)
	assert (core.voice, core.rate) == ("b", 50)


def test_unticking_restores_voices_loaded_during_the_preview(env):
	env.presenter.setParameterConsistency(True)
	late = env.manager.settings.ensure(type(env.a._state.spec)("late", "A:late", "A:late", "en", "A", "en"))
	env.presenter.setParameter(env.a.name, "rate", 72)
	assert late.get("rate") == 72
	env.presenter.setParameterConsistency(False)
	assert late.get("rate") == 50
	assert env.a.rate == 50


def test_closing_the_panel_drops_an_unsaved_engine_preview(env):
	env.presenter.setEngineConsistency(True)
	env.presenter.close()
	assert env.manager.engine_consistency.preview is None
