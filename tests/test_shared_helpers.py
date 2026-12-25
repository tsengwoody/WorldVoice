"""The names that the tests in WorldVoice-engines import from the tests here exist."""

import importlib

from shared_helpers import SHARED_WITH_ENGINES


def test_every_shared_helper_exists():
	missing = []
	for module_name, names in SHARED_WITH_ENGINES.items():
		module = importlib.import_module(module_name)
		for name in names:
			found = any(n.startswith("test_") for n in vars(module)) if name == "*" else hasattr(module, name)
			if not found:
				missing.append(f"{module_name}.{name}")
	assert missing == []
