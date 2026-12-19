from speech.commands import ConfigProfileTriggerCommand, EndUtteranceCommand, LangChangeCommand

from ..locales import primary_language
from ..numberLanguage import FOLLOW, MAIN
from ..speechCommands import WVLangChangeCommand
from ..unicodeScripts.lookup import get_script
from .scriptLanguages import SCRIPT_LANGUAGES, SHARED_ASSUMED

# get_script for a character with no script of its own.
_NO_SCRIPT = (None, "Common", "Inherited")


class LanguageDetector:
	"""Provides functionality to add guessed language commands to NVDA speech sequences.
	Unicode ranges and user configuration are used to guess the language."""

	def __init__(
		self,
		available_languages,
		*,
		settings,
		language,
		number_language=lambda: FOLLOW,
		is_internal_break=lambda command: False,
	):
		"""settings.get() returns the detection settings; language returns the synth's current language;
		number_language returns the number language speech uses (the driver's spoken choice), which
		decides how digits are detected and spelled; is_internal_break tells a pause a stage put inside
		one item, which does not end the item (the driver passes pipeline.breaks.is_internal_break; the
		detector imports no pipeline module)."""
		self._settings = settings
		self._language = language
		self._number_language = number_language
		self._is_internal_break = is_internal_break
		self.available_languages = frozenset(primary_language(lang) for lang in available_languages)

	def _covers(self, language, script):
		"""Whether language is a language of script that has an installed voice."""
		primary = primary_language(language)
		return primary in SCRIPT_LANGUAGES.get(script, ()) and primary in self.available_languages

	def _assumed_language(self, script, settings):
		"""The language assumed for script (Unicode Detection panel) when it is a language of script
		with an installed voice; otherwise None."""
		configured = settings.script_language.get(script)
		if configured is not None and self._covers(configured, script):
			return configured
		return None

	def _assumed_after_switch(self, script, current_language, base_language, settings):
		"""What a letter of script takes instead of the current language under "Use the language
		assumed for the script" (spec feat/shared-characters-mode §3), or None.

		Only a current language detection switched to, and that can also read script (step 1 would keep
		it), gives way: its primary language differs from the base language's. One that cannot read
		script gives way to nothing here, so the letter goes on to the base language as in "Follow
		surrounding text language". The letter then takes the language assumed for script when that one
		has a voice and another primary language than the current one; in the base language's own form
		when they share a primary language, as the base is preferred elsewhere.
		"""
		if settings.shared_characters_mode != SHARED_ASSUMED or base_language is None:
			return None
		if not self._covers(current_language, script):
			return None
		current_primary = primary_language(current_language)
		base_primary = primary_language(base_language)
		if current_primary == base_primary:
			return None
		assumed = self._assumed_language(script, settings)
		if assumed is None or primary_language(assumed) == current_primary:
			return None
		return base_language if primary_language(assumed) == base_primary else assumed

	def find_language_for_script(self, script, current_language, settings=None, base_language=None):
		"""The language for a letter of script: the current language, the base language, the
		configured language, then the first installed one; the current language if none has a voice.

		Under "Use the language assumed for the script", a current language detection switched to that
		also reads script first gives way to the configured language (_assumed_after_switch)."""
		candidates = SCRIPT_LANGUAGES.get(script, ())
		if not candidates:
			return current_language
		if settings is None:
			settings = self._settings.get()
		assumed_after_switch = self._assumed_after_switch(script, current_language, base_language, settings)
		if assumed_after_switch is not None:
			return assumed_after_switch
		if self._covers(current_language, script):
			return current_language
		if base_language is not None and self._covers(base_language, script):
			return base_language
		configured = self._assumed_language(script, settings)
		if configured is not None:
			return configured
		for candidate in candidates:
			if candidate in self.available_languages:
				return candidate
		return current_language

	def _script_language(self, character, current_language, base_language, settings):
		"""The language for character by its script; the current language for a character of no
		script of its own (Common, Inherited or unknown)."""
		script = get_script(ord(character))
		if script in _NO_SCRIPT:
			return current_language
		return self.find_language_for_script(script, current_language, settings, base_language=base_language)

	def _language_for_character(self, character, current_language, base_language, settings, digits_by_script):
		# "main" and a locale wrap every number in its number language before detection
		# (pipeline.numberStages.detect_with_number_language), so a decimal digit of any script stays
		# in the run. Under "Follow surrounding text language" (digits_by_script) a digit with a
		# script, such as a Devanagari one, follows the letter rule of its script, as a voice of
		# another script may not read it (spec fix/script-digit-language G1).
		if character.isdecimal() and not digits_by_script:
			return current_language
		return self._script_language(character, current_language, base_language, settings)

	def add_detected_language_commands(self, speech_sequence):
		# Read the settings and the number language once, so the whole sequence is detected with the
		# same values.
		detection = _SequenceDetection(
			self,
			self._settings.get(),
			self._number_language() == FOLLOW,
			self._language(),
		)
		for utterance in _utterances(speech_sequence):
			yield from detection.detect(utterance)

	def _spelling_language_for_digit(self, number_language, default_language):
		"""The language a decimal digit is spelled in under "main" or a locale: the spelling locale for
		"main", or the number language when it has a voice."""
		if number_language != MAIN and primary_language(number_language) in self.available_languages:
			return number_language
		return default_language

	def process_for_spelling(self, text, locale=None):
		settings = self._settings.get()
		number_language = self._number_language()
		default_language = locale if locale is not None else self._language()
		current_language = default_language
		buffer = []
		for character in text:
			if character.isspace():
				target_language = default_language
			elif character.isdecimal() and number_language != FOLLOW:
				target_language = self._spelling_language_for_digit(number_language, default_language)
			else:
				# Under "Follow surrounding text language" a digit is spelled as detection reads it.
				target_language = self._script_language(
					character,
					current_language,
					default_language,
					settings,
				)

			if primary_language(target_language) != primary_language(current_language):
				if buffer:
					yield "".join(buffer), current_language
					buffer = []
				current_language = target_language
			buffer.append(character)
		if buffer:
			yield "".join(buffer), current_language


class _SequenceDetection:
	"""One add_detected_language_commands call: the values read once for it, and the language state.

	cur_lang is the language of the last language command (the base), tmp_lang the language of the run
	in progress; both carry from one utterance to the next (spec fix/leading-punctuation-language D11).
	Leading punctuation follows the text after it: the characters at an item's start that decide
	nothing take the language of the first character that decides.
	"""

	def __init__(self, detector, settings, digits_by_script, default_lang):
		self.detector = detector
		self.settings = settings
		self.digits_by_script = digits_by_script
		self.default_lang = default_lang
		self.cur_lang = default_lang
		self.tmp_lang = default_lang

	def decides(self, character):
		"""Whether character decides the language of the characters before it (spec D1): a character
		with a script of its own, or a decimal digit under "main" or a locale (a stop)."""
		return self.is_stop(character) or get_script(ord(character)) not in _NO_SCRIPT

	def is_stop(self, character):
		"""A decimal digit under "main" or a locale: it keeps the run before it in the current language
		(spec D2, D9); such numbers are wrapped before detection."""
		return character.isdecimal() and not self.digits_by_script

	def ends_item(self, command):
		"""Whether command, which is no text and no number wrapper, ends an item (spec U5, D5)."""
		return isinstance(command, LangChangeCommand) or not self.detector._is_internal_break(command)

	def plan(self, commands, index, came_before):
		"""The run of characters that decide nothing, from the start of commands[index], the first text
		of an item (a run starts at its item's first character).

		The run ends at the item's first deciding character. When nothing decided earlier in the
		utterance (came_before is False), an item with no deciding character looks ahead across items
		and commands to the first one in the utterance (spec U7). A number wrapper or a stop ends the
		run without deciding (D2, D3, D9), and so does the utterance's end.

		Returns where the run ends, as (index, offset) of the first position after it, and the target
		of each stretch of the run between NVDA language commands (None: today's rule).
		"""
		# The state at the start of each stretch, (language in force, base language), and the state the
		# deciding character meets.
		stretch_states = [(self.tmp_lang, self.cur_lang)]
		tmp_lang, cur_lang = self.tmp_lang, self.cur_lang
		for i in range(index, len(commands)):
			command = commands[i]
			if isinstance(command, str):
				for k, character in enumerate(command):
					if self.decides(character):
						return (i, k), self.stretch_targets(character, stretch_states, tmp_lang, cur_lang)
			elif isinstance(command, WVLangChangeCommand) or (came_before and self.ends_item(command)):
				return (i, 0), [None] * len(stretch_states)
			elif isinstance(command, LangChangeCommand):
				tmp_lang = cur_lang = command.lang or self.default_lang
				stretch_states.append((tmp_lang, cur_lang))
		return (len(commands), 0), [None] * len(stretch_states)

	def keeps(self, language, base_language, script):
		"""Whether a stretch in language, with base_language as its base, keeps its language before a
		letter of script: language covers the script and, under "Use the language assumed for the
		script", is not one detection switched to that gives way (spec feat/shared-characters-mode §3)."""
		return self.detector._covers(language, script) and (
			self.detector._assumed_after_switch(script, language, base_language, self.settings) is None
		)

	def stretch_targets(self, character, stretch_states, tmp_lang, cur_lang):
		"""The target of each stretch of a run that the deciding character ends (spec D2, D10).

		target is what the character gets with the state it meets. Every stretch keeps its language when
		target does not cover the script (no installed voice reads it: nothing changes, spec §4.4).
		Otherwise the stretches are decided from the last one back: a stretch that keeps its language
		(keeps) keeps it, and once one keeps a language of another primary than target, every stretch
		before it keeps today's rule too, so the run never goes target, that language, target (spec D6,
		review I2). Within one item, where a run has one stretch, this is D2.
		"""
		if self.is_stop(character):
			return [None] * len(stretch_states)
		script = get_script(ord(character))
		target = self.detector._language_for_character(
			character,
			tmp_lang,
			cur_lang,
			self.settings,
			self.digits_by_script,
		)
		targets = [None] * len(stretch_states)
		if not self.detector._covers(target, script):
			return targets
		for index in range(len(stretch_states) - 1, -1, -1):
			language, base_language = stretch_states[index]
			if not self.keeps(language, base_language, script):
				targets[index] = target
			elif primary_language(language) != primary_language(target):
				break
		return targets

	def detect(self, commands):
		"""Detect one utterance."""
		at_item_start = True
		# Whether a deciding character or a number wrapper came earlier in the utterance (spec U7, D9).
		came_before = False
		# The planned run: where it ends and the targets of its stretches still to come.
		run_end, run_targets = (0, 0), [None]
		for index, command in enumerate(commands):
			if isinstance(command, (LangChangeCommand, WVLangChangeCommand)):
				self.cur_lang = command.lang or self.default_lang
				self.tmp_lang = self.cur_lang
				if isinstance(command, WVLangChangeCommand):
					# A number wrapper continues the item; what follows it is no longer at its start (D3).
					at_item_start = False
					came_before = True
				else:
					at_item_start = True
					if (index, 0) < run_end:
						run_targets.pop(0)
				yield command
			elif isinstance(command, str):
				buffer = []
				for offset, character in enumerate(command):
					if (index, offset) < run_end:
						target = run_targets[0]
					elif at_item_start and not self.decides(character):
						run_end, run_targets = self.plan(commands, index, came_before)
						target = run_targets[0]
					else:
						if self.decides(character):
							at_item_start = False
							came_before = True
						target = None
					if target is None:
						target = self.detector._language_for_character(
							character,
							self.tmp_lang,
							self.cur_lang,
							self.settings,
							self.digits_by_script,
						)
					if primary_language(target) != primary_language(self.tmp_lang):
						if buffer:
							yield "".join(buffer)
							buffer = []
						yield WVLangChangeCommand(target)
						self.tmp_lang = target
					buffer.append(character)
				if buffer:
					yield "".join(buffer)
			else:
				if self.ends_item(command):
					at_item_start = True
				yield command


def _utterances(speech_sequence):
	"""The sequence cut into utterances, each with the command that ends it (spec U8): NVDA's speech
	manager ends one at an EndUtteranceCommand and before a ConfigProfileTriggerCommand, as
	pipeline.sequence._ends_utterance reads them (this package imports no pipeline module)."""
	utterance = []
	for command in speech_sequence:
		utterance.append(command)
		if isinstance(command, (EndUtteranceCommand, ConfigProfileTriggerCommand)):
			yield utterance
			utterance = []
	if utterance:
		yield utterance
