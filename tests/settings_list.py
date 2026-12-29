"""The pipeline settings as the user knows them: the one list the tests hold.

The user decided the order, which every panel and the settings ring follow, the stored keys and the
defaults. A stored key or a default changed here is a change to every user's nvda.ini.
test_pipeline_settings_service.py compares the list with the add-on's table; every other test takes
its expected values from here.
"""

from typing import Any, NamedTuple


class Setting(NamedTuple):
	key: str
	# None: NVDA stores it as a driver setting.
	stored_key: str | None
	default: Any
	# The label in the panels; the ring says ring_name, else the label.
	label: str
	# None: not in the settings ring, and no setting of the driver.
	driver_id: str | None = None
	ring_name: str | None = None
	# Another value the setting can have, for a test that changes it. No two numbers are equal, so that a
	# panel that swaps two settings fails.
	other: Any = None


SETTINGS = (
	Setting("scope", "scope", "WorldVoice", "Effect scope", other="all"),
	Setting("global_wait_factor", "globalWaitFactor", 10, "Global wait factor", "globalWaitFactor", other=30),
	Setting("number_language", None, "default", "Number &language", "numlan", "Number language"),
	Setting("number_mode", "numberMode", "value", "Number &mode", "nummod", "Number mode", "number"),
	Setting("group_size", "groupSize", 0, "Group size", other=4),
	Setting("number_wait_factor", "numberWaitFactor", 10, "Number wait factor", "numberWaitFactor", other=11),
	Setting("item_wait_factor", "itemWaitFactor", 10, "Item wait factor", "itemWaitFactor", other=13),
	Setting(
		"sayall_wait_factor",
		"sayAllWaitFactor",
		10,
		"Say all wait factor",
		"sayAllWaitFactor",
		other=14,
	),
	Setting(
		"unspaced_script_space_wait_factor",
		"unspacedScriptSpaceWaitFactor",
		10,
		"Space wait factor between CJK and Southeast Asian characters",
		"unspacedScriptSpaceWaitFactor",
		other=15,
	),
	Setting(
		"punctuation_pause_enabled",
		"punctuationPauseEnabled",
		True,
		"Enable punctuation pause control",
		"punctuationPauseEnabled",
		"Punctuation pauses",
		False,
	),
	Setting(
		"remove_punctuation_characters",
		"removePunctuationCharacters",
		False,
		"Remove configured punctuation at pause points",
		"removePunctuationCharacters",
		"Remove punctuation at pause points",
		True,
	),
	Setting(
		"punctuation_wait_factor",
		"punctuationWaitFactor",
		0,
		"Punctuation wait factor",
		"punctuationWaitFactor",
		other=16,
	),
	Setting(
		"punctuation_pause_characters",
		"punctuationPauseCharacters",
		"",
		"Punctuation pause characters",
		other=" 。，",
	),
	Setting(
		"segment_wait_factor",
		"segmentWaitFactor",
		0,
		"Segment wait factor",
		"segmentWaitFactor",
		other=17,
	),
	Setting("segment_length", "segmentLength", 0, "Segment length", other=40),
)
STORED = tuple(setting for setting in SETTINGS if setting.stored_key is not None)
DEFAULTS = {setting.key: setting.default for setting in STORED}
STORED_KEYS = {setting.key: setting.stored_key for setting in STORED}
DRIVER_IDS = [setting.driver_id for setting in SETTINGS if setting.driver_id is not None]
# NVDA's own settings of the driver, before those of the list.
STANDARD_IDS = ["engine", "voice", "variant", "rate", "rateBoost", "pitch", "inflection", "volume", "uwv"]
