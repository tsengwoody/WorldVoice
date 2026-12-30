from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from typing import Any

import addonHandler
import config
from logHandler import log

from ..listeners import Listeners
from ..numberLanguage import FOLLOW, MAIN

try:
	from configobj.validate import ValidateError
except ImportError:
	try:
		# configobj's older home, kept as a shim.
		from validate import ValidateError
	except ImportError:
		# NVDA cannot run without configobj, so this is never reached there. If it is, nothing
		# raises this placeholder: an error reading a value (a real bug) raises instead of
		# silently reading as the default.
		class _NeverRaised(Exception):
			"""A placeholder for configobj's ValidateError that nothing raises."""

		ValidateError = _NeverRaised

addonHandler.initTranslation()


def _floor_to_ten(value: Any) -> int:
	return int(value) // 10 * 10


# The Speech Pipeline panel's scope choices: (stored value, label), in display order.
SCOPE_CHOICES: tuple[tuple[str, str], ...] = (
	# Translators: A choice of the Speech Pipeline panel's effect scope: every synthesizer.
	("all", _("All Synthesizers (Global)")),
	# Translators: A choice of the Speech Pipeline panel's effect scope: WorldVoice only.
	("WorldVoice", _("Only WorldVoice Synthesizer")),
)

# The largest value a wx SpinCtrl holds, a signed 32-bit int: a larger one silently shows as
# something else (spec feat/number-group-independent F4, O4), so a spin entry's maximum stays at or
# below it and its confspec refuses anything larger.
SPIN_MAX = 2**31 - 1

# The number modes: (stored value, label), in display order.
NUMBER_MODE_CHOICES: tuple[tuple[str, str], ...] = (
	# Translators: A number mode: numbers are left as they are.
	("none", _("off")),
	# Translators: A number mode: a number is read as a value, for example "one hundred twenty-three".
	("value", _("value")),
	# Translators: A number mode: the digits of a number are read one by one.
	("number", _("number")),
)

# Which punctuation marks the pause/removal applies to.
PUNCTUATION_SCOPE_CHOICES: tuple[tuple[str, str], ...] = (
	# Translators: A punctuation scope choice: apply to all punctuation marks.
	("all", _("All punctuation")),
	# Translators: A punctuation scope choice: apply only to punctuation marks listed by the user.
	("selected", _("Selected punctuation only")),
	# Translators: A punctuation scope choice: apply to all punctuation marks except the ones listed by the user.
	("except", _("All punctuation except selected")),
)

# The number languages that are not locales: (stored value, label), listed before the locales.
NUMBER_LANGUAGE_CHOICES: tuple[tuple[str, str], ...] = (
	# Translators: A number language choice: numbers are read in the language of the text around them.
	(FOLLOW, _("Follow surrounding text language")),
	# Translators: A number language choice: numbers are read in the main language, the language the
	# document marks or the main voice's language.
	(MAIN, _("Follow main language")),
)

# The number modes the pipeline knows; any other stored or written mode reads as "value", the old
# "group" mode included (decided by the user, 2026-11-01, U7: no migration).
NUMBER_MODES: tuple[str, ...] = tuple(value for value, _label in NUMBER_MODE_CHOICES)
PUNCTUATION_SCOPES: tuple[str, ...] = tuple(value for value, _label in PUNCTUATION_SCOPE_CHOICES)


def _number_mode(value: Any) -> str:
	mode = str(value)
	return mode if mode in NUMBER_MODES else "value"


def _punctuation_scope(value: Any) -> str:
	scope = str(value)
	return scope if scope in PUNCTUATION_SCOPES else "selected"


# A word NVDA spells in camelCase where a field name writes it as one: NVDA's own keys say sayAll
# (ref/nvda/source/config/configSpec.py, sayAllReadingUnit).
STORED_WORDS = {"sayall": "sayAll"}


def stored_key_for(name: str) -> str:
	"""The nvda.ini key for a snake_case name of the table: NVDA camelCase (refactor9 6.1 rule 3).

	The fields stay snake_case in the core; only what WorldVoice stores in NVDA's files follows NVDA.
	"""
	first, *rest = (STORED_WORDS.get(word, word) for word in name.split("_"))
	return first + "".join(word[:1].upper() + word[1:] for word in rest)


@dataclass(frozen=True)
class PipelineSettingSpec:
	"""One pipeline setting: its config key, type, default, synth-setting metadata and panel control."""

	key: str
	kind: type
	default: Any
	driver_id: str | None = None
	label: str | None = None
	display_name: str | None = None
	ring: bool = True
	min_step: int = 1
	normalize: Callable[[Any], Any] | None = None
	# Bounds of an int setting: its confspec range, and the clamp convert applies.
	min_value: int = 0
	max_value: int = 100
	# True: convert turns an int outside the bounds into the default instead of clamping it.
	reset_out_of_range: bool = False
	# The panel control: "checkbox", "slider", "choice", "spin" or "text".
	control: str | None = None
	# (stored value, label) pairs of a choice, in display order; None when the driver supplies them.
	choices: tuple[tuple[str, str], ...] | None = None
	# (controller key, value): the control is enabled only while the controller shows that value.
	depends_on: tuple[str, Any] | None = None
	# Where the setting is shown: "voice" (NVDA's Voice panel and the ring) and "pipeline".
	panels: tuple[str, ...] = ("voice", "pipeline")
	# The Speech Pipeline panel's slider shows value // panel_scale and saves shown * panel_scale.
	panel_scale: int = 1
	# False: an ordering-only entry whose value NVDA stores as a driver setting.
	pipeline_config: bool = True

	@property
	def stored_key(self) -> str:
		"""Where nvda.ini stores the entry in WorldVoice's pipeline section, and its log switch."""
		return stored_key_for(self.key)

	def convert(self, value: Any) -> Any:
		result = self.normalize(value) if self.normalize is not None else self.kind(value)
		if self.kind is int:
			if self.reset_out_of_range and not self.min_value <= result <= self.max_value:
				return self.default
			return min(max(result, self.min_value), self.max_value)
		return result

	@property
	def confspec(self) -> str:
		if self.kind is bool:
			return f"boolean(default={str(self.default).lower()})"
		if self.kind is int:
			return f"integer(default={self.default},min={self.min_value},max={self.max_value})"
		return f'string(default="{self.default}")'


# Every panel and the settings ring show these settings in this order.
PIPELINE_SETTINGS: tuple[PipelineSettingSpec, ...] = (
	PipelineSettingSpec(
		"scope",
		str,
		"WorldVoice",
		control="choice",
		choices=SCOPE_CHOICES,
		panels=("pipeline",),
		# Translators: Label for a pipeline setting in the Speech Pipeline panel.
		label=_("Effect scope"),
	),
	PipelineSettingSpec(
		"global_wait_factor",
		int,
		10,
		driver_id="globalWaitFactor",
		# Translators: Label for a pipeline setting in the voice settings panel and the Speech Pipeline panel.
		label=_("Global wait factor"),
		min_step=10,
		normalize=_floor_to_ten,
		control="slider",
		panel_scale=10,
	),
	# NVDA stores the number language as a driver setting; this entry only places its control.
	PipelineSettingSpec(
		"number_language",
		str,
		FOLLOW,
		driver_id="numlan",
		# Translators: Label for a pipeline setting in the voice settings panel.
		label=_("Number &language"),
		# Translators: Label for a setting in synth settings ring; also the label of the setting's
		# pipeline log switch in the Log Record panel.
		display_name=_("Number language"),
		control="choice",
		panels=("voice",),
		pipeline_config=False,
	),
	PipelineSettingSpec(
		"number_mode",
		str,
		"value",
		driver_id="nummod",
		# Translators: Label for a pipeline setting in the voice settings panel and the Speech Pipeline panel.
		label=_("Number &mode"),
		# Translators: Label for a setting in synth settings ring; also the label of the setting's
		# pipeline log switch in the Log Record panel.
		display_name=_("Number mode"),
		normalize=_number_mode,
		control="choice",
		choices=NUMBER_MODE_CHOICES,
	),
	# Digits per group, in every number mode (0: no grouping); set in the panels only, so no synth setting.
	PipelineSettingSpec(
		"group_size",
		int,
		0,
		# Translators: Label for a pipeline setting in the voice settings panel and the Speech Pipeline panel.
		label=_("Group size"),
		# Grouping is independent of the number mode, and 0 is no grouping (decided by the user,
		# 2026-11-01, U1, U6). NVDA refuses a stored value outside 0..SPIN_MAX, or one that is not an
		# integer, on read, so it reads as 0 (read_stored); convert resets one written outside the
		# range the same way, where the wait factors clamp (decided by the user, 2026-10-22).
		min_value=0,
		max_value=SPIN_MAX,
		reset_out_of_range=True,
		control="spin",
	),
	PipelineSettingSpec(
		"number_wait_factor",
		int,
		10,
		driver_id="numberWaitFactor",
		# Translators: Label for a pipeline setting in the voice settings panel and the Speech Pipeline panel;
		# also the label of the setting's pipeline log switch in the Log Record panel.
		label=_("Number wait factor"),
		control="slider",
	),
	PipelineSettingSpec(
		"item_wait_factor",
		int,
		10,
		driver_id="itemWaitFactor",
		# Translators: Label for a pipeline setting in the voice settings panel and the Speech Pipeline panel;
		# also the label of the setting's pipeline log switch in the Log Record panel.
		label=_("Item wait factor"),
		control="slider",
	),
	PipelineSettingSpec(
		"sayall_wait_factor",
		int,
		10,
		driver_id="sayAllWaitFactor",
		# Translators: Label for a pipeline setting in the voice settings panel and the Speech Pipeline panel.
		label=_("Say all wait factor"),
		control="slider",
	),
	PipelineSettingSpec(
		"unspaced_script_space_wait_factor",
		int,
		10,
		driver_id="unspacedScriptSpaceWaitFactor",
		# Translators: Label for a pipeline setting in the voice settings panel and the Speech Pipeline panel;
		# also the label of the setting's pipeline log switch in the Log Record panel.
		label=_("Space wait factor between CJK and Southeast Asian characters"),
		control="slider",
	),
	PipelineSettingSpec(
		"punctuation_pause_enabled",
		bool,
		True,
		driver_id="punctuationPauseEnabled",
		# Translators: Label for a pipeline setting in the voice settings panel and the Speech Pipeline panel.
		label=_("Enable punctuation pause control"),
		# Translators: Label for a setting in synth settings ring.
		display_name=_("Punctuation pauses"),
		control="checkbox",
	),
	PipelineSettingSpec(
		"remove_punctuation_characters",
		bool,
		False,
		driver_id="removePunctuationCharacters",
		# Translators: Label for a pipeline setting in the voice settings panel and the Speech Pipeline panel.
		label=_("Remove configured punctuation at pause points"),
		# Translators: Label for a setting in synth settings ring.
		display_name=_("Remove punctuation at pause points"),
		control="checkbox",
		depends_on=("punctuation_pause_enabled", True),
	),
	PipelineSettingSpec(
		"punctuation_wait_factor",
		int,
		0,
		driver_id="punctuationWaitFactor",
		# Translators: Label for a pipeline setting in the voice settings panel and the Speech Pipeline panel;
		# also the label of the setting's pipeline log switch in the Log Record panel.
		label=_("Punctuation wait factor"),
		control="slider",
		depends_on=("punctuation_pause_enabled", True),
	),
	PipelineSettingSpec(
		"punctuation_scope",
		str,
		"selected",
		driver_id="punctuationScope",
		# Translators: Label for a pipeline setting in the voice settings panel and the Speech Pipeline panel.
		label=_("Punctuation scope"),
		# Translators: Label for a setting in synth settings ring.
		display_name=_("Punctuation scope"),
		normalize=_punctuation_scope,
		control="choice",
		choices=PUNCTUATION_SCOPE_CHOICES,
		depends_on=("punctuation_pause_enabled", True),
	),
	PipelineSettingSpec(
		"punctuation_pause_characters",
		str,
		"",
		# Translators: Label for a pipeline setting in the voice settings panel and the Speech Pipeline panel.
		label=_("Punctuation pause characters"),
		# No normalize: every character typed is kept, spaces included (decided by the user, 2026-10-23).
		control="text",
		depends_on=(("punctuation_pause_enabled", True), ("punctuation_scope", ("selected", "except"))),
	),
	PipelineSettingSpec(
		"protect_number_punctuation",
		bool,
		True,
		driver_id="protectNumberPunctuation",
		# Translators: Label for a pipeline setting in the voice settings panel and the Speech Pipeline panel.
		label=_("Keep punctuation inside numbers unchanged"),
		# Translators: Label for a setting in synth settings ring.
		display_name=_("Protect number punctuation"),
		control="checkbox",
		depends_on=("punctuation_pause_enabled", True),
	),
	PipelineSettingSpec(
		"suppress_zero_punctuation_pause",
		bool,
		False,
		driver_id="suppressZeroPunctuationPause",
		# Translators: Label for a pipeline setting in the voice settings panel and the Speech Pipeline panel.
		label=_("Do not insert punctuation pause when pause time is 0"),
		# Translators: Label for a setting in synth settings ring.
		display_name=_("Suppress zero punctuation pause"),
		control="checkbox",
		depends_on=("punctuation_pause_enabled", True),
	),
	PipelineSettingSpec(
		"segment_wait_factor",
		int,
		0,
		driver_id="segmentWaitFactor",
		# Translators: Label for a pipeline setting in the voice settings panel and the Speech Pipeline panel;
		# also the label of the setting's pipeline log switch in the Log Record panel.
		label=_("Segment wait factor"),
		control="slider",
	),
	# The most characters spoken before a segment pause (0: no segments); set in the panels only, so
	# no synth setting.
	PipelineSettingSpec(
		"segment_length",
		int,
		0,
		# Translators: Label for a pipeline setting in the voice settings panel and the Speech Pipeline panel:
		# the most characters spoken before a segment pause (0: no segments).
		label=_("Segment length"),
		# A spin like the group size, reset the same way: a stored value NVDA refuses reads as 0
		# (read_stored), and convert turns one written outside 0..SPIN_MAX into 0 (decided by the
		# user, 2026-11-03, U2).
		min_value=0,
		max_value=SPIN_MAX,
		reset_out_of_range=True,
		control="spin",
	),
)

# The entries stored in the pipeline config section; ordering-only entries are left out.
PIPELINE_STORED_SETTINGS = tuple(spec for spec in PIPELINE_SETTINGS if spec.pipeline_config)
PIPELINE_SETTING_BY_KEY = {spec.key: spec for spec in PIPELINE_STORED_SETTINGS}
DEFAULT_PIPELINE_SETTINGS = {spec.key: spec.default for spec in PIPELINE_STORED_SETTINGS}
PIPELINE_CONFIG_KEYS = tuple(spec.key for spec in PIPELINE_STORED_SETTINGS)
PIPELINE_CONFSPEC = {spec.stored_key: spec.confspec for spec in PIPELINE_STORED_SETTINGS}


@dataclass(frozen=True)
class PipelineSettings:
	scope: str
	number_mode: str
	global_wait_factor: int
	number_wait_factor: int
	item_wait_factor: int
	sayall_wait_factor: int
	unspaced_script_space_wait_factor: int
	punctuation_wait_factor: int
	punctuation_pause_enabled: bool
	remove_punctuation_characters: bool
	punctuation_scope: str
	punctuation_pause_characters: str
	protect_number_punctuation: bool
	suppress_zero_punctuation_pause: bool
	group_size: int
	segment_wait_factor: int
	segment_length: int

	@property
	def global_factor_units(self) -> int:
		return self.global_wait_factor // 10

	def scaled_number_wait(self) -> int:
		return self.global_factor_units * self.number_wait_factor

	def scaled_item_wait(self) -> int:
		return self.global_factor_units * self.item_wait_factor

	def scaled_sayall_wait(self) -> int:
		return self.global_factor_units * self.sayall_wait_factor

	def scaled_unspaced_script_space_wait(self) -> int:
		return self.global_factor_units * self.unspaced_script_space_wait_factor

	def scaled_punctuation_wait(self) -> int:
		return self.global_factor_units * self.punctuation_wait_factor

	def scaled_segment_wait(self) -> int:
		return self.global_factor_units * self.segment_wait_factor

	def effective(self, supports_roles: bool) -> "PipelineSettings":
		"""The settings a synthesizer actually speaks with.

		WorldVoice uses them as stored. Other synthesizers get the pipeline
		only with scope "all"; otherwise every pause and removal is off.
		"""
		if supports_roles:
			return self
		if self.scope != "all":
			return replace(
				self,
				number_wait_factor=0,
				item_wait_factor=0,
				sayall_wait_factor=0,
				unspaced_script_space_wait_factor=0,
				punctuation_wait_factor=0,
				punctuation_pause_enabled=False,
				remove_punctuation_characters=False,
				segment_wait_factor=0,
			)
		return self


# (key, error message) pairs already reported, so a stage reading on every utterance logs once.
_reported: set[tuple[str, str]] = set()


def read_stored(section: Any, key: str, default: Any) -> Any:
	"""The value stored for *key* in *section*; *default* when none is stored or NVDA refuses it.

	NVDA validates a stored value against the confspec on every read and raises configobj's
	ValidateError for one outside it (config/__init__.py:1269-1273); its get only catches KeyError.
	Nothing is written back here: the refused value stays in the file until the next save of the
	panel replaces it (decided by the user, 2026-10-22, Q3). A save writes every value the panel
	shows, and NVDA compares it with the stored value unvalidated, so it writes the default over a
	refused one (fix/uniform-settings-save). Each key and stored value is reported once, as a debug
	warning whose message (configobj's) quotes the stored value (D3).
	"""
	try:
		return section.get(key, default)
	except ValidateError as error:
		message = str(error)
		if (key, message) not in _reported:
			_reported.add((key, message))
			log.debugWarning(
				f"WorldVoice: stored setting {key!r} is invalid ({message}); using its default {default!r}",
			)
		return default


class ConfigPipelineRepository:
	"""Read and write the pipeline section of the active NVDA configuration profile."""

	def __init__(self, conf_provider: Callable[[], Any] = lambda: config.conf):
		self._conf_provider = conf_provider

	def _section(self) -> Any:
		return self._conf_provider()["WorldVoice"]["pipeline"]

	def load(self) -> PipelineSettings:
		"""The settings by field key, each read from its stored key."""
		section = self._section()
		return PipelineSettings(
			**{
				spec.key: spec.convert(read_stored(section, spec.stored_key, spec.default))
				for spec in PIPELINE_STORED_SETTINGS
			},
		)

	def save(self, values: Mapping[str, Any]) -> None:
		"""Write values given by field key, each under its stored key."""
		section = self._section()
		for key, value in values.items():
			section[PIPELINE_SETTING_BY_KEY[key].stored_key] = value


class PipelineSettingsService:
	"""The only reader and writer of pipeline settings; notifies subscribers on change."""

	def __init__(self, repository: ConfigPipelineRepository):
		self._repository = repository
		self._listeners = Listeners[[PipelineSettings]](log, "WorldVoice: pipeline settings listener failed")

	def get(self) -> PipelineSettings:
		return self._repository.load()

	def effective(self, supports_roles: bool) -> PipelineSettings:
		return self.get().effective(supports_roles)

	def update(self, **changes: Any) -> PipelineSettings:
		converted = {}
		for key, value in changes.items():
			try:
				spec = PIPELINE_SETTING_BY_KEY[key]
			except KeyError:
				raise KeyError(f"Unknown pipeline setting: {key}") from None
			converted[key] = spec.convert(value)
		current = self.get()
		# Every value passed is written, changed or not (decided by the user, 2026-10-22,
		# fix/uniform-settings-save). NVDA's __setitem__ skips one whose str equals the stored value,
		# read unvalidated (config/__init__.py:1354-1372), so an unchanged value writes nothing and
		# marks no profile dirty, while a refused or non-canonical one is replaced by the value shown.
		self._repository.save(converted)
		# Subscribers hear only a change in the settings read back.
		if all(getattr(current, key) == value for key, value in converted.items()):
			return current
		settings = self.get()
		self._listeners.notify(settings)
		return settings

	def subscribe(self, listener: Callable[[PipelineSettings], None]) -> None:
		self._listeners.subscribe(listener)

	def unsubscribe(self, listener: Callable[[PipelineSettings], None]) -> None:
		self._listeners.unsubscribe(listener)


pipeline_settings = PipelineSettingsService(ConfigPipelineRepository())
