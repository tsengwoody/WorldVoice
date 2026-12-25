"""The completion rule table is the one place that interprets a completion contract."""

from source_rules import SYNTH, addon_files, stray_mode_comparisons

# Only code that defines or builds a contract may compare CompletionMode
# members; everything else reads the contract through its completion rule.
ALLOWED = {
	SYNTH + "runtime/completion.py": None,
	SYNTH + "runtime/models.py": {"__post_init__"},
	SYNTH + "bridge/completionPolicies.py": None,
}


def test_completion_mode_is_compared_only_where_contracts_are_built():
	assert stray_mode_comparisons(addon_files(), ALLOWED) == []
