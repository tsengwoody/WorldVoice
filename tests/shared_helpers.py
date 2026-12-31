"""What the tests in the WorldVoice-engines repository import from the tests here.

A name listed here is changed together with those tests: run ``python3 tools/drivers.py test all
--worldvoice <this checkout>`` there. A test there imports nothing that is not listed.
"""

# {module: its names}; "*" is a contract, whose tests are imported as a whole.
SHARED_WITH_ENGINES = {
	"addon_loader": ("REF", "ROOT", "WORLDVOICE", "alias_package", "load_source"),
	"engine_contract": ("*",),
	"engine_contract_harness": ("EngineAdapter", "fresh_lifecycle_module"),
	"engine_interface": ("INTERFACE", "RECEIVED", "PublicClass", "since"),
	"engine_source_contract": ("*", "EngineSource", "lease_bypasses"),
	"init_cleanup_harness": (
		"Boom",
		"assert_host_released",
		"assert_one_cleanup_error_logged",
		"fresh_runtime",
		"record_cleanup",
	),
	"nvda_stubs": ("StubModules", "normalize_language"),
	"runtime_drain_contract": ("*",),
	"runtime_drain_integration_harness": ("EngineControl", "OneCoreControl", "assemble"),
	"runtime_harness": (
		"forget_completion_rules",
		"live_operations",
		"load_runtime",
		"load_scheduler",
		"pending_records",
		"segment_host",
		"segment_lifecycle",
	),
	"shared_helpers": ("SHARED_WITH_ENGINES",),
	"source_rules": (
		"SYNTH",
		"Index",
		"addon_files",
		"blind_excepts_without_reason",
		"class_constant",
		"class_state_findings",
		"engine_stops",
		"lifecycle_importers",
		"marked_handlers",
		"misplaced_translator_comments",
		"own_names",
		"stray_mode_comparisons",
		"token_uses",
		"violations",
		"voice_stops",
		"without_engines",
		"without_vendored",
	),
	"waiting": (
		"HOLD_TIMEOUT",
		"WAIT_TIMEOUT",
		"eventually",
		"quiet_period",
		"stays_false",
		"stays_unset",
	),
}
