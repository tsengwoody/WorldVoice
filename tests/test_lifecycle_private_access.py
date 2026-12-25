"""SegmentLifecycle is internal to SegmentHost; engine wrappers use only the host."""

from source_rules import SYNTH, addon_files, lifecycle_importers


def test_only_the_segment_host_imports_the_lifecycle():
	assert lifecycle_importers(addon_files()) == [SYNTH + "runtime/segmentHost.py"]
