"""Pipeline log switching is shared by the plugin scripts and the log panel."""

import sys
import types

import pytest
from addon_loader import ADDON, WORLDVOICE, load_definitions, load_source
from nvda_profiles import ProfiledConf
from nvda_stubs import StubModules, configobj_stub, worldvoice_conf
from pipeline_harness import load_pipeline_module, punctuation_settings

RECORDER = WORLDVOICE / "pipeline/recorder.py"
SERVICE = ADDON / "globalPlugins/WorldVoice/pipelineLog.py"
PANEL = ADDON / "globalPlugins/WorldVoice/panels/log.py"


def load_service(monkeypatch, answers=None, conf=None):
	"""The real pipelineLog.py over the real switches in conf."""
	answers = answers or []
	asked = []

	def display(dialog):
		asked.append(("shown by NVDA", dialog))
		return dialog.ShowModal()

	stubs = {
		"config": types.SimpleNamespace(conf=worldvoice_conf() if conf is None else conf),
		"gui": types.SimpleNamespace(
			mainFrame="NVDA's main window",
			messageBox=lambda *args: asked.append(args) or answers.pop(0),
		),
		# NVDA 2024.2 has displayDialogAsModal only here.
		"gui.message": types.SimpleNamespace(displayDialogAsModal=display),
		"wx": types.SimpleNamespace(YES=2, NO=8, CANCEL=16),
		"logHandler": types.SimpleNamespace(
			log=types.SimpleNamespace(
				error=lambda message, exc_info=False: asked.append(("logged", message, exc_info)),
				debugWarning=lambda message: None,
			),
		),
		"addonHandler": types.SimpleNamespace(initTranslation=lambda: None),
		"synthDrivers": types.SimpleNamespace(__path__=[]),
		"synthDrivers.WorldVoice": types.SimpleNamespace(__path__=[]),
		"synthDrivers.WorldVoice.pipeline": types.SimpleNamespace(__path__=[]),
		"synthDrivers.WorldVoice.pipeline.registry": types.SimpleNamespace(
			pl=types.SimpleNamespace(move_to=lambda dst: asked.append(("moved", dst))),
		),
	}
	modules = StubModules(monkeypatch)
	for name, namespace in stubs.items():
		modules.module(name, **vars(namespace))
	modules.translation()
	configobj_stub(modules)
	load_source(monkeypatch, "synthDrivers.WorldVoice.globalSwitches", WORLDVOICE / "globalSwitches.py")
	module = load_source(monkeypatch, "pipeline_log_under_test", SERVICE)
	return module, sys.modules["config"].conf, asked


def test_service_switches_config_and_swallows_export_errors(monkeypatch):
	module, conf, asked = load_service(monkeypatch)

	def broken():
		raise OSError("disk")

	service = module.PipelineLogService(exporter=broken)
	service.enable()
	assert service.enabled and conf["WorldVoice"]["log"]["enable"] is True
	service.disable()
	assert conf["WorldVoice"]["log"]["enable"] is False
	service.export()
	assert asked == [("logged", "WorldVoice: exporting the pipeline log failed", True)]


def test_service_reads_an_invalid_enable_flag_as_off(monkeypatch):
	module, _conf, _asked = load_service(monkeypatch, conf=worldvoice_conf(log={"enable": "maybe"}))
	assert module.pipelineLogService.enabled is False


def test_the_service_switches_the_normal_configuration(monkeypatch):
	# The command switches it in any application, also in one whose profile stores the opposite.
	base, word = {}, {"WorldVoice": {"log": {"enable": "False"}}}
	conf = ProfiledConf(base, word=word)
	conf.activate("word")
	module, _conf, _asked = load_service(monkeypatch, conf=conf)
	service = module.pipelineLogService
	service.enable()
	assert (service.enabled, base) == (True, {"WorldVoice": {"log": {"enable": True}}})
	conf.activate()
	assert service.enabled
	conf.activate("word")
	service.disable()
	assert (service.enabled, base) == (False, {"WorldVoice": {"log": {"enable": False}}})
	assert (word, conf.dirty) == ({"WorldVoice": {"log": {"enable": "False"}}}, set())


def test_prompts_map_answers(monkeypatch):
	module, _, asked = load_service(monkeypatch, answers=[2, 8, 2])
	assert module.confirmEnable(allowCancel=True) == 2
	assert module.askExport() is False
	assert module.askDisableOnStart() is True
	# Without a parent: before NVDA 2025.1 only that brings NVDA to the front and gives the focus back.
	assert [style for _message, _caption, style in asked] == [2 | 8 | 16, 2 | 8, 2 | 8]


def test_log_panel_no_unticks_enable(monkeypatch):
	enabled = []
	environment = {
		"wx": types.SimpleNamespace(YES=2, NO=8, CANCEL=16),
		"pipelineLogService": types.SimpleNamespace(enabled=False),
		"confirmEnable": lambda *, allowCancel: 8,
	}
	load_definitions(PANEL, ["LogSettingsPanel"], environment, members={"isValid", "onEnableCheckboxChange"})
	panel = environment["LogSettingsPanel"]()
	state = {"value": True}
	panel._enableCheckbox = types.SimpleNamespace(
		GetValue=lambda: state["value"],
		SetValue=lambda v: state.update(value=v),
	)
	panel._enableStages = enabled.append
	assert panel.isValid() is True
	assert state["value"] is False
	assert enabled == [False]


@pytest.fixture
def log_module(monkeypatch):
	return load_source(monkeypatch, "worldvoice_log_under_test", RECORDER)


def test_the_pipeline_log_is_written_to_the_add_on_log_folder(monkeypatch):
	# The recorder moved into pipeline/ (phase 38); the file it writes stays addon/log/pipeline.csv.
	module, _ = load_pipeline_module(monkeypatch, punctuation_settings(0))
	recorder = load_source(monkeypatch, "worldvoice_recorder_path_under_test", RECORDER)
	assert recorder.PipelineLog(*module.pl.args).log_file == ADDON / "log" / "pipeline.csv"


def test_pipeline_log_touches_the_disk_only_when_written(log_module, tmp_path):
	pipeline = log_module.PipelineLog(tmp_path / "missing" / "log" / "pipeline.csv")
	assert not (tmp_path / "missing").exists()
	pipeline.write("id", "label", "before", ["text"])
	lines = pipeline.log_file.read_text(encoding="utf-8").splitlines()
	assert lines[0] == ",".join(log_module.PipelineLog.FIELDNAMES)
	assert lines[1].startswith("id,label,before,")


def test_move_to_hands_over_the_log_and_starts_a_new_one(log_module, tmp_path):
	pipeline = log_module.PipelineLog(tmp_path / "missing" / "log" / "pipeline.csv")
	pipeline.write("id", "label", "before", ["text"])
	dst = tmp_path / "exported" / "out.csv"
	pipeline.move_to(dst)
	assert len(dst.read_text(encoding="utf-8").splitlines()) == 2
	assert pipeline.log_file.read_text(encoding="utf-8").splitlines() == [
		",".join(log_module.PipelineLog.FIELDNAMES),
	]


class Dialog:
	def __init__(self, answer, path):
		self.answer, self.path = answer, path

	def __call__(self, *args, **kwargs):
		self.arguments = (args, kwargs)
		return self

	def __enter__(self):
		return self

	def __exit__(self, *exc):
		return False

	def ShowModal(self):
		return self.answer

	def GetPath(self):
		return self.path


OK, INFORMATION, ERROR = 4, 8, 16


def exporting(monkeypatch, tmp_path, *, answer=5100, failure=None, answers=(None,)):
	"""An export to path: run() does it; moved has the places of the log, met what the user and NVDA met."""
	module, _, met = load_service(monkeypatch, list(answers))
	path = tmp_path / "out.csv"
	dialog = Dialog(answer, str(path))
	# No MessageBox and no LogError: both go around NVDA.
	wx = types.SimpleNamespace(
		FileDialog=dialog,
		ID_OK=5100,
		FD_SAVE=1,
		FD_OVERWRITE_PROMPT=2,
		OK=OK,
		ICON_INFORMATION=INFORMATION,
		ICON_ERROR=ERROR,
	)
	monkeypatch.setattr(module, "wx", wx)
	moved = []

	def move_to(dst):
		if failure:
			raise failure
		moved.append(dst)

	def run():
		module.exportWithDialog(types.SimpleNamespace(move_to=move_to))

	return types.SimpleNamespace(run=run, dialog=dialog, path=path, moved=moved, met=met)


def test_the_file_dialog_is_shown_by_nvda_without_a_parent(monkeypatch, tmp_path):
	# NVDA comes to the front, and gives the focus back, only for a dialog without a parent.
	export = exporting(monkeypatch, tmp_path, answer=5101)
	export.run()
	args, _ = export.dialog.arguments
	assert args == (None,)
	assert (export.met, export.moved) == ([("shown by NVDA", export.dialog)], [])


def test_the_result_of_the_export_is_shown_in_nvdas_message_box(monkeypatch, tmp_path):
	# Without a parent, for the same reason.
	export = exporting(monkeypatch, tmp_path)
	export.run()
	assert export.moved == [export.path]
	assert export.met[1:] == [(f"Log exported to:\n{export.path}", "Success", OK | INFORMATION)]


def test_a_failed_export_is_shown_and_logged(monkeypatch, tmp_path):
	export = exporting(monkeypatch, tmp_path, failure=OSError("disk"))
	export.run()
	assert export.met[1:] == [
		("logged", f"WorldVoice: cannot export the pipeline log to {export.path}", True),
		(f"Cannot export log to {export.path}:\ndisk", "Speech Pipeline Logging", OK | ERROR),
	]


def test_a_failing_message_box_is_no_failed_export(monkeypatch, tmp_path):
	# The stand-in has no answer left, so the box fails after the log was moved.
	export = exporting(monkeypatch, tmp_path, answers=())
	with pytest.raises(IndexError):
		export.run()
	assert export.moved == [export.path]
	assert [entry[1] for entry in export.met[1:]] == ["Success"]


def test_move_to_exports_a_log_that_was_never_written(log_module, tmp_path):
	pipeline = log_module.PipelineLog(tmp_path / "missing" / "log" / "pipeline.csv")
	dst = tmp_path / "exported" / "out.csv"
	pipeline.move_to(dst)
	assert dst.read_text(encoding="utf-8").splitlines() == [",".join(log_module.PipelineLog.FIELDNAMES)]
	assert pipeline.log_file.read_text(encoding="utf-8").splitlines() == [
		",".join(log_module.PipelineLog.FIELDNAMES),
	]
