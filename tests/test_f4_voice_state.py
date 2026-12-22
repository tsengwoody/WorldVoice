import sys

from voice_binding_harness import bind_core
from worldvoice_harness import RecordingCore, create_f4_voices, load_f4_voice_manager


def activate(voice):
	return voice._binding.session.activate(voice.name)


def _voices(monkeypatch):
	load_f4_voice_manager(monkeypatch)
	config = sys.modules["config"]
	return create_f4_voices(monkeypatch, config), config


def test_worker_activation_uses_one_snapshot_per_segment(monkeypatch):
	(a, _), _ = _voices(monkeypatch)
	core = RecordingCore()
	bind_core(core, a)
	activate(a)
	first_count = len(core.writes)
	assert first_count > 0
	activate(a)
	assert len(core.writes) == first_count
	a.rate = 72
	# Activation reads one immutable snapshot; an edit during apply is deferred.
	original_apply = a.applyEngineSettings

	def edit_during_apply(core, snapshot):
		a.rate = 81
		original_apply(core, snapshot)

	a.applyEngineSettings = edit_during_apply
	activate(a)
	assert core.rate == 72
	activate(a)
	assert core.rate == 81
	# The two re-applies of the same voice write every setting but not the voice again.
	assert len(core.writes) == first_count * 3 - 2
	assert [write for write in core.writes if write[0] == "voice"] == [("voice", a.id)]
