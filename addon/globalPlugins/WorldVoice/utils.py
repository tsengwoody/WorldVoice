from collections.abc import Iterable
from functools import wraps

import addonHandler
import gui
import wx
from logHandler import log

addonHandler.initTranslation()


def reportError(error, extra: str | None = None):
	"""Show the settings error dialog for error; the caller has written the stack trace to the log.

	extra is one more paragraph for the end of the message.
	"""
	# Translators: The message of the dialog shown when a WorldVoice settings action fails.
	message = _(
		"An unexpected error occurred while processing your action.\n\n"
		"Details: {err}\n\n"
		"A full stack trace has been written to the NVDA log.",
	).format(err=str(error))
	showError(*filter(None, (message, extra)))


def showError(*paragraphs: str):
	"""Show paragraphs together in one settings error dialog."""
	gui.messageBox(
		"\n\n".join(paragraphs),
		# Translators: The title of the dialog shown when a WorldVoice settings action fails.
		_("WorldVoice Setting Dialog - Error"),
		wx.OK | wx.ICON_ERROR,
	)


def engineNotice(engines: Iterable[tuple[str, str]], installed: str) -> str:
	"""One line for each engine that needs a newer WorldVoice than installed, given as label and version."""
	return "\n".join(
		# Translators: Tells why a speech engine cannot be used, when the user imports it and in the Speech
		# Engine panel. {engine} is the name of the engine, such as VE; {needed} and {installed} are
		# versions of WorldVoice, such as 7.2.
		_(
			"The {engine} speech engine needs WorldVoice {needed} or later, but this is version {installed}. Update WorldVoice to use this engine.",
		).format(engine=label, needed=needed, installed=installed)
		for label, needed in engines
	)


def waitingNotice(imports: Iterable, installed: str) -> str:
	"""One line for each of engineRegistry's WAITING_IMPORTS, or more when engines in it are too new."""
	return "\n".join(
		engineNotice(waiting.too_new, installed)
		# Translators: Shown in the Speech Engine panel when the files of an imported zip file could not be
		# used at the last start of NVDA, or wait for an earlier import. {file} is its name, such as VE.zip.
		or _(
			"The imported file {file} is not in use yet. WorldVoice tries again each time NVDA starts. If you keep seeing this message, restart Windows or import the file again.",
		).format(file=waiting.archive)
		for waiting in imports
	)


def guardErrors(callback=None):
	"""
	Decorator that traps any unhandled exception inside an event handler.

	Parameters
	----------
	callback : Callable[[Any], None] or None
		A callback to invoke *after* the user presses OK in the dialog
		(or immediately if no dialog is shown).  `self` is passed in.
	"""

	def decorator(func):
		@wraps(func)
		def wrapper(self, *args, **kwargs):
			try:
				return func(self, *args, **kwargs)
			except Exception as e:
				log.error(f"Unhandled exception in {func.__qualname__}", exc_info=True)

				# show a modal error dialog
				reportError(e)

				# If the user acknowledged the dialog, invoke the callback
				if callable(callback):
					try:
						callback(self)
					except Exception:
						# Ensure callback failures don't raise further exceptions
						log.error("Error in guard_errors callback", exc_info=True)

				return None

		return wrapper

	return decorator
