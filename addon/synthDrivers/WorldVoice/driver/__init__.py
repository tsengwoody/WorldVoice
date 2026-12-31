"""Base class every engine wrapper (built-in or WorldVoice-workspace plugin) subclasses.

Voice gives a wrapper its engine metadata and lifecycle, backed by the runtime voice facade.
Plugins import this module as synthDrivers.WorldVoice.driver (Voice, getVoiceKey), so its path and
these names are public, with the others that docs/engine-interface.md lists.
"""

import languageHandler
from logHandler import log

from ..bridge.voiceFacade import VoiceFacade


def getVoiceKey(engine, voiceId):
	return f"{engine}:{voiceId}"


class Voice(VoiceFacade):
	"""One engine's metadata and core factory; instances are bound voices.

	The engine adapter owns the core: createCore either returns a working core
	or raises without leaving one behind, and destroyCore releases it.
	"""

	engine = ""
	synthDriverClass = None
	# Optional engine traits: the bridge reads "waitfactor", an engine that takes the wait factor.
	# The bridge calls a core's plain speak(commands) without the request's token: every core is
	# stopped through cancel().
	extraCapabilities = frozenset()
	drainProfile = None

	def applyEngineSettings(self, core, snapshot):
		return None

	@property
	def variants(self):
		return []

	@classmethod
	def voiceInfoToMetadata(cls, voice):
		"""The voice as WorldVoice lists it, with its locale in NVDA's form (pt-br: pt_BR).

		NVDA compares the synth's language with locales of its own, and looks symbols and character
		descriptions up by it. A code it has no form for (x-western) stays. The description comes from the
		core's code: NVDA names a voice's dictionary file after it.
		"""
		localeName = voice.language or "unknown"
		langDescription = languageHandler.getLanguageDescription(localeName)
		if not langDescription:
			if " - " in voice.displayName:
				langDescription = voice.displayName.split(" - ", 1)[1]
			else:
				langDescription = localeName
		locale = languageHandler.normalizeLanguage(localeName) or localeName
		return {
			"id": voice.id,
			"name": getVoiceKey(cls.engine, voice.id),
			"locale": locale,
			"language": locale,
			"langDescription": langDescription,
			"description": f"{voice.displayName} - {langDescription} [{cls.engine}]",
			"engine": cls.engine,
		}

	@classmethod
	def voices(cls, core):
		# Engine discovery loads only classes whose ready() is true.
		result = []
		if not core:
			return result

		try:
			voices = core.availableVoices.values()
		except Exception:
			# The engine stays on without voices, so only the log can say why.
			log.warning("%s: reading the voices failed", cls.engine, exc_info=True)
			return result

		for voice in voices:
			result.append(cls.voiceInfoToMetadata(voice))

		return result

	@classmethod
	def supportedSettings(cls):
		if cls.synthDriverClass:
			try:
				return [i.id for i in cls.synthDriverClass.supportedSettings]
			except TypeError:
				return []
		else:
			return []

	@classmethod
	def ready(cls):
		return True

	@classmethod
	def createCore(cls):
		return cls.synthDriverClass()

	@classmethod
	def destroyCore(cls, core):
		core.terminate()
