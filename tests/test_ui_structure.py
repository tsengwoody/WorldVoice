"""The settings UI shares one path for each concern and uses only public driver hooks."""

import ast

import pytest
from addon_loader import ADDON, WORLDVOICE
from mutation_support import running_under_mutmut

PLUGIN = ADDON / "globalPlugins/WorldVoice"
PIPELINE_PANEL = PLUGIN / "panels/pipeline.py"
VOICE_PANEL = WORLDVOICE / "ui/voicePanel.py"
UI_CONTROLS = WORLDVOICE / "ui/controls.py"


def class_source(path, name):
	source = path.read_text(encoding="utf-8")
	tree = ast.parse(source)
	(node,) = [n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == name]
	return node, ast.get_source_segment(source, node)


def method(path, cls, name):
	node, _ = class_source(path, cls)
	(function,) = [n for n in node.body if isinstance(n, ast.FunctionDef) and n.name == name]
	return function


def test_ui_uses_only_public_driver_hooks():
	# rglob: a subpackage of the global plugin is settings UI too.
	for path in (ADDON / "globalPlugins/WorldVoice").rglob("*.py"):
		source = path.read_text(encoding="utf-8")
		assert "._voiceManager" not in source and ".uwv =" not in source, str(path.relative_to(ADDON))


def test_the_plugin_leaves_the_state_of_a_voice_to_the_store():
	# The store reads and writes each voice in one step under its lock (remember and restore).
	for path in PLUGIN.rglob("*.py"):
		source = path.read_text(encoding="utf-8")
		assert ".state(" not in source and ".baseline(" not in source, str(path.relative_to(ADDON))


def called_names(node):
	return {n.func.id for n in ast.walk(node) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}


def referred_names(path):
	tree = ast.parse(path.read_text(encoding="utf-8"))
	return {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)} | {
		alias.asname or alias.name
		for n in ast.walk(tree)
		if isinstance(n, (ast.Import, ast.ImportFrom))
		for alias in n.names
	}


def test_panels_apply_dependencies_through_one_path():
	# The depends_on loop and the controller read live in ui/controls.py; each panel passes in
	# only its own lookups, and no other module of the settings UI reads dependencies itself.
	for path in [*PLUGIN.rglob("*.py"), VOICE_PANEL]:
		assert referred_names(path) & {"dependentStates", "ABSENT", "selectedValue"} == set(), path.name
	panels = {PIPELINE_PANEL: "SpeechPipelinePanel", VOICE_PANEL: "WorldVoiceVoiceSettingsPanel"}
	for path, cls in panels.items():
		apply = method(path, cls, "_applyDependencies")
		assert "applyDependencies" in called_names(apply), path.name
		# ast.comprehension covers list, set and dict comprehensions and generator expressions.
		loops = (ast.For, ast.AsyncFor, ast.While, ast.comprehension)
		assert not any(isinstance(n, loops) for n in ast.walk(apply)), path.name
		assert "readControl" in called_names(method(path, cls, "_readController")), path.name


# mutmut's rewritten copy imports its own trampoline into every mutated module; the guard judges
# the source, as the hygiene guards do, so it stands aside on that copy.
@pytest.mark.skipif(running_under_mutmut(), reason="mutmut's copy imports mutmut")
def test_ui_controls_imports_only_wx_and_the_layout_rules():
	# The main driver imports the Voice panel, which imports this module: reaching back into the
	# driver package, the panels or globalPlugins would close a cycle.
	tree = ast.parse(UI_CONTROLS.read_text(encoding="utf-8"))
	for node in ast.walk(tree):
		if isinstance(node, ast.ImportFrom) and node.level:
			assert (node.level, node.module) == (1, "panelLayout"), ast.unparse(node)
			continue
		if isinstance(node, ast.Import):
			modules = [alias.name for alias in node.names]
		elif isinstance(node, ast.ImportFrom):
			modules = [node.module]
		else:
			continue
		assert all(module.split(".")[0] in {"wx", "gui", "typing", "collections"} for module in modules), (
			ast.unparse(node)
		)


def test_panels_package_init_stays_empty():
	# As in the synth's packages (tests/test_runtime_import_guard.py): importing one panel module
	# must not load the others.
	assert (PLUGIN / "panels/__init__.py").read_bytes() == b""


def test_settings_ui_asks_for_worldvoice_not_for_the_synth():
	# worldvoice_synth() already returns the synth; asking NVDA again could only disagree with it.
	for path in (ADDON / "globalPlugins/WorldVoice").rglob("*.py"):
		tree = ast.parse(path.read_text(encoding="utf-8"))
		names = set()
		for node in ast.walk(tree):
			if isinstance(node, ast.Name):
				names.add(node.id)
			elif isinstance(node, ast.Attribute):
				names.add(node.attr)
			elif isinstance(node, (ast.Import, ast.ImportFrom)):
				names |= {alias.name for alias in node.names} | {alias.asname for alias in node.names}
		assert "getSynth" not in names, str(path.relative_to(ADDON))


def slider_calls(source):
	"""The lines that name wx.Slider or call SetValue on a slider, as (function, code)."""
	tree = ast.parse(source)
	functions = [node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)]
	found = []
	for node in ast.walk(tree):
		code = None
		if isinstance(node, ast.Attribute) and ast.unparse(node) == "wx.Slider":
			code = "wx.Slider"
		elif isinstance(node, ast.Call) and getattr(node.func, "attr", None) == "SetValue":
			receiver = ast.unparse(node.func.value)
			if "slider" in receiver.lower():
				code = receiver + ".SetValue"
		if code is not None:
			inside = [f.name for f in functions if f.lineno <= node.lineno <= f.end_lineno]
			found.append((inside[-1] if inside else None, code))
	return found


@pytest.mark.parametrize(
	("source", "found"),
	[
		("def f():\n\thelper.addLabeledControl(label, wx.Slider, value=1)", [("f", "wx.Slider")]),
		("wx.Slider(self)", [(None, "wx.Slider")]),
		("self._rateSlider.SetValue(5)", [(None, "self._rateSlider.SetValue")]),
		("self._sliders['rate'].SetValue(5)", [(None, "self._sliders['rate'].SetValue")]),
		("self._checkBox.SetValue(True)", []),
	],
)
def test_slider_calls_finds_a_plain_slider_and_a_reported_value(source, found):
	assert slider_calls(source) == found


def test_every_slider_is_nvdas_and_shows_values_without_an_event():
	# NVDA's settings copy in the Voice panel sets NVDA's own sliders, which no handler of ours follows.
	found = {
		path.name: calls
		for path in [*PLUGIN.rglob("*.py"), *(WORLDVOICE / "ui").rglob("*.py")]
		if (calls := slider_calls(path.read_text(encoding="utf-8")))
	}
	assert found == {
		# It calls the method of the plain class, by which it goes around the event.
		"controls.py": [("showSliderValue", "wx.Slider.SetValue"), ("showSliderValue", "wx.Slider")],
		"voicePanel.py": [("_updateValueForControl", "getattr(self, f'{setting.id}Slider').SetValue")],
	}
