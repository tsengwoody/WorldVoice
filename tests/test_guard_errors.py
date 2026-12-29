"""guardErrors keeps a failing settings handler from reaching wx and tells the user."""

import pytest
from ui_harness import load_utils


@pytest.fixture
def env(monkeypatch):
	return load_utils(monkeypatch)


def guarded(env, body, callback=None):
	class Panel:
		@env.module.guardErrors(callback=callback)
		def onChange(self, *args, **kwargs):
			return body(*args, **kwargs)

	return Panel()


def test_a_failing_callback_is_logged_not_raised(env):
	def fail():
		raise RuntimeError("handler")

	def broken_callback(panel):
		raise RuntimeError("callback")

	guarded(env, fail, callback=broken_callback).onChange()

	assert [entry[1] for entry in env.logged] == [
		"Unhandled exception in guarded.<locals>.Panel.onChange",
		"Error in guard_errors callback",
	]
	assert len(env.shown) == 1


def test_without_a_callback_only_the_message_is_shown(env):
	def fail():
		raise RuntimeError("handler")

	guarded(env, fail).onChange()
	assert len(env.shown) == 1


def test_an_extra_text_follows_the_error_in_the_same_message(env):
	env.module.reportError(RuntimeError("busy"))
	env.module.reportError(RuntimeError("busy"), "Check the settings.")
	(plain, *_), (extended, *_) = env.shown
	assert "Details: busy" in plain
	assert extended == plain + "\n\nCheck the settings."


def test_interrupts_are_not_trapped(env):
	def interrupt():
		raise KeyboardInterrupt

	with pytest.raises(KeyboardInterrupt):
		guarded(env, interrupt).onChange()
	assert env.shown == []
