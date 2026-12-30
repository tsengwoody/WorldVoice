"""guardErrors keeps a failing settings handler from reaching wx and tells the user."""

import pytest
from ui_harness import load_utils


@pytest.fixture
def env(monkeypatch):
	return load_utils(monkeypatch)


def guarded(env, body):
	class Panel:
		@env.module.guardErrors
		def onChange(self, *args, **kwargs):
			return body(*args, **kwargs)

	return Panel()


def test_a_failing_handler_is_logged_and_shown_once(env):
	def fail():
		raise RuntimeError("handler")

	guarded(env, fail).onChange()

	assert [entry[1] for entry in env.logged] == ["Unhandled exception in guarded.<locals>.Panel.onChange"]
	((message, *_),) = env.shown
	assert "Details: handler" in message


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
