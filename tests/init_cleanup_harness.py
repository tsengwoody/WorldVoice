"""What tests of a failing engine constructor record, and what each of them asserts."""

import sys
from types import SimpleNamespace

from runtime_harness import delivery_thread, segment_lifecycle


class Boom(Exception):
	pass


def fresh_runtime(monkeypatch):
	monkeypatch.delitem(sys.modules, "synthDrivers.WorldVoice.runtime._segmentLifecycle", raising=False)
	monkeypatch.delitem(sys.modules, "synthDrivers.WorldVoice.runtime.segmentHost", raising=False)


def record_cleanup(monkeypatch, outer):
	"""Record the wrapper's segment hosts, release order and error logs."""
	record = SimpleNamespace(hosts=[], calls=[], logged=[])

	class RecordingHost(outer.SegmentHost):
		def __init__(self, *args, **kwargs):
			super().__init__(*args, **kwargs)
			record.hosts.append(self)

		def terminate(self):
			record.calls.append("host")
			return super().terminate()

	class Log:
		def __getattr__(self, level):
			return lambda *args, **kwargs: record.logged.append((level, args, kwargs))

	monkeypatch.setattr(outer, "SegmentHost", RecordingHost)
	monkeypatch.setattr(outer, "log", Log(), raising=False)
	return record


def assert_host_released(record):
	(host,) = record.hosts
	assert host.terminated
	assert not delivery_thread(segment_lifecycle(host)).is_alive()


def assert_one_cleanup_error_logged(record, engine):
	((level, args, kwargs),) = record.logged
	assert (level, args, kwargs) == (
		"error",
		(f"WorldVoice {engine} initialization cleanup failed",),
		{"exc_info": True},
	)
