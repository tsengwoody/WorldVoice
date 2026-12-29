"""The WorldVoice config stub takes no key the add-on does not declare."""

import pytest
from nvda_stubs import worldvoice_conf


def test_the_stub_refuses_a_key_its_section_lacks():
	# A key outside the confspec would be a stale name the add-on never reads, so a test relying on
	# its value would pass without reading it. Data sections (engines, roles, voices) take any key.
	with pytest.raises(KeyError, match="pair_wait_factor"):
		worldvoice_conf(pipeline={"pair_wait_factor": 10})
	with pytest.raises(KeyError, match="DetectLanguageTiming"):
		worldvoice_conf(autoLanguageSwitching={"DetectLanguageTiming": "before"})
	conf = worldvoice_conf(engine={"Espeak": True}, role={"en": {"voice": "v"}})
	assert conf["WorldVoice"]["engine"] == {"Espeak": True}
