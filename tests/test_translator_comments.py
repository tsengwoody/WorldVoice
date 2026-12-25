"""Translator comments must sit directly above a gettext call (NVDA codingStandards.md).

The zh_TW catalog must translate exactly the source strings: every one, and nothing else.
"""

import ast
import re
from pathlib import Path

import pytest
from source_rules import addon_files

ADDON = Path(__file__).resolve().parents[1] / "addon"
# Same exclusions as pyproject.toml and prek.toml.
EXCLUDED = re.compile(r"^synthDrivers/WorldVoice/(driver/[^/]+/driver/|unicodeScripts/script_data\.py$)")
GETTEXT_CALL = re.compile(r"\b(_|pgettext|ngettext|npgettext)\(")
# NVDA's multi-line form places the comment inside the call's parentheses.
GETTEXT_OPEN = re.compile(r"\b(_|pgettext|ngettext|npgettext)\($")


def _misplaced_lines(lines):
	"""Return 1-based line numbers of translator comments not followed by a gettext call."""
	misplaced = []
	for number, line in enumerate(lines):
		if not line.lstrip().startswith("# Translators:"):
			continue
		if number > 0 and GETTEXT_OPEN.search(lines[number - 1].rstrip()):
			continue
		following = number + 1
		while following < len(lines) and lines[following].lstrip().startswith("#"):
			following += 1
		if following == len(lines) or not GETTEXT_CALL.search(lines[following]):
			misplaced.append(number + 1)
	return misplaced


def misplaced_translator_comments(files):
	return [
		f"{name}:{number}"
		for name, path in files.items()
		for number in _misplaced_lines(path.read_text(encoding="utf-8").splitlines())
	]


def test_translator_comments_precede_gettext_calls():
	files = {name: path for name, path in addon_files().items() if not EXCLUDED.search(name)}
	assert misplaced_translator_comments(files) == []


ZH_TW_CATALOG = ADDON / "locale/zh_TW/LC_MESSAGES/nvda.po"


def _catalog(path):
	"""msgid -> msgstr of the catalog's active entries (obsolete #~ entries and the header left out).

	A fuzzy entry's msgstr reads as "": msgfmt leaves fuzzy translations out, so NVDA would show it in
	English. A plural entry reads as its singular msgid and msgstr[0], so a stale one is still seen.
	"""
	entries, field, parts, fuzzy = {}, None, {"msgid": [], "msgstr": []}, False
	for line in [*path.read_text(encoding="utf-8").splitlines(), ""]:
		# An entry ends at a blank line, a comment or the next msgid, as msgfmt reads it.
		if field == "msgstr" and (not line.strip() or line.startswith(("#", "msgid "))):
			msgid = "".join(eval(part) for part in parts["msgid"])
			if msgid:
				entries[msgid] = "" if fuzzy else "".join(eval(part) for part in parts["msgstr"])
			field, parts, fuzzy = None, {"msgid": [], "msgstr": []}, False
		if line.startswith("#~"):
			fuzzy = False  # a flag above an obsolete #~ entry belongs to it
		elif line.startswith("#,") and "fuzzy" in line:
			fuzzy = True
		elif line.startswith(("msgid ", "msgstr ", "msgstr[0] ")):
			field, text = line.split(" ", 1)
			field = field[:6]  # msgstr[0] is the msgstr of a plural entry
			parts[field] = [text]
		elif line.startswith('"') and field is not None:
			parts[field].append(line)
	return entries


@pytest.mark.parametrize(
	("text", "expected"),
	[
		('msgid "a"\nmsgstr "A"\nmsgid "b"\nmsgstr "B"\n', {"a": "A", "b": "B"}),
		('msgid "a"\nmsgstr "A"\n#, fuzzy\nmsgid "b"\nmsgstr "B"\n', {"a": "A", "b": ""}),
		('#, fuzzy\n#~ msgid "old"\n#~ msgstr "OLD"\n\nmsgid "a"\nmsgstr "A"\n', {"a": "A"}),
		# A flag belongs to the next entry even across a blank line.
		(
			'msgid ""\nmsgstr "header"\n\n#, fuzzy\nmsgid "a"\nmsgstr "A"\n\n#, fuzzy\n\nmsgid "b"\nmsgstr "B"\n',
			{"a": "", "b": ""},
		),
	],
	ids=["no-blank-between", "fuzzy-without-blank", "fuzzy-obsolete-then-active", "fuzzy-active"],
)
def test_catalog_reads_entries_as_msgfmt_does(tmp_path, text, expected):
	# Entries may follow each other without a blank line, and msgmerge writes "#, fuzzy" above
	# obsolete #~ entries; a fuzzy active entry reads as untranslated (msgfmt leaves it out).
	path = tmp_path / "nvda.po"
	path.write_text(text, encoding="utf-8")
	assert _catalog(path) == expected


GETTEXT_NAMES = {"_", "pgettext", "ngettext", "npgettext"}


def _translated_modules():
	"""(relative path, path, tree) of each add-on module with a gettext call."""
	for path in sorted(ADDON.rglob("*.py")):
		relative = path.relative_to(ADDON).as_posix()
		if EXCLUDED.search(relative):
			continue
		tree = ast.parse(path.read_text(encoding="utf-8"))
		if any(
			isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in GETTEXT_NAMES
			for node in ast.walk(tree)
		):
			yield relative, path, tree


def test_every_translated_module_installs_the_add_on_catalog():
	# initTranslation() sets _ in the calling module only, so a module split off another needs its own.
	# Without it, _ is NVDA's own catalog, which has none of the add-on's strings: NVDA shows them in
	# English.
	missing = [
		relative
		for relative, _path, tree in _translated_modules()
		if "addonHandler.initTranslation()" not in {ast.unparse(node) for node in tree.body}
	]
	assert missing == []


def test_every_translated_module_is_a_pot_source():
	# buildVars.pythonSources is what scons pot hands to xgettext; a module it misses drops out of
	# the catalog template.
	root = ADDON.parent
	tree = ast.parse((root / "buildVars.py").read_text(encoding="utf-8"))
	(sources,) = [
		node.value
		for node in tree.body
		if isinstance(node, ast.AnnAssign) and getattr(node.target, "id", None) == "pythonSources"
	]
	covered = {path for pattern in ast.literal_eval(sources) for path in root.glob(pattern)}
	assert [relative for relative, path, _tree in _translated_modules() if path not in covered] == []


def _source_msgids():
	"""(msgid -> its call locations, unsupported call locations) of every string scons pot extracts.

	The sources are the add-on modules (the excluded vendored and generated files left out) and
	buildVars.py, whose summary, description and changelog are in the catalog too
	(buildVars.i18nSources). A call is found by its name, _, gettext, pgettext, ngettext or
	npgettext, called plain or as an attribute (x._(), x.gettext()). Only _("literal") and
	gettext("literal") are read; any other such call is unsupported, because _catalog reads neither
	msgctxt nor plural forms.
	"""
	build_vars = ast.parse((ADDON.parent / "buildVars.py").read_text(encoding="utf-8"))
	modules = [
		(path.relative_to(ADDON).as_posix(), ast.parse(path.read_text(encoding="utf-8")))
		for path in sorted(ADDON.rglob("*.py"))
		if not EXCLUDED.search(path.relative_to(ADDON).as_posix())
	]
	source, unsupported = {}, []
	for relative, tree in [*modules, ("buildVars.py", build_vars)]:
		for node in ast.walk(tree):
			func = node.func if isinstance(node, ast.Call) else None
			name = getattr(func, "id", None) or getattr(func, "attr", None)
			if name not in {*GETTEXT_NAMES, "gettext"}:
				continue
			location = f"{relative}:{node.lineno}"
			(literal,) = node.args if len(node.args) == 1 else (None,)
			if (
				name in ("_", "gettext")
				and not node.keywords
				and isinstance(literal, ast.Constant)
				and isinstance(literal.value, str)
			):
				source.setdefault(literal.value, []).append(location)
			else:
				unsupported.append(location)
	return source, unsupported


def test_every_source_msgid_has_a_zh_tw_translation():
	source, unsupported = _source_msgids()
	catalog = _catalog(ZH_TW_CATALOG)
	assert unsupported == []
	assert {msgid: locations for msgid, locations in source.items() if not catalog.get(msgid)} == {}


def test_the_zh_tw_catalog_has_no_unused_entry():
	source, _unsupported = _source_msgids()
	assert sorted(set(_catalog(ZH_TW_CATALOG)) - set(source)) == []
