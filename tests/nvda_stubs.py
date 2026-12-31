"""Stand-ins for NVDA modules, registered in sys.modules for one test."""

import builtins
import functools
import importlib
import re
import sys
from types import ModuleType, SimpleNamespace

import pytest
from addon_loader import PRISTINE_WORLDVOICE, REF, WORLDVOICE, alias_package, load_source

# The file whose installConfspec(conf) assigns conf.spec["WorldVoice"].
CONFSPEC_SOURCE = WORLDVOICE / "confspec.py"


class StubModules:
	"""Create stub modules through monkeypatch, so each test restores sys.modules."""

	def __init__(self, monkeypatch):
		self._monkeypatch = monkeypatch

	def module(self, name, **attrs):
		result = ModuleType(name)
		result.__dict__.update(attrs)
		self._monkeypatch.setitem(sys.modules, name, result)
		return result

	def package(self, name, path, **attrs):
		result = self.module(name, **attrs)
		result.__path__ = [str(path)]
		return result

	def translation(self):
		"""Install the identity ``_`` that NVDA add-ons get from initTranslation."""
		self._monkeypatch.setattr(builtins, "_", lambda text: text, raising=False)


def normalize_language(lang):
	"""NVDA's languageHandler.normalizeLanguage, for a stub of that module.

	It copies NVDA; test_normalize_language_is_nvdas compares the two.
	"""
	lang = lang.replace("-", "_")
	ld = lang.split("_")
	ld[0] = ld[0].lower()
	# Filter out meta languages such as x-western
	if ld[0] == "x":
		return None
	if len(ld) >= 2:
		ld[1] = ld[1].upper()
	return "_".join(ld)


def nvda_extension_points(monkeypatch, stubs):
	"""NVDA's own extensionPoints: weak references to the handlers, called with the arguments they take."""
	stubs.module("NVDAState")
	source = REF / "nvda/source/extensionPoints"
	load_source(monkeypatch, "extensionPoints.util", source / "util.py")
	return load_source(monkeypatch, "extensionPoints", source / "__init__.py")


class NormalConf(dict):
	"""NVDA's config.conf while only the normal configuration is active: that is its one profile."""

	name = None

	@property
	def profiles(self):
		return [self]


def worldvoice_conf(**sections):
	"""A WorldVoice config stub holding the defaults the add-on's confspec declares.

	NVDA's config returns a spec default for every key nobody stored, so a stub with every
	default behaves like a fresh profile. Each keyword names a section and its values replace
	those defaults; a key the section's confspec lacks raises KeyError, except in a section with
	no keys of its own (engines, roles, voices), whose keys are data. The defaults come
	from the add-on's own confspec, so a new key reaches every test that uses this stub.
	"""
	conf = _section_defaults(worldvoice_spec())
	for name, values in sections.items():
		if name not in conf:
			raise KeyError(f"The WorldVoice confspec has no {name!r} section")
		unknown = sorted(set(values) - set(conf[name]))
		if conf[name] and unknown:
			raise KeyError(f"The WorldVoice confspec's {name!r} section has no {unknown}")
		conf[name].update(values)
	return NormalConf(WorldVoice=conf)


class _AnyNames(ModuleType):
	"""An NVDA module that has every name asked for: importing the add-on's modules calls none of them."""

	def __getattr__(self, name):
		if name.startswith("__"):
			raise AttributeError(name)
		return type(name, (), {})


# The NVDA modules that confspec.py and the modules it takes its sections from import.
_NVDA_MODULES = (
	"addonHandler",
	"characterProcessing",
	"config",
	"globalVars",
	"languageHandler",
	"logHandler",
	"speech",
	"speech.commands",
	"speech.extensions",
	"speechDictHandler",
	"synthDriverHandler",
)
_PRISTINE_PACKAGE = "worldvoice_as_written"


@functools.cache
def _pristine_modules():
	"""confspec.py and every add-on module it imports, by name, loaded once from the source as written."""
	with pytest.MonkeyPatch.context() as monkeypatch:
		for name in _NVDA_MODULES:
			monkeypatch.setitem(sys.modules, name, _AnyNames(name))
		stubs = StubModules(monkeypatch)
		stubs.translation()
		configobj_stub(stubs)
		alias_package(monkeypatch, _PRISTINE_PACKAGE, PRISTINE_WORLDVOICE)
		prefix = _PRISTINE_PACKAGE + "."
		try:
			importlib.import_module(prefix + "confspec")
		finally:
			loaded = [name for name in sys.modules if name.startswith(prefix)]
			# The imports registered these themselves, so monkeypatch would leave them behind.
			modules = {name.removeprefix(prefix): sys.modules.pop(name) for name in loaded}
	return modules


def pristine_module(name):
	"""The add-on's module called name, such as "pipeline.settings", as written, to build fixtures from."""
	return _pristine_modules()[name]


def worldvoice_spec():
	"""A new copy of the [WorldVoice] section that installConfspec gives NVDA."""
	conf = SimpleNamespace(spec={})
	pristine_module("confspec").installConfspec(conf)
	return conf.spec["WorldVoice"]


def _section_defaults(spec):
	# __many__ only describes sections a profile may add; a fresh profile has none.
	return {
		key: _section_defaults(value) if isinstance(value, dict) else _confspec_default(value)
		for key, value in spec.items()
		if key != "__many__"
	}


def _confspec_default(validator):
	"""The value a configobj check such as integer(default=50,min=0,max=100) gives when unset."""
	kind, arguments = re.fullmatch(r"(\w+)\((.*)\)", validator).groups()
	value = re.search(r'default=("[^"]*"|[^,]*)', arguments).group(1).strip('"')
	if kind == "boolean":
		return value.lower() in {"true", "yes", "on", "1"}
	if kind == "integer":
		return int(value)
	if kind == "string":
		return value
	raise ValueError(f"Unexpected confspec check: {validator}")


class ValidateError(Exception):
	"""configobj.validate's errors, with configobj's messages, which quote the stored value."""


class VdtTypeError(ValidateError):
	def __init__(self, value):
		super().__init__(f'the value "{value}" is of the wrong type.')


class VdtValueError(ValidateError):
	def __init__(self, value):
		super().__init__(f'the value "{value}" is unacceptable.')


class VdtValueTooSmallError(VdtValueError):
	def __init__(self, value):
		ValidateError.__init__(self, f'the value "{value}" is too small.')


class VdtValueTooBigError(VdtValueError):
	def __init__(self, value):
		ValidateError.__init__(self, f'the value "{value}" is too big.')


def is_boolean(value):
	"""configobj.validate.is_boolean: these words in any case, and what equals True or False."""
	if isinstance(value, str):
		words = {"true": True, "on": True, "1": True, "yes": True}
		words |= {"false": False, "off": False, "0": False, "no": False}
		if value.lower() not in words:
			raise VdtTypeError(value)
		return words[value.lower()]
	if value not in (True, False):
		raise VdtTypeError(value)
	return bool(value)


def configobj_stub(stubs):
	"""Register configobj.validate with what the add-on and NVDA's config use of it; return that module."""
	package = stubs.module("configobj")
	package.__path__ = []
	validate = stubs.module(
		"configobj.validate",
		ValidateError=ValidateError,
		VdtTypeError=VdtTypeError,
		VdtValueError=VdtValueError,
		VdtValueTooSmallError=VdtValueTooSmallError,
		VdtValueTooBigError=VdtValueTooBigError,
		is_boolean=is_boolean,
	)
	package.validate = validate
	return validate


_MISSING = object()


class RefusingSection(dict):
	"""A config section that refuses some stored values on read and skips unchanged writes, as NVDA does.

	refused maps a key to the error reading it raises. NVDA validates a stored value on every
	read (config/__init__.py:1269-1273) and its get only catches KeyError, so both get and []
	raise it. NVDA's __setitem__ (:1354-1372) compares the new value's str with the current one,
	read unvalidated (checkValidity=False): the stored value, else the confspec default (here
	defaults). An equal one is not written; any other replaces the stored value, a refused one
	too, and its key is recorded in written.
	"""

	def __init__(self, values=(), refused=None, defaults=None):
		super().__init__(values)
		self.refused = dict(refused or {})
		self.defaults = dict(defaults or {})
		self.written = []

	def __getitem__(self, key):
		if key in self.refused:
			raise self.refused[key]
		return super().__getitem__(key)

	def get(self, key, default=None):
		if key in self.refused:
			raise self.refused[key]
		return super().get(key, default)

	def __setitem__(self, key, value):
		# dict.get reads the raw value, refused or not, as checkValidity=False does.
		current = dict.get(self, key, self.defaults.get(key, _MISSING))
		if current is not _MISSING and str(current) == str(value):
			return
		self.refused.pop(key, None)
		self.written.append(key)
		super().__setitem__(key, value)
