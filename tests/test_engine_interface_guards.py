"""Engines declare what they can do; nothing proves it by reflection or shares state on classes."""

from source_rules import ENGINES_KEPT_ELSEWHERE, addon_files, class_state_findings, without_engines


def test_engine_classes_hold_no_shared_core_or_session():
	assert class_state_findings(without_engines(addon_files(), ENGINES_KEPT_ELSEWHERE)) == []
