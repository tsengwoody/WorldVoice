"""Engines declare what they can do; nothing proves it by reflection or shares state on classes."""

from source_rules import addon_files, class_state_findings


def test_engine_classes_hold_no_shared_core_or_session():
	assert class_state_findings(addon_files()) == []
