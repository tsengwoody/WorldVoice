"""The NVDA settings-panel internals WorldVoice's Voice panel relies on are the reviewed ones.

The panel inherits NVDA's AutoSettingsMixin and overrides updateDriverSettings and
_updateValueForControl; each guard says what to review when NVDA changes.
"""

import ast
import hashlib

import pytest
from addon_loader import REF

NVDA = REF / "nvda/source/gui/settingsDialogs.py"
GUI_HELPER = REF / "nvda/source/gui/guiHelper.py"
NVDA_CONTROLS = REF / "nvda/source/gui/nvdaControls.py"
# ref/nvda 84756356c, and the same in release-2024.2: AutoSettingsMixin._updateValueForControl. The Voice
# panel's override calls it, after renewing the options of a list. When this fails, check that it still
# takes the options from _<id>s, selects by position and leaves the items of <id>List to the caller;
# then update the fingerprint.
UPDATE_VALUE_FINGERPRINT = "8c92887331265d7885bd02245295a188111dffdd500c2f2b3eaee5c2166c17ae"
# ref/nvda 7d25bc76e: AutoSettingsMixin._createNewControl. The Voice panel's pre-pass calls it for
# every driver setting and moves its own rows afterwards because it inserts at
# len(self.sizerDict) - 1, an index that counts driver rows only. When this fails, check the
# insertion index, that a failed maker still leaves no row, and that the row still lands in
# sizerDict; then review _placePipelineRows and update the fingerprint.
CREATE_NEW_CONTROL_FINGERPRINT = "1eb40ecae0a0ed9de30f9c14b672b5ed5bb6c2952c35d0ccf351b3f2f8a0ff6f"
# ref/nvda 7d25bc76e: AutoSettingsMixin.updateDriverSettings. The Voice panel's override creates
# every control first, then calls this to hide unsupported rows and update values. When this
# fails, check that it still creates nothing the pre-pass already made, still skips changedSetting
# and private settings, and still hides and shows by sizerDict; then update the fingerprint.
UPDATE_DRIVER_SETTINGS_FINGERPRINT = "ba74b139720bb30928d502c9a976aaa5f7557322b9c0a95298122cf17321e497"
# ref/nvda 7d25bc76e: AutoSettingsMixin.refreshGui. On a synth change it clears sizerDict,
# destroys every window, keeps lastControl, then runs makeSettings again: the Voice panel counts a
# destroyed control as absent (final review I1). When this fails, check that a rebuild still
# destroys the earlier windows and still goes through makeSettings; then update the fingerprint.
REFRESH_GUI_FINGERPRINT = "b2019b0b6057db3a5dfd8da3d95537b20c90aef0f94a38d755d27795ef993597"
MAKERS = ("_makeSliderSettingControl", "_makeStringSettingControl", "_makeBooleanSettingControl")


def method(path, cls, name):
	tree = ast.parse(path.read_text(encoding="utf-8"))
	(owner,) = [node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == cls]
	(function,) = [node for node in owner.body if isinstance(node, ast.FunctionDef) and node.name == name]
	return function


@pytest.fixture
def nvda():
	if not NVDA.is_file():
		pytest.skip("ref/nvda is not checked out")
	return NVDA


@pytest.fixture
def gui_helper():
	if not GUI_HELPER.is_file():
		pytest.skip("ref/nvda is not checked out")
	return GUI_HELPER


def test_nvda_update_value_for_control_is_the_reviewed_version(nvda):
	function = method(nvda, "AutoSettingsMixin", "_updateValueForControl")
	# unparse, not dump: dump's format changes between Python versions.
	assert hashlib.sha256(ast.unparse(function).encode()).hexdigest() == UPDATE_VALUE_FINGERPRINT


def test_nvdas_settings_dialog_names_its_title_at_the_same_two_places(nvda):
	# WorldVoiceSettingsDialog does the same with the hooks of the dialog class both derive from. When
	# this fails, compare its title with NVDA's new one.
	for name in ("makeSettings", "onCategoryChange"):
		assert ast.unparse(method(nvda, "NVDASettingsDialog", name)).count("self._doOnCategoryChange()") == 1
		method(nvda, "MultiCategorySettingsDialog", name)
	shown = ast.unparse(method(nvda, "NVDASettingsDialog", "_doOnCategoryChange"))
	# The same string: "normal configuration" is looked up in NVDA's catalog, not in the add-on's.
	assert "_('normal configuration')" in shown
	assert "config.conf.profiles[-1].name" in shown
	title = ast.unparse(method(nvda, "NVDASettingsDialog", "_getDialogTitle"))
	assert "{self.title}: {self.currentCategory.title} (" in title


@pytest.mark.parametrize(
	("name", "fingerprint"),
	[
		("_createNewControl", CREATE_NEW_CONTROL_FINGERPRINT),
		("updateDriverSettings", UPDATE_DRIVER_SETTINGS_FINGERPRINT),
		("refreshGui", REFRESH_GUI_FINGERPRINT),
	],
	ids=["_createNewControl", "updateDriverSettings", "refreshGui"],
)
def test_nvda_mixin_method_is_the_reviewed_version(nvda, name, fingerprint):
	function = method(nvda, "AutoSettingsMixin", name)
	assert hashlib.sha256(ast.unparse(function).encode()).hexdigest() == fingerprint


@pytest.mark.parametrize("name", MAKERS)
def test_nvda_makers_chain_last_control(nvda, name):
	# The Voice panel sets lastControl to each control it makes, so NVDA's next driver control
	# moves after it in Tab order instead of before it.
	body = [ast.unparse(statement) for statement in method(nvda, "AutoSettingsMixin", name).body]
	(index,) = [i for i, line in enumerate(body) if line.startswith("if self.lastControl:")]
	control = body[index + 1].removeprefix("self.lastControl = ")
	assert body[index] == f"if self.lastControl:\n    {control}.MoveAfterInTabOrder(self.lastControl)"


def test_nvda_voice_panel_makes_driver_settings_first(nvda):
	# The Voice panel's updateDriverSettings override creates its controls before NVDA's own ones.
	(first, *_rest) = method(nvda, "VoiceSettingsPanel", "makeSettings").body
	assert ast.unparse(first) == "self.updateDriverSettings()"


def test_nvda_voice_change_updates_the_driver_settings(nvda):
	# A voice switch reaches the override, which then has nothing to create.
	calls = [ast.unparse(node) for node in ast.walk(method(nvda, "StringDriverSettingChanger", "__call__"))]
	assert "self.container.updateDriverSettings(changedSetting=self.setting.id)" in calls


def test_nvda_box_sizer_helper_adds_no_spacer_before_its_first_item(gui_helper):
	# The Voice panel gives each of its controls its own BoxSizerHelper, so a row gets no spacer and
	# moving it leaves none behind (one helper per control, no orphan spacer). That holds only while
	# addItem adds a spacer before every item but a helper's first.
	init = [ast.unparse(node) for node in ast.walk(method(gui_helper, "BoxSizerHelper", "__init__"))]
	assert "self.hasFirstItemBeenAdded = False" in init
	add_item = method(gui_helper, "BoxSizerHelper", "addItem")
	body = [ast.unparse(statement) for statement in add_item.body]
	assert "shouldAddSpacer = self.hasFirstItemBeenAdded" in body
	assert "if shouldAddSpacer:\n    self.sizer.AddSpacer(SPACE_BETWEEN_VERTICAL_DIALOG_ITEMS)" in body
	assert body[-2:] == ["self.hasFirstItemBeenAdded = True", "return item"]
	# No branch turns the spacer on for a first item.
	values = {
		ast.unparse(node.value)
		for node in ast.walk(add_item)
		if isinstance(node, ast.Assign) and ast.unparse(node.targets[0]) == "shouldAddSpacer"
	}
	assert values == {"self.hasFirstItemBeenAdded", "False"}


def test_nvdas_slider_reports_every_value_set_later_but_not_the_first():
	# showSliderValue goes around SetValue because of its event; addSlider passes the first value to the
	# constructor. When this fails, check that a value which is only shown still reports no change.
	if not NVDA_CONTROLS.is_file():
		pytest.skip("ref/nvda is not checked out")
	set_value = ast.unparse(method(NVDA_CONTROLS, "EnhancedInputSlider", "SetValue"))
	assert "super().SetValue(i)" in set_value
	assert "wx.CommandEvent(wx.wxEVT_COMMAND_SLIDER_UPDATED, self.GetId())" in set_value
	assert "self.ProcessEvent(evt)" in set_value
	assert "SetValue" not in ast.unparse(method(NVDA_CONTROLS, "EnhancedInputSlider", "__init__"))
