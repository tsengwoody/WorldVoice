"""Thread-safe pending voice settings, independent of persistence and engines."""

from collections.abc import Callable, Iterable, Mapping
from threading import RLock
from typing import Protocol

from .models import SettingValue, VoiceSnapshot, VoiceSpec, VoiceValues


def boolean(value):
	"""Preserve the existing voice configuration's boolean conversion."""
	if isinstance(value, str):
		return value not in ("False", "false")
	return bool(value)


VOICE_PARAMETERS = (
	("rate", int, 50),
	("pitch", int, 50),
	("volume", int, 50),
	("variant", str, "default"),
	("inflection", int, 50),
	("rateBoost", boolean, False),
)

# The parameters one voice can copy to another: every voice parameter but the variant.
PARAMETER_NAMES = tuple(name for name, _, _ in VOICE_PARAMETERS if name != "variant")

_SETTING_NAMES = frozenset(name for name, _, _ in VOICE_PARAMETERS) | {"waitfactor"}


def _validate_names(values: Mapping[str, SettingValue]) -> None:
	if set(values) - _SETTING_NAMES:
		raise ValueError("Unknown voice setting")


class VoiceState:
	def __init__(self, spec: VoiceSpec, values: Mapping[str, SettingValue]):
		values = dict(values)
		_validate_names(values)
		self.spec = spec
		self._lock = RLock()
		self._values = {name: default for name, _, default in VOICE_PARAMETERS}
		self._values["waitfactor"] = 0
		self._values.update(values)
		self._baseline = self._values.copy()
		self._saved = self._values.copy()
		self._revision = 0

	def get(self, name: str) -> SettingValue:
		with self._lock:
			return self._values[name]

	def update(self, **values: SettingValue) -> None:
		_validate_names(values)
		with self._lock:
			for name, value in values.items():
				if self._values[name] != value:
					self._values[name] = value
					self._revision += 1

	def snapshot(self) -> VoiceSnapshot:
		with self._lock:
			return VoiceSnapshot(
				voice_id=self.spec.id,
				revision=self._revision,
				language=self.spec.language,
				**self._values,
			)

	def checkpoint(self, values: Mapping[str, SettingValue] | None = None) -> None:
		"""Advance the rollback baseline without overwriting pending edits.

		Explicit values can describe an earlier successfully saved snapshot.
		Omitted fields retain their existing baseline.
		"""
		if values is not None:
			values = dict(values)
			_validate_names(values)
		with self._lock:
			if values is None:
				self._baseline = self._values.copy()
			else:
				self._baseline.update(values)

	def mark_saved(self, values: Mapping[str, SettingValue] | None = None) -> None:
		"""Checkpoint, and leave these values (default: the current ones) out of the next save."""
		with self._lock:
			self.checkpoint(values)
			self._saved.update(self._values if values is None else values)

	def unsaved(self) -> dict[str, SettingValue]:
		"""The values that differ from those last loaded, inherited or saved."""
		with self._lock:
			return {name: value for name, value in self._values.items() if value != self._saved[name]}

	def rollback(self) -> None:
		with self._lock:
			self.update(**self._baseline)

	def baseline(self, name: str) -> SettingValue:
		with self._lock:
			return self._baseline[name]


class VoiceSettingsRepository(Protocol):
	def load(self, spec: VoiceSpec) -> VoiceValues: ...

	def save(self, spec: VoiceSpec, values: Mapping[str, SettingValue]) -> None:
		"""Store values, any subset of the voice's settings, and keep the stored others."""
		...


class VoiceSettingsStore:
	"""Own one shared state per voice, independently of playback resources."""

	def __init__(self, repository: VoiceSettingsRepository):
		self._repository = repository
		self._inherit: Callable[[VoiceSpec], Mapping[str, SettingValue]] = lambda spec: {}
		self._lock = RLock()
		self._states: dict[str, VoiceState] = {}
		self._edit: VoiceEditSession | None = None

	def set_inheritance(self, provider: Callable[[VoiceSpec], Mapping[str, SettingValue]]) -> None:
		"""Layer ``provider(spec)`` over the saved values whenever a voice loads or reloads.

		The provider runs under the store lock, so no thread sees a state before it
		inherits; it may read other states through this store.
		"""
		self._inherit = provider

	def _load(self, spec: VoiceSpec) -> dict[str, SettingValue]:
		values = dict(self._repository.load(spec))
		values.update(self._inherit(spec))
		return values

	def ensure(self, spec: VoiceSpec) -> VoiceState:
		with self._lock:
			state = self._states.get(spec.name)
			if state is not None:
				if state.spec != spec:
					raise ValueError(f"Conflicting metadata for voice {spec.name}")
				return state
			state = VoiceState(spec, self._load(spec))
			self._states[spec.name] = state
			# The initial baseline also enrolls a late voice in the active edit.
			return state

	def state(self, key: str) -> VoiceState:
		with self._lock:
			return self._states[key]

	def names(self) -> tuple[str, ...]:
		"""The names of the voices with a state, as a snapshot taken under the lock."""
		with self._lock:
			return tuple(self._states)

	def snapshot(self, key: str) -> VoiceSnapshot:
		return self.state(key).snapshot()

	def remember(self, names: Iterable[str]) -> dict[str, dict[str, SettingValue]]:
		"""The current values of the settings in names, for every voice with a state."""
		names = tuple(names)
		record = {}
		for key in self.names():
			state = self.state(key)
			with state._lock:
				record[key] = {name: state.get(name) for name in names}
		return record

	def restore(self, record: Mapping[str, Mapping[str, SettingValue]], names: Iterable[str]) -> None:
		"""Set the settings in names back to the values in record.

		A voice that was loaded after remember is not in record; it goes back to its baseline.
		"""
		names = tuple(names)
		for key in self.names():
			state = self.state(key)
			with state._lock:
				before = record[key].__getitem__ if key in record else state.baseline
				state.update(**{name: before(name) for name in names})

	def commit(self, key: str, *, everything: bool = False) -> None:
		"""Save the values changed since the voice was loaded or saved; with everything, all of them.

		The other values may come from another configuration, or from the main voice, so saving
		them would store them in the active configuration profile though nobody changed them there.
		"""
		state = self.state(key)
		with state._lock:
			snapshot, unsaved = state.snapshot(), state.unsaved()
		values = {name: getattr(snapshot, name) for name in _SETTING_NAMES}
		# Repository I/O must not block readers or newer pending edits.
		self._repository.save(state.spec, values if everything else unsaved)
		state.mark_saved(values)

	def mark_saved(self, key: str) -> None:
		"""Take the voice's current values as loaded: a later commit leaves them out."""
		self.state(key).mark_saved()

	def rollback(self, key: str) -> None:
		self.state(key).rollback()

	def reload(self, key: str) -> None:
		state = self.state(key)
		with self._lock:
			values = self._load(state.spec)
		with state._lock:
			state.update(**values)
			state.mark_saved()

	def begin_edit(self) -> "VoiceEditSession":
		with self._lock:
			if self._edit is not None:
				raise RuntimeError("A voice settings edit is already open")
			for state in self._states.values():
				state.checkpoint()
			self._edit = VoiceEditSession(self)
			return self._edit

	def end_edit(self) -> None:
		"""Undo and close the open edit, if there is one: its values were only tried."""
		with self._lock:
			if self._edit is not None:
				self._edit.discard()
				self._edit.close()


class VoiceEditSession:
	"""A shared cancel baseline; the UI chooses apply or discard before close."""

	def __init__(self, store: VoiceSettingsStore):
		self._store = store

	def _keys(self) -> tuple[str, ...]:
		with self._store._lock:
			if self._store._edit is not self:
				raise RuntimeError("This voice settings edit is closed")
			return self._store.names()

	def apply(self, *, everything: bool = False) -> None:
		# Each successful save advances only that voice's baseline. Exceptions
		# leave the remaining pending values available for retry or discard.
		for key in self._keys():
			self._store.commit(key, everything=everything)

	def discard(self) -> None:
		for key in self._keys():
			self._store.rollback(key)

	def close(self) -> None:
		with self._store._lock:
			if self._store._edit is self:
				self._store._edit = None
