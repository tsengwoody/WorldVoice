"""What the build leaves out of the add-on package."""

import zipfile

from addon_loader import ROOT, load_definitions, load_source


def test_the_package_leaves_out_compiled_python_files(tmp_path):
	# Python leaves .pyc files under addon/ when the tests import it from there.
	kept = ["manifest.ini", "a.py", "pkg/b.py"]
	addon = tmp_path / "addon"
	for name in (*kept, "a.pyc", "pkg/sub/__pycache__/b.cpython-311.pyc"):
		path = addon / name
		path.parent.mkdir(parents=True, exist_ok=True)
		path.touch()
	build = load_source(
		None,
		"addon_bundle",
		ROOT / "site_scons/site_tools/NVDATool/addon.py",
		register=False,
	)
	excluded = load_definitions(ROOT / "buildVars.py", ["excludedFiles"], {})["excludedFiles"]
	package = build.createAddonBundleFromPath(addon, str(tmp_path / "test.nvda-addon"), excluded)
	with zipfile.ZipFile(package) as archive:
		assert sorted(archive.namelist()) == sorted(kept)
