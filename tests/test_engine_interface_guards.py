"""Engines declare what they can do; nothing proves it by reflection or shares state on classes."""

import re

from source_rules import UNTRACKED_ENGINES, addon_files, without_engines

_TARGETS = r"(?:cls|Voice|voice_class|_voice_class|voiceClass|_voiceClass|voiceInstance|type\([^)]*\))"
_STATE = r"(?:core|session|_runtime_binding)"
CLASS_STATE = re.compile(
	rf"\b{_TARGETS}\.{_STATE}\s*=[^=]"
	rf"|\bsetattr\(\s*{_TARGETS}\s*,\s*[\"']{_STATE}[\"']",
)


def class_state_findings(files):
	"""Each line that keeps a core, a session or a binding on a voice class."""
	return [
		f"{name}:{number}: {line.strip()}"
		for name, path in files.items()
		for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
		if CLASS_STATE.search(line)
	]


def test_engine_classes_hold_no_shared_core_or_session():
	assert class_state_findings(without_engines(addon_files(), UNTRACKED_ENGINES)) == []
