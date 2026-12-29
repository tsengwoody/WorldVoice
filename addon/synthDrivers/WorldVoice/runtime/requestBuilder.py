"""Build one complete request from normalized, engine-independent commands."""

from collections.abc import Callable, Iterable

from .models import Pause, SelectVoice
from .scheduler import InvalidRequestState, RequestState, TaskManager
from .session import PlaybackPort


def queue_speech_sequence(
	task_manager: TaskManager,
	speech_sequence: Iterable[object],
	default_voice_key: str,
	resolve: Callable[[str], PlaybackPort | None],
	*,
	is_silent: Callable[[object], bool] = lambda command: False,
) -> bool:
	"""Submit speech_sequence as one request; False when it was cancelled meanwhile.

	A segment is one engine call. It ends at every SelectVoice and Pause, but a voice is opened only when
	there is something to say with it. Until then commands that say nothing (is_silent) are held. They go
	to the next text, or to the text before them when a pause or the end comes first. Only between two
	pauses, or at an end of the request, are they a segment of their own.
	"""
	try:
		request = task_manager.new_request()
	except InvalidRequestState:
		return False

	voice_key, playback = default_voice_key, None
	# The voice that is selected but not opened yet; None once it is open.
	selected = default_voice_key
	chunks = []
	held = []
	# The voice that takes the held commands when the one opened next cannot play: NVDA stops speaking
	# when an index is lost.
	fallback = None

	def append(port, key, commands):
		try:
			task_manager.append_speech(request, port, key, tuple(commands))
		except InvalidRequestState:
			return False
		commands.clear()
		return True

	def flush():
		return not chunks or append(playback, voice_key, chunks)

	def open_selected():
		nonlocal voice_key, playback, selected
		if selected is None:
			return True
		# First, so that a cancelled request resolves no further voice.
		if not flush():
			return False
		voice_key, selected = selected, None
		playback = resolve(voice_key)
		return True

	def place_held():
		"""Give the held commands to the voice just opened, or else to the fallback."""
		nonlocal fallback
		target, fallback = fallback, None
		if not held:
			return True
		if playback is not None:
			chunks.extend(held)
		elif target is not None:
			return append(*target, held)
		held.clear()
		return True

	def end_segment():
		if chunks:
			chunks.extend(held)
			held.clear()
		if held and not (open_selected() and place_held()):
			return False
		return flush()

	try:
		for command in speech_sequence:
			if isinstance(command, SelectVoice):
				if chunks:
					chunks.extend(held)
					held.clear()
				elif held:
					if not open_selected():
						return False
					if playback is not None:
						fallback = playback, voice_key
				selected = command.voice_key
			elif isinstance(command, Pause):
				if not (end_segment() and open_selected()):
					return False
				if playback is None:
					continue
				try:
					task_manager.append_break(request, command.seconds)
				except InvalidRequestState:
					return False
			elif (selected is not None or not chunks) and is_silent(command):
				held.append(command)
			else:
				if not (open_selected() and place_held()):
					return False
				if playback is not None:
					chunks.append(command)
		if not end_segment():
			return False
		return task_manager.submit_request(request)
	except Exception as error:
		# Cancellation owns its terminal state and Future cleanup.
		if request.state is RequestState.CANCELLED:
			return False
		task_manager.abort_request(request, error)
		if request.state is RequestState.CANCELLED:
			return False
		raise
