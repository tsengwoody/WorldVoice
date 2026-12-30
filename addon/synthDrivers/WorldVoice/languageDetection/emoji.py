"""Unicode emoji/pictograph detection for language detection.

Standard library only, so the detector can import it without NVDA. It classifies single codepoints;
it does not try to parse a whole emoji sequence. Detecting one member of a sequence is enough for
language detection, because attached members (variation selectors, skin tones, ZWJ, regional
indicators) are identified separately and keep that language.
"""

import re
from bisect import bisect_right

# Emoji_presentation, plus the pictographs of older Unicode versions that still need a variation
# selector. Kept as explicit ranges so the detector does not depend on an external emoji database.
_RANGES = (
	(0x231A, 0x231B),
	(0x23E9, 0x23EC),
	(0x23F0, 0x23F0),
	(0x23F3, 0x23F3),
	(0x25FD, 0x25FE),
	(0x2614, 0x2615),
	(0x2648, 0x2653),
	(0x267F, 0x267F),
	(0x2693, 0x2693),
	(0x26A1, 0x26A1),
	(0x26AA, 0x26AB),
	(0x26BD, 0x26BE),
	(0x26C4, 0x26C5),
	(0x26CE, 0x26CE),
	(0x26D4, 0x26D4),
	(0x26EA, 0x26EA),
	(0x26F2, 0x26F3),
	(0x26F5, 0x26F5),
	(0x26FA, 0x26FA),
	(0x26FD, 0x26FD),
	(0x2705, 0x2705),
	(0x270A, 0x270B),
	(0x2728, 0x2728),
	(0x274C, 0x274C),
	(0x274E, 0x274E),
	(0x2753, 0x2755),
	(0x2757, 0x2757),
	(0x2795, 0x2797),
	(0x27B0, 0x27B0),
	(0x27BF, 0x27BF),
	(0x2B1B, 0x2B1C),
	(0x2B50, 0x2B50),
	(0x2B55, 0x2B55),
	(0x1F004, 0x1F004),
	(0x1F0CF, 0x1F0CF),
	(0x1F18E, 0x1F18E),
	(0x1F191, 0x1F19A),
	(0x1F201, 0x1F201),
	(0x1F21A, 0x1F21A),
	(0x1F22F, 0x1F22F),
	(0x1F232, 0x1F23A),
	(0x1F250, 0x1F251),
	(0x1F300, 0x1F320),
	(0x1F32D, 0x1F335),
	(0x1F337, 0x1F37C),
	(0x1F37E, 0x1F393),
	(0x1F3A0, 0x1F3CA),
	(0x1F3CF, 0x1F3D3),
	(0x1F3E0, 0x1F3F0),
	(0x1F3F4, 0x1F3F4),
	(0x1F3F8, 0x1F3FF),
	(0x1F400, 0x1F43E),
	(0x1F440, 0x1F440),
	(0x1F442, 0x1F4FC),
	(0x1F4FF, 0x1F53D),
	(0x1F54B, 0x1F54E),
	(0x1F550, 0x1F567),
	(0x1F57A, 0x1F57A),
	(0x1F595, 0x1F596),
	(0x1F5A4, 0x1F5A4),
	(0x1F5FB, 0x1F64F),
	(0x1F680, 0x1F6C5),
	(0x1F6CC, 0x1F6CC),
	(0x1F6D0, 0x1F6D2),
	(0x1F6D5, 0x1F6D7),
	(0x1F6DC, 0x1F6DC),
	(0x1F6E0, 0x1F6E5),
	(0x1F6E7, 0x1F6EA),
	(0x1F6EB, 0x1F6EC),
	(0x1F6ED, 0x1F6F3),
	(0x1F6F4, 0x1F6FC),
	(0x1F7E0, 0x1F7EC),
	(0x1F90C, 0x1F93A),
	(0x1F93C, 0x1F945),
	(0x1F947, 0x1F9FF),
	(0x1FA70, 0x1FAFF),
	(0x1FB00, 0x1FBFF),
)
_STARTS = tuple(start for start, _ in _RANGES)

# Characters that belong to a pictograph but are not pictographs themselves. Detecting one of
# them alone must not switch the language: only standalone emoji do that.
_SEQUENCE_MEMBERS = frozenset(
	"\ufe0f\u200d\u20e3"  # variation selector, ZWJ, combining enclosing keycap
	"\U0001f3fb\U0001f3fc\U0001f3fd\U0001f3fe\U0001f3ff"  # skin tones
	"\U0001f1e6\U0001f1e7\U0001f1e8\U0001f1e9\U0001f1ea\U0001f1eb\U0001f1ec"
	"\U0001f1ed\U0001f1ee\U0001f1ef\U0001f1f0\U0001f1f1\U0001f1f2\U0001f1f3"
	"\U0001f1f4\U0001f1f5\U0001f1f6\U0001f1f7\U0001f1f8\U0001f1f9\U0001f1fa"
	"\U0001f1fb\U0001f1fc\U0001f1fd\U0001f1fe\U0001f1ff"  # regional indicators
)

# Text-presentation symbols that are widely read as emoji, including the user's heart.
# U+FE0F after them is a sequence member, so the language follows the pictograph itself.
_EXTRA = frozenset(
	"\u2600\u2601\u2602\u2603\u2604\u260e\u2611\u2618\u261d\u2620\u2622\u2623\u2626"
	"\u262a\u262e\u262f\u2638\u2639\u263a\u2640\u2642\u265f\u2660\u2663\u2665\u2666"
	"\u2668\u267b\u267e\u2692\u2694\u2695\u2696\u2697\u2699\u269b\u269c\u26a0\u26a2"
	"\u26a3\u26a4\u26a7\u26a8\u26a9\u26c0\u26c1\u26c2\u26c3\u26d7\u26e9\u26f0\u26f1"
	"\u26f4\u26f7\u26f8\u26f9\u27a1\u27b5\u27c0\u27c4\u2934\u2935\u2b05\u2b06\u2b07"
	"\u3030\u303d\u3297\u3299\u203c\u2049\u2122\u2139\u2194\u2195\u2196\u2197\u2198"
	"\u2199\u21a9\u21aa\u231a\u231b\u2328\u23cf\u23e9\u23ea\u23eb\u23ec\u23f0\u23f3"
	"\u24c2\u25aa\u25ab\u25b6\u25c0\u25fb\u25fc\u25fd\u25fe\u2614\u2615"
	"\u2648\u2649\u264a\u264b\u264c\u264d\u264e\u264f\u2650\u2651\u2652\u2653\u2663"
	"\u267f\u2693\u26a1\u26aa\u26ab\u26bd\u26be\u26c4\u26c5\u26ce\u26d4\u26ea\u26f2"
	"\u26f3\u26f5\u26fa\u26fd\u2702\u2705\u2708\u2709\u270a\u270b\u270c\u270d\u270f"
	"\u2712\u2714\u2716\u271d\u2721\u2728\u2733\u2734\u2744\u2747\u274c\u274e\u2753"
	"\u2754\u2755\u2757\u2763\u2764\u2795\u2796\u2797\u27a1\u27b0\u27bf\u2934\u2935"
	"\u2b05\u2b06\u2b07\u2b1b\u2b1c\u2b50\u2b55\u3030\u303d\u3297\u3299"
)


# One compiled search decides whether a string needs the naming filter at all. Ordinary text pays
# one C-level scan instead of a Python loop over every character.
_CANDIDATE_PATTERN = "[" + "".join(
	f"{re.escape(chr(start))}-{re.escape(chr(end))}" for start, end in _RANGES
) + "".join(re.escape(character) for character in (*_EXTRA, *_SEQUENCE_MEMBERS)) + (
	f"{re.escape(chr(0x1F1E6))}-{re.escape(chr(0x1F1FF))}"
) + "]"
_CANDIDATES = re.compile(_CANDIDATE_PATTERN)


def has_emoji_candidate(text: str) -> bool:
	"""Whether *text* contains any character that could take part in an emoji."""
	return _CANDIDATES.search(text) is not None


def is_emoji_sequence_member(codepoint: int) -> bool:
	"""Whether *codepoint* is an attached part of an emoji, not a standalone pictograph."""
	return 0 <= codepoint <= 0x10FFFF and chr(codepoint) in _SEQUENCE_MEMBERS


def is_regional_indicator(codepoint: int) -> bool:
	"""Whether *codepoint* is one of the two letters of a flag emoji."""
	return 0x1F1E6 <= codepoint <= 0x1F1FF


def is_emoji(codepoint: int) -> bool:
	"""Whether *codepoint* is a pictograph that should get the emoji assumed language."""
	if not 0 <= codepoint <= 0x10FFFF:
		return False
	char = chr(codepoint)
	if char in _SEQUENCE_MEMBERS:
		return False
	if char in _EXTRA:
		return True
	index = bisect_right(_STARTS, codepoint) - 1
	return index >= 0 and codepoint <= _RANGES[index][1]
