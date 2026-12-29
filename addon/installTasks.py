import importlib.util
import os
from zipfile import BadZipFile

import config
from logHandler import log


def _loadByPath(name, *parts):
	path = os.path.join(os.path.dirname(__file__), *parts)
	spec = importlib.util.spec_from_file_location(name, path)
	module = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(module)
	return module


def _loadArchiveImport():
	# Load by path: during an update the imported synthDrivers.WorldVoice is the installed version's.
	return _loadByPath(
		"_worldvoice_install_archive_import",
		"synthDrivers",
		"WorldVoice",
		"engineRegistry",
		"archive_import.py",
	)


def _workspacePath():
	# Load by path too: the add-on being installed is not importable yet.
	module = _loadByPath("_worldvoice_install_workspace", "synthDrivers", "WorldVoice", "workspace.py")
	return module.workspace_path()


def _importCoreArchive(archivePath, workspacePath):
	log.info(f"Found '{os.path.basename(archivePath)}', preparing to import it into '{workspacePath}'")

	try:
		# No version check here: the WorldVoice being installed does it at the next start.
		_loadArchiveImport().unpack(archivePath, workspacePath)
	except BadZipFile as e:
		log.error(f"Cannot import corrupted archive '{os.path.basename(archivePath)}': {e}")
	except Exception:
		# Catch any other unexpected errors during I/O or ZipFile init.
		log.exception(f"An unexpected error occurred while processing '{os.path.basename(archivePath)}'")

	finally:
		# NVDA runs onInstall once for each installation, so the archive is not needed again, whether
		# or not it could be unpacked. It would only take up space.
		try:
			os.remove(archivePath)
			log.info(f"Source archive '{os.path.basename(archivePath)}' removed.")
		except OSError as e:
			log.warning(
				f"Could not remove source archive '{os.path.basename(archivePath)}' (it may be locked): {e}",
			)


def _turnOffAutoLanguageSwitching():
	"""Turn it off in the base configuration, which every profile without a value of its own follows."""
	profiles = config.conf.profiles
	# NVDA writes what is assigned to config.conf into the profile activated last. A profile may be active
	# because of the program the add-on was opened from.
	speech = config.conf["speech"] if len(profiles) == 1 else profiles[0].setdefault("speech", {})
	speech["autoLanguageSwitching"] = False


def onInstall():
	"""
	Handles the installation of core components from zip archives.

	This function checks for '*.zip' files in the addon's 'core' directory.
	If found, it unpacks them as imports in the addon's workspace directory;
	they are put in place at the next start of NVDA, when no file is in use.
	Each source zip file is removed after processing, regardless of whether
	it could be unpacked.
	"""
	log.info("Checking for WorldVoice core components to install/update...")

	if "WorldVoice" not in config.conf:
		log.info("First-time installation: setting default configuration.")
		# WorldVoice detects languages itself and inserts WVLangChangeCommand. With NVDA's
		# automatic language switching on, NVDA would add its own LangChangeCommand set from
		# document markup on top. Turn it off once; users may turn it back on, and WorldVoice
		# honours both command types.
		_turnOffAutoLanguageSwitching()

	coreDir = os.path.join(os.path.dirname(__file__), "core")
	if not os.path.isdir(coreDir):
		return

	coreZipPaths = sorted(
		os.path.join(coreDir, name) for name in os.listdir(coreDir) if name.lower().endswith(".zip")
	)
	if not coreZipPaths:
		return

	workspacePath = _workspacePath()
	try:
		os.makedirs(workspacePath, exist_ok=True)
	except Exception:
		log.exception(f"An unexpected error occurred while preparing '{workspacePath}'")
		return

	for archivePath in coreZipPaths:
		_importCoreArchive(archivePath, workspacePath)
