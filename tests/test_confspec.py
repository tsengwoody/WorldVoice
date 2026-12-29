"""The [WorldVoice] confspec NVDA gets: its sections, in order, and the owners each one comes from."""

import ast
from types import SimpleNamespace

from nvda_stubs import CONFSPEC_SOURCE, pristine_module, worldvoice_spec
from pipeline_harness import LOG_SWITCH_ORDER

PERCENT = "integer(default=50,min=0,max=100)"


def test_confspec_sections():
	conf = SimpleNamespace(spec={"speech": {}})
	pristine_module("confspec").installConfspec(conf)
	# Only the WorldVoice section is set; NVDA's own sections stay.
	assert list(conf.spec) == ["speech", "WorldVoice"]
	# These are the keys and defaults of every user's nvda.ini.
	spec = conf.spec["WorldVoice"]
	assert list(spec) == [
		"autoLanguageSwitching",
		"pipeline",
		"role",
		"engine",
		"log",
		"completion",
		"voices",
	]
	# test_detection_settings.py and test_pipeline_settings_service.py pin two of the tables.
	detection = pristine_module("languageDetection.settings").DETECTION_CONFSPEC
	consistency = pristine_module("voices.mainLocalePolicy").CONSISTENCY_CONFSPEC
	assert list(consistency.items()) == [
		("keepMainLocaleVoiceConsistent", "boolean(default=true)"),
		("keepMainLocaleParameterConsistent", "boolean(default=false)"),
		("keepMainLocaleEngineConsistent", "boolean(default=true)"),
	]
	pipeline = pristine_module("pipeline.settings").PIPELINE_CONFSPEC
	assert list(spec["autoLanguageSwitching"].items()) == [*detection.items(), *consistency.items()]
	assert spec["pipeline"] == pipeline
	assert spec["role"] == {}
	assert spec["engine"] == {"__many__": "boolean(default=false)"}
	assert list(spec["log"].items()) == [
		(key, "boolean(default=false)") for key in ("enable", *LOG_SWITCH_ORDER)
	]
	assert spec["completion"] == {"legacyDone": "boolean(default=false)"}
	assert spec["voices"] == {
		"__many__": {
			"rate": PERCENT,
			"pitch": PERCENT,
			"volume": PERCENT,
			"variant": "string(default=default)",
			"inflection": PERCENT,
			"rateBoost": "boolean(default=False)",
		},
	}
	# A copy: NVDA's config may change its spec without changing the owner's table.
	assert spec["pipeline"] is not pipeline
	assert spec["voices"]["__many__"] is not worldvoice_spec()["voices"]["__many__"]


def test_confspec_receives_conf():
	# The caller passes NVDA's config.conf; the module imports only the sections' owners.
	tree = ast.parse(CONFSPEC_SOURCE.read_text(encoding="utf-8"))
	imports = [node for node in ast.walk(tree) if isinstance(node, ast.Import | ast.ImportFrom)]
	assert [
		ast.unparse(node) for node in imports if not isinstance(node, ast.ImportFrom) or node.level != 1
	] == []
