# WorldVoice User Guide

WorldVoice is an NVDA add-on that supports automatic switching between speech roles from different speech engines, including eSpeak, OneCore, RHVoice and SAPI5, and provides a wide range of customization settings. Users can easily adjust speech settings for different situations and personal preferences.

As globalization becomes more widespread, people are exposed to multilingual written content more often. Whether in educational material or leisure reading, it is common to see different languages mixed together, and sometimes Chinese, English, and Japanese text can even appear in the same sentence.

Different types of digital content, such as language-learning material, mathematical information, or literary works, vary in text structure, context, and frequency of language mixing. When using a screen reader, being able to adjust reading behavior flexibly according to the content and personal preference can improve reading quality.

## Features

* Assign dedicated speech roles to different languages, so multilingual content can automatically switch to a more suitable voice while being read.
* Configure rate, pitch, and volume independently for each speech role, so different languages can keep their own reading settings.
* Switch number reading modes as needed, choosing whether numbers are read as values or digit by digit.
* Adjust the pause lengths for numbers, items, punctuation, spaces in Chinese, Japanese and Southeast Asian text, and say all, so the reading rhythm better matches user preference.
* Detect the script of each character from Unicode and, where the script changes, switch automatically to the speech role of the matching language.

## Speech Roles

In the WorldVoice speech role settings panel, you can assign dedicated speech roles to different languages. WorldVoice stores the rate, pitch, volume and other settings of each speech role separately and applies them when the role is switched, which is especially helpful when reading content in a non-native language.

* After selecting a locale, the voice list shows the speech roles available for that locale. Selecting a speech role maps that locale to the speech role.
* After selecting a speech role, each setting control in the panel is enabled or disabled according to the settings that role supports; settings it does not support cannot be adjusted.
* After a speech role is selected, setting controls such as the rate, pitch, and volume sliders switch to that role's values. Changing a value affects only the currently selected speech role, not the settings of other speech roles.

### Consistency Settings

* Keep main engine and locale engine consistent: When enabled, a locale speech role can only be chosen from the speech engine of the main speech role, and only locale speech roles of that engine are used. When the main speech role switches to another engine, the locale speech roles of the original engine are kept: those locales are read by the main speech role for the time being and show no selection in the speech role settings panel, and they take effect again when you switch back to the original engine. Pressing OK in the speech role settings panel changes only the locales you modified.
* Keep main speech role and locale speech role consistent: When enabled, the main speech role stays the same as the speech role of the locale of its language (for example, a Chinese voice corresponds to the zh locale and an English voice to the en locale). When you change the main speech role in the NVDA voice settings panel, that locale's speech role changes to the same voice; conversely, when you change that locale's speech role in the WorldVoice speech role settings panel, the main speech role changes with it.
* Keep parameter settings consistent between different speech roles: When enabled, rate, pitch, and volume parameters remain consistent across all speech roles. Changing the settings for any speech role updates the settings for all other speech roles as well.

In WorldVoice, the main speech role is the voice set in the NVDA voice settings panel, while locale speech roles are the voices set in the WorldVoice speech role settings panel.

## Speech Pipeline

Speech pipeline settings control reading behavior related to numbers, pauses, and language processing. The "Effect scope" setting in the Speech Pipeline panel decides which synthesizers the globally supported settings apply to: "All Synthesizers (Global)" applies them to every synthesizer, and "Only WorldVoice Synthesizer" (the default) uses them only in WorldVoice.

* Globally supported speech pipeline settings: number mode, group size, global wait factor, number wait factor, item wait factor, space wait factor between CJK and Southeast Asian characters, say all wait factor, punctuation pause settings, segment pause settings
* WorldVoice-only speech pipeline settings: detect language based on Unicode characters, number language

* Detect language based on Unicode characters: When enabled, WorldVoice determines the language from the Unicode script of the text and switches speech roles accordingly.
* Number language: Chooses the language that reads numbers.
  * Follow surrounding text language (default): numbers are read in the language of the text around them. Digits that belong to a particular script (such as Devanagari or Arabic-Indic digits) are handed, when the current language is not written in that script, to a language written in it, in the order of "Assumed language for character sets".
  * Follow main language: numbers are read in the main language, that is, the language the document marks or the main speech role's language.
  * A specific language: numbers are always read by the speech role of that language.
  * Numbers include full-width digits (０–９) and other Unicode decimal digits, such as Arabic-Indic digits.
* Number mode: How each piece of a number is read; "Group size" below decides how a number is cut into pieces.
  * Off: Numbers are left as they are.
  * Numeric mode: Reads numbers as values. For example, "12345" is read as "twelve thousand three hundred forty-five." Commas used as thousands separators, as in "12,345,678", are removed so the number is read as one value; other commas, as in "3,14", are kept.
  * Digit mode: Reads numbers digit by digit. For example, "12345" is read as "one two three four five." Symbols between digits, as in "12.5" or "5-3", are read by their names in the number language. Commas used as thousands separators, as in "12,345", are removed first, so the number is read as "one two three four five"; other commas, as in "3,14", are kept and read by their names. The digits and symbols of a piece are separated by spaces and read without the number pause between them.
* Group size: Cuts the digits of every number into groups counted from the left, in every number mode. 0 (the default) means no grouping: each number is read as one piece. With a size above 0, every symbol between digits is a piece of its own, and the pieces are separated by the pause of the number wait factor. For example, with size 3, "1234.5678" is read as "123", "4", "dot", "567", "8" in numeric mode and as "1 2 3", "4", "dot", "5 6 7", "8" in digit mode. To leave numbers completely alone, choose Off and set the group size to 0.
* Speech pause adjustment: Sets the length of each of the following pauses. Smaller values mean shorter pauses, and 0 means no pause.
  * Global wait factor: The multiplier of the wait factors below. The actual pause is "global wait factor ÷ 10 × that wait factor" milliseconds; for example, with a global wait factor of 20 and a number wait factor of 10, the number pause is 20 ms. In the NVDA voice settings panel it ranges from 0 to 100 in steps of 10; the Speech Pipeline panel shows it as 0 to 10.
  * Number wait factor:
    * Two numbers separated only by whitespace get the pause, as in "123 456", in every number mode and with any group size.
    * With a group size above 0, the pause goes between every group and symbol, and also before and after a number, as in "第3章", even when the number is read in the same language as the text. With a group size of 0, a number gets no pause next to the text around it, and in digit mode the digits and symbols of a number get no pause between them.
  * Item wait factor: NVDA often speaks an utterance as several items, such as an object's name, role, and state; this pause goes between two adjacent items. Where it falls at the same place as a pause around a number, only the longer of the two is heard.
  * Space wait factor between CJK and Southeast Asian characters: Han, kana, Bopomofo, Thai, Lao, Khmer, and Myanmar text is written without spaces between words, so a space with characters of these scripts on both sides gets the pause; Korean and Latin text separate words with spaces, so spaces between such characters get no pause.
  * Say all wait factor: During say all, the pause comes after each piece of text that is read.
* Punctuation pause: Pauses at chosen punctuation marks.
  * Enable punctuation pause control: When on, WorldVoice pauses at the marks in "Punctuation pause characters"; when off, none of the punctuation pause settings below take effect.
  * Pause points: Several marks in a row count as one pause point; punctuation inside a number, such as the comma in "12,500", gets no pause, and neither does a mark with no spoken text after it, such as at the end of a sentence.
  * Punctuation wait factor: The pause at each pause point. At 0 (the default), no extra pause is added, but with punctuation pause control on the text is still split at each pause point, so it can sound different there than with the control off. Where it falls at the same place as a pause around a number, only the longer of the two is heard.
  * Remove configured punctuation at pause points: When on, the mark at a pause point is not sent to the speech engine, so it is not read; marks that are not at a pause point, such as at the end of a sentence, are kept.
  * Punctuation pause characters: The list of marks to pause at.
    * Typing: Type the marks next to each other; do not separate them with spaces.
    * Spaces: A space also counts as a character, and adding one makes every space a pause point; spaces between CJK and Southeast Asian characters, however, still pause by the space wait factor between CJK and Southeast Asian characters.
    * Full-width and no-break spaces: Do not put a full-width space (U+3000) or a no-break space at the very start or end of the list: NVDA's configuration file drops these two kinds of spaces there when NVDA restarts.
* Segment pause: Cuts pauses into long text that has no pause in it.
  * Segment wait factor: The pause at each segment point. 0 (the default) means no segments.
  * Segment length: The most characters in a segment, counting the spaces and punctuation inside it but not the spaces at its start and end. A letter is never separated from its combining marks. The count starts again after any other pause and at the start of an utterance. 0 (the default) means no segments.

Globally supported speech pipeline settings can be adjusted through the NVDA voice settings panel or the WorldVoice Speech Pipeline panel. Speech pipeline settings that are not globally supported can only be adjusted through the NVDA voice settings panel.

## Unicode Detection

These options adjust how WorldVoice handles character sets shared by multiple languages when detecting text language.

* Language detection timing: Decides whether Unicode-based language detection runs before or after NVDA processes speech commands.
* Assumed language for character sets: Sets the default language for Unicode character sets shared by multiple languages, including Latin characters, CJK characters, Arabic characters, Cyrillic characters, and Devanagari characters. For these characters, WorldVoice chooses the reading language in the following order, skipping languages without an installed voice:
  1. The language being read: if this language itself is written with these characters (as Chinese, Japanese, and Korean are with Han characters), it is kept. For example, Han characters met while reading Japanese are still read in Japanese.
  2. The main language: if the main language is written with these characters, it is used. The main language is the language the document marks, or otherwise the main speech role's language (NVDA may replace it with its interface language when detection runs after NVDA and "Trust voice's language when processing characters and symbols" is off).
  3. The assumed language: only when neither of the above applies is this setting used.
  4. If the language of this setting has no installed voice, another language written with these characters that has an installed voice is used.
* Leading punctuation and symbols: The punctuation, symbols and spaces at the start of each item are read in the language of the first text after them, without first switching to the voice of the previous language.
  * For example, with an English main voice, "(नेपाल)" is read entirely by a Nepali voice, and "（中文）" entirely by a Chinese voice.
  * With number language set to "Follow surrounding text language", ordinary digits (0–9) at the start work the same way; for example, "2024年" is read entirely by a Chinese voice.
  * Punctuation in the middle of an item still follows the language of the text before it. If an item at the start of an utterance has only punctuation, it follows the language of the first text after it.
  * With "Item wait factor" above 0, the settings of punctuation pauses, number pauses, segment pauses and the space pause between CJK and Southeast Asian characters do not change which voice reads each character; at 0, the leading punctuation of an item right after the previous item may still be read by the previous item's voice.
  * With "Language detection timing" set to "After NVDA processes speech commands", this does not apply to symbols NVDA has already replaced with their names (more common with "Punctuation/symbol level" set to "most" or "all"); the language of a name is decided by its own text.

## Notes

* In the NVDA voice settings panel, "Engine", right above "Voice", chooses which speech engine's voices the Voice list and the synth settings ring offer. Choosing an engine switches at once to that engine's voice for the NVDA interface language, or, if there is none, to the engine's first voice.
* If you want to disable a specific speech engine, clear the corresponding checkbox in the WorldVoice speech engine panel.
* eSpeak, OneCore and SAPI5 are built into WorldVoice. Every other speech engine is a package of its own in the "WorldVoice-workspace" folder. Installing WorldVoice 7.2 puts RHVoice, VE and Cerence there. To add another engine or update one, import its zip file with "File Import" in the WorldVoice submenu of the NVDA menu, and restart NVDA. If the voices of an engine do not appear, check in the WorldVoice speech engine panel that the engine is turned on; RHVoice is off at first. VE and Cerence also need their own libraries and voices in the "WorldVoice-workspace" folder; neither WorldVoice nor the zip file contains them, and without them the speech engine panel does not list the engine.

# WorldVoice Changelog

## Next Update

* **RHVoice, VE and Cerence move to the "WorldVoice-workspace" folder:** These three speech engines are now packages of their own. Installing this version puts them into "WorldVoice-workspace" in the NVDA user configuration folder; you do not have to download anything, and your voices and settings stay as they are. If one of them is already there, its program files are replaced with those of this version, while voices and dictionaries are kept. A later version of WorldVoice will no longer bring these engines. Those in the folder will keep working then, and you update them with "File Import".
* **Leading punctuation follows the text after it:** The punctuation, symbols and spaces at the start of each item are now read in the language of the text after them, instead of first going to the previous language (usually the main voice) and then switching voices. For example, with an English main voice, Nepali text that starts with a quotation mark or parenthesis no longer gets an extra voice switch and pause. With number language set to "Follow surrounding text language", ordinary digits at the start work the same way (as in "2024年"). Punctuation in the middle of an item is unchanged. With "Item wait factor" above 0, turning on punctuation pauses, number pauses or other pauses does not affect this rule; at 0, leading punctuation right after the previous item may still follow the previous item. Symbols that NVDA has already replaced with their names when "Language detection timing" is "After NVDA processes speech commands" are an exception.
* **Item pause for numbers at the start or end of an item:** With number language set to a specific language, an item that starts or ends with a number and the item next to it are now also separated by the pause of "Item wait factor"; when the next item starts with a number, the punctuation pause at the end of the previous item and "Remove configured punctuation at pause points" also work as with the other number languages.
* **Digit mode also removes thousands separators:** Like numeric mode, digit mode now removes commas used as thousands separators before reading the digits, so "12,345" is read as "one two three four five" and the comma is no longer read. Other commas, as in "3,14", are still read by their names. With a group size above 0, the commas are removed before grouping; for example, with size 3, "12,345" is read as "1 2 3", "4 5".

## WorldVoice 7.1 Update

* **Long text no longer pauses mid-sentence:** WorldVoice 7.0 split text longer than 100 characters at spaces, so long sentences paused noticeably in the middle even with punctuation pauses off. Text is no longer split by default, as in 6.2. When needed, the new "Segment wait factor" and "Segment length" cut text into segments, with every speech engine.
* **Pitch and spelling settings kept after a pause:** After WorldVoice pauses or switches voices, the pitch, rate, volume and character spelling settings in effect before the pause keep applying instead of going back to their defaults.
* **Speech engines that cannot load are hidden:** The WorldVoice speech engine panel no longer shows speech engines that cannot load. Their enable settings are kept, and they show again when you reopen the panel after adding the missing files. The NVDA log also states in a single line which files are missing instead of logging an error.
* **Script digits go to their script's language:** With number language set to "Follow surrounding text language", digits that belong to a particular script, such as Devanagari or Arabic-Indic digits, are now handed, when the current language is not written in that script, to a language written in it instead of to the main voice, which may not be able to read them. For example, with an English main voice, "२०८१" on its own is read by a Nepali or Hindi voice (following the language assumed for Devanagari characters). Spelling works the same way. Ordinary digits (0–9) and full-width digits are not affected.
* **Speech continues with invalid voice settings:** When a value a voice has saved (such as rate, pitch or variant) is invalid, the default is now used, and speech no longer fails.

## WorldVoice 7 Update

* **Pause around numbers in digit and group modes:** In digit mode and group mode, the number pause now also separates every number from the text next to it, as in "第3章", even when the number is read in the same language as the text. Digits next to letters, as in "1st" or "MP3", are set apart too. Numeric mode, the default, is unchanged. Set the number wait factor to 0 to turn the pause off (this also turns off the pause between numbers). Where a punctuation pause or an item pause falls next to a number, only the longer of the two pauses is heard.
* **Numbers follow the surrounding text language by default:** The "Ignore numbers when detecting text language" option has been removed from the Unicode Detection panel. Number language now offers "Follow surrounding text language" (the default: numbers are read in the language of the text around them) and "Follow main language" (numbers are read in the main language). Earlier versions read numbers in the main language unless the option was checked; choose "Follow main language" to keep that.
* **Hyphens stay with their word:** With a number language, a hyphen right after a word, as in "COVID-19", now stays with the word instead of being read as a minus sign with the number. A sign after a space, as in "-3", still belongs to the number.
* **Full-width and other Unicode digits are numbers:** Number language, number modes, number pauses and the thousands separator rule now also apply to full-width digits and other Unicode decimal digits, such as Arabic-Indic digits.
* **Space pause for Japanese and Southeast Asian text:** The Chinese space wait factor is now the "Space wait factor between CJK and Southeast Asian characters". A space between two characters of Han (including every extension block), kana, Bopomofo, Thai, Lao, Khmer or Myanmar script now gets the pause, also when the two sides are different scripts, as in "漢字 かな". Earlier versions paused only between two common Chinese characters. If the punctuation pause characters include a space, these spaces use the space wait factor between CJK and Southeast Asian characters instead of the punctuation wait factor, as Chinese text already did.
* **Assumed languages for Cyrillic and Devanagari:** The Unicode Detection panel now also lets you choose the language assumed for Cyrillic characters (default Russian) and Devanagari characters (default Hindi). Earlier versions always used the first language with an installed voice in WorldVoice's list for the character set; the defaults keep that behavior.
* **Unicode data updated to 18.0.0:** Unicode detection and the space pause between CJK and Southeast Asian characters now know the characters Unicode 17.0 and 18.0 added, such as the ideographs of CJK Unified Ideographs Extension J and new kana. They are detected and get the space pause like the other Han and kana characters. Small seal script characters, new in 18.0, are a script of their own, not Han: Unicode detection does not switch language for them and they get no space pause.
* **WorldVoice waits for each part of speech to finish playing:** With eSpeak, OneCore, RHVoice or SAPI5, WorldVoice now waits until each part of speech has finished playing before the next part (another voice or a pause) starts, so the next voice or pause no longer begins while the previous part is still playing (SAPI5 needs NVDA 2025.3 or later).
* **Pausing between two parts of speech:** Fixed speech continuing with the next part (another voice or language) when you paused just as one part finished. Speech now stays paused until you resume.
* **Engine list in the Voice settings panel:** In the NVDA voice settings panel, "Engine", right above "Voice", chooses which speech engine's voices the Voice list and the synth settings ring offer. Choosing an engine switches at once to that engine's voice for the NVDA interface language, or, if there is none, to the engine's first voice.
* **Speech roles of other engines are kept:** With "Keep main engine and locale engine consistent" on, switching to another speech engine, for example with "Engine" in the voice settings panel, no longer deletes the locale speech roles of the original engine; they take effect again when you switch back, so browsing the engine list or pressing Cancel loses no settings. Locale speech roles of a disabled speech engine are kept too and take effect again when the engine is enabled again.

## WorldVoice 6 Update

* **Fixed responsiveness during delayed descriptions:** Break tasks are now cancellable, reducing lag when delayed character descriptions are enabled.
* **Improved speech dictionary compatibility:** Speech dictionaries are now applied before the WorldVoice pipeline.
* **Refined pipeline settings internals:** Pipeline settings handling has been refactored for clearer behavior and easier maintenance.
* **Improved voice metadata handling:** Duplicate voice names across engines are now disambiguated, and fallback language descriptions are normalized.
* **Refactored driver architecture:** Engine driver architecture and loading have been redesigned, replacing hard-coded loading with manifest-based discovery.
* **Refined core packaging:** Core driver packaging has been reorganized.
* **Improved Sonic initialization:** Sonic is now initialized lazily on first voice callback.
* **Refined task execution internals:** TaskManager now uses a Future-based design.
* **Improved built-in engine integration:** SAPI5, OneCore, and eSpeak now inherit from the built-in base class.
* **Improved number pronunciation logic:** Number pronunciation and translation logic have been refined.

## WorldVoice 5 Update

* **Added features and settings panels:** Speech Pipeline and Log Record
* **Removed deprecated features and settings panels:** Unicode normalization, number-dot replacement, and other outdated settings
* **Added speech pipeline feature:** Enable WorldVoice's speech pipeline for all synthesizers
* **Added log recording feature:** Capture speech sequences before and after each pipeline step for debugging
* **Added rate boost feature:** Allow rate boost for specific speech engines
* **Improved user experience:** Improved interactions in the Speech Engine and Log Record dialogs
* **Revised interface text:** Updated interface text for a consistent style

## WorldVoice 4 Update

* Integrated the eSpeak engine into the engines supported by WorldVoice.
* Added a rate boost setting to the NVDA voice settings panel.
* Added a voice variant setting to the NVDA voice settings panel.
* If the current engine or voice supports rate boost, the NVDA voice settings panel dynamically displays the rate boost setting UI.
* Users can set rate boost for individual voices in the WorldVoice voice settings panel.
