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

* Keep main engine and locale engine consistent: When enabled, a locale speech role can only be chosen from the speech engine of the main speech role, and only locale speech roles of that engine are used. When the main speech role switches to another engine, the locale speech roles of the original engine are kept: those locales are read by the main speech role for the time being and show no selection in the speech role settings panel, and they take effect again when you switch back to the original engine.
* Keep main speech role and locale speech role consistent: When enabled, the main speech role stays the same as the speech role of the locale of its language (for example, a Chinese voice corresponds to the zh locale and an English voice to the en locale). When you change the main speech role in the NVDA voice settings panel, that locale's speech role changes to the same voice; conversely, when you change that locale's speech role in the WorldVoice speech role settings panel, the main speech role changes with it.
* Keep parameter settings consistent between different speech roles: When enabled, rate, pitch, and volume parameters remain consistent across all speech roles. Changing the settings for any speech role updates the settings for all other speech roles as well.

In WorldVoice, the main speech role is the voice set in the NVDA voice settings panel, while locale speech roles are the voices set in the WorldVoice speech role settings panel.

## Speech Pipeline

Speech pipeline settings control reading behavior related to numbers, pauses, and language processing. The "Effect scope" setting in the Speech Pipeline panel decides which synthesizers the globally supported settings apply to: "All Synthesizers (Global)" applies them to every synthesizer, and "Only WorldVoice Synthesizer" (the default) uses them only in WorldVoice.

* Globally supported speech pipeline settings: global wait factor, number mode, group size, number wait factor, item wait factor, say all wait factor, space wait factor between CJK and Southeast Asian characters, punctuation pause settings, segment pause settings
* WorldVoice-only speech pipeline settings: detect language based on Unicode characters, number language

* Detect language based on Unicode characters: When enabled, WorldVoice determines the language from the Unicode script of the text and switches speech roles accordingly.
* Number language: Chooses the language that reads numbers.
    * Follow surrounding text language (default): ordinary digits (0–9) are read in the language of the text around them; for example, "2024年" is read in Chinese. Some scripts have digits of their own, such as the Devanagari digits "२०८१" and the Arabic-Indic digits "١٢٣", which voices of other languages may not be able to read; if the current language does not use that script, these digits are read in a language that does. When several languages are possible, the order listed under "Assumed language for character sets" below decides.
    * Follow main language: numbers are read in the main language, that is, the language the document marks or the main speech role's language.
    * A specific language: numbers are always read by the speech role of that language.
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
    * Segment length: The most characters in a segment, counting the spaces and punctuation inside it but not the spaces at its start and end. A letter is never separated from its combining marks, and text is never cut right before a hyphen between text and a number (for example, "COVID-19" is cut after the hyphen, and that segment may be one character longer). The count starts again after any other pause and at the start of an utterance. 0 (the default) means no segments.

Globally supported speech pipeline settings can be adjusted through the NVDA voice settings panel or the WorldVoice Speech Pipeline panel. Speech pipeline settings that are not globally supported can only be adjusted through the NVDA voice settings panel.

## Unicode Detection

These options adjust how WorldVoice handles character sets shared by multiple languages when detecting text language.

* Language detection timing: Decides whether Unicode-based language detection runs before or after NVDA processes speech commands.
* Assumed language for character sets: Sets the default language for Unicode character sets shared by multiple languages, including Latin characters, CJK characters, Arabic characters, Cyrillic characters, and Devanagari characters. For these characters, WorldVoice uses the first language in the following order that is written with them and has an installed voice:
    1. The language being read. For example, Han characters met while reading Japanese are still read in Japanese.
    2. The main language: the language the document marks, or otherwise the main speech role's language (NVDA may replace it with its interface language when detection runs after NVDA and "Trust voice's language when processing characters and symbols" is off).
    3. The assumed language, that is, the language chosen in this setting.
    4. Other languages.
* When a switched language can also read the next characters: After WorldVoice's detection has switched to another language (for example, when kana switch Chinese text to Japanese) and meets characters that several languages share (such as Han characters), this setting chooses which order decides the reading language. The two choices differ only when the language being read is one that detection switched to (different from the main language); characters used by only one language (such as kana and Hangul) are not affected.
    * Follow surrounding text language (default): uses the order above, trying the language being read first. For example, with a Chinese main voice and an installed Japanese voice, the kana in "我喜歡ドラえもん，他很可愛" switch WorldVoice to Japanese, and the "他很可愛" after them is read in Japanese too, until WorldVoice switches to another language (for example, at English text), the utterance ends, or the document marks a language.
    * Follow main language: the candidate languages and the conditions are the same as in the order above, but the language being read moves to third place:
        1. The main language.
        2. The assumed language.
        3. The language being read, that is, the language detection switched to.
        4. Other languages.
    * For example, the "他很可愛" above is then read in Chinese, whichever language is assumed for CJK characters; a new item "（他很可愛）" after the kana is also read entirely in Chinese. With a Korean main voice, the "漢字" in "かな漢字" is read in Korean.
    * With "Follow main language", the assumed language is used only when the main language cannot read the characters. For example, with an English main voice and Korean assumed for CJK characters, the "他很可愛" in "ドラえもん，他很可愛" is read in Korean; if the language assumed for CJK characters has no installed voice, it is still read in Japanese.
    * When the language being read cannot read the characters, the two choices give the same result; for example, in "我用iPhone手機", the "手機" after the English goes back to the main language. Nothing changes either when the language being read is the main language (for example, Han characters in a paragraph the document marks as Japanese).
    * With "Follow main language", Han characters after kana or Hangul in Japanese or Korean text with no marked language follow this order too: when the main language can read Han characters (a Chinese, Japanese or Korean main voice), the main language reads them; otherwise the language assumed for CJK characters does. The voice may therefore switch back and forth within a sentence. For example, with a Chinese main voice, the "東京" in "ここは東京です" and the "民主共和國" in "대한민국은 民主共和國이다" are both read in Chinese; with an English main voice and the default Japanese assumed for CJK characters, Japanese text is not affected, while the "民主共和國" in the Korean text is read in Japanese. To have these Han characters read with the Japanese or Korean around them, choose "Follow surrounding text language", or have the document mark the language.
* Leading punctuation and symbols: The punctuation, symbols and spaces at the start of each item are read in the language of the first text after them, without first switching to the voice of the previous language.
    * For example, with an English main voice, "(नेपाल)" is read entirely by a Nepali voice, and "（中文）" entirely by a Chinese voice.
    * With number language set to "Follow surrounding text language", ordinary digits (0–9) at the start work the same way; for example, "2024年" is read entirely by a Chinese voice.
    * Punctuation in the middle of an item still follows the language of the text before it. If an item at the start of an utterance has only punctuation, it follows the language of the first text after it.
    * With "Item wait factor" above 0, the settings of punctuation pauses, number pauses, segment pauses and the space pause between CJK and Southeast Asian characters do not change which voice reads each character; at 0, the leading punctuation of an item right after the previous item may still be read by the previous item's voice.
    * With "Language detection timing" set to "After NVDA processes speech commands", this does not apply to symbols NVDA has already replaced with their names (more common with "Punctuation/symbol level" set to "most" or "all"); the language of a name is decided by its own text.

## Notes

* In the NVDA voice settings panel, "Engine", right above "Voice", chooses which speech engine's voices the Voice list and the synth settings ring offer. Choosing an engine switches at once to that engine's voice for the NVDA interface language, or, if there is none, to the engine's first voice.
* If you want to disable a specific speech engine, clear the corresponding checkbox in the WorldVoice speech engine panel.
* eSpeak, OneCore and SAPI5 are built into WorldVoice; all other speech engines will be separate packages. To add or update a speech engine, choose "File Import" in the WorldVoice submenu of the NVDA menu, import the zip file of that engine, and restart NVDA.

# WorldVoice Changelog

## WorldVoice 7.2 Update

* **RHVoice, VE and Cerence move to the "WorldVoice-workspace" folder:** These three speech engines are now separate packages. Installing this version puts them into "WorldVoice-workspace" in the NVDA user configuration folder; you do not have to download anything, and your voices and settings stay as they are. If one of these engines is already in that folder, its program files are replaced with those of this version, while its voice data and dictionaries are kept. Later versions of WorldVoice will no longer include these three engines; the engines in the folder will keep working then, and you update them with "File Import".
* **Leading punctuation follows the text after it:** The punctuation, symbols and spaces at the start of each item are now read in the language of the text after them, instead of first going to the previous language (usually the main voice) and then switching voices. For example, with an English main voice, Nepali text that starts with a quotation mark or parenthesis no longer gets an extra voice switch and pause. With number language set to "Follow surrounding text language", ordinary digits at the start work the same way (as in "2024年"). Punctuation in the middle of an item is unchanged. With "Item wait factor" above 0, turning on punctuation pauses, number pauses or other pauses does not affect this rule; at 0, leading punctuation right after the previous item may still follow the previous item. Symbols that NVDA has already replaced with their names when "Language detection timing" is "After NVDA processes speech commands" are an exception.
* **Item pause for numbers at the start or end of an item:** With number language set to a specific language, an item that starts or ends with a number and the item next to it are now also separated by the pause of "Item wait factor"; when the next item starts with a number, the punctuation pause at the end of the previous item and "Remove configured punctuation at pause points" also work as with the other number languages.
* **Digit mode also removes thousands separators:** Like numeric mode, digit mode now removes commas used as thousands separators before reading the digits, so "12,345" is read as "one two three four five" and the comma is no longer read. Other commas, as in "3,14", are still read by their names. With a group size above 0, the commas are removed before grouping; for example, with size 3, "12,345" is read as "1 2 3", "4 5".
* **Shared characters after an automatic language switch:** The Unicode Detection panel has a new first option, "When a switched language can also read the next characters". With "Follow main language", after detection has switched to another language (for example, when kana switch Chinese text to Japanese), characters that several languages share (such as Han characters) go to the main language first; the assumed language for the character set is used only when the main language cannot read them, and the switched language is kept only when neither can. Leading punctuation changes with it. For example, with a Chinese main voice, the "他很可愛" in "我喜歡ドラえもん，他很可愛" is read in Chinese. The default, "Follow surrounding text language", keeps the original behavior.
* **Segment pauses no longer turn a hyphen into a minus sign:** When "Segment length" runs out exactly between text and a hyphen, the text is now cut after the hyphen. For example, "COVID-19" is cut into "COVID-" and "19", so "-19" is no longer read as a negative number, and the hyphen is still read by the voice of the text before it.
* **Configuration profiles store only the voice settings changed in them:** Voice parameters (such as rate and pitch) and locale speech roles that were not changed in a configuration profile now follow the normal configuration. Before, just switching to a configuration profile, or using a voice for the first time in it, could copy these settings into it, and later changes in the normal configuration no longer affected it. A locale speech role you clear in a configuration profile is now really cleared, too. When you choose another voice in a configuration profile, NVDA still saves the rate, pitch and other settings of that voice that differ from the normal configuration in the profile along with it. Settings copied earlier are not removed automatically; to make a configuration profile follow the normal configuration again, create it anew.
* **A variant chosen in the speech role settings panel no longer goes back to the old one:** After you change the variant of the main speech role in the speech role settings panel, or change the speech role of the main language and the main speech role with it, restarting NVDA or switching configuration profiles no longer brings back the variant from before the change, and the variant of the previous main speech role is no longer carried over.
* **The automatically chosen voice matches the interface language:** When you use WorldVoice for the first time, or when the saved main speech role can no longer be used (for example, because its speech engine is disabled), a voice for the NVDA interface language is now chosen instead of one for an unrelated language, such as eSpeak's Afrikaans with an English or French interface. The choice is also more accurate when you switch speech engines in the NVDA voice settings panel: if the interface language has no region (such as English) and Windows uses the same language, a voice for the region Windows uses is preferred, such as US English; with a Chinese interface, switching to eSpeak chooses the Mandarin voice. If there is no voice for the language, the first voice is still used. A saved main speech role that can still be used is not affected.
* **A message when a speech engine needs a newer WorldVoice:** Speech engines downloaded separately can now state the WorldVoice version they need. If your WorldVoice is too old, importing the file shows a message and imports nothing, and the existing speech engine is not affected. If such an engine is already in "WorldVoice-workspace", the speech engine panel explains why it cannot be used.
* **Importing a file no longer leaves a speech engine with old and new files mixed:** Imported files are now set aside first and put in place all at once the next time NVDA starts. Before, updating a speech engine in use skipped the files in use and left a mix of old and new files that might not work. If you choose Cancel after an import, the existing speech engine stays as it is until NVDA restarts. If the files cannot be updated (for example, because another program is using them), the existing speech engine stays in use, the update is tried again the next time NVDA starts, and the speech engine panel says so. Voice data and dictionaries that are not in the zip file (such as those you added yourself) are all kept.
* **Language detection timing and effect scope apply as soon as you switch configuration profiles:** The "Language detection timing" and the speech pipeline's "Effect scope" saved in each configuration profile now take effect right after a switch. Before, when two configuration profiles had different language detection timings, the language might not be detected at all after a switch, or be detected twice; with another synthesizer in use, the effect scope did not change with the profile either.
* **The say all pause is kept after reverting the configuration:** After NVDA's "Revert to saved configuration", "Say all wait factor" now stays in effect without restarting NVDA. The same goes for resetting the configuration to factory defaults, except that the pause length goes back to its default.
* **Spelling titles, the focus, selected text, the status bar and the clipboard also follows the language of the characters:** With "Detect language based on Unicode characters" and NVDA's "Trust voice's language when processing characters and symbols" on, spelling these now works like spelling the current line: symbol names and character descriptions use the language of the character instead of always using the language of the main voice. The same goes for characters deleted with the Backspace key.
* **Settings panels no longer miss or change settings:** After you change the speech engines in the speech engine panel and choose not to restart, you are no longer asked again, and clearing a checkbox afterwards is saved correctly. When you press OK in the Unicode Detection panel, languages you did not change stay as they are, even if the list did not offer them before. If WorldVoice is loaded again while the speech role settings panel is open (for example, when you switch to a configuration profile that uses another synthesizer and back) and your changes may not have been saved, a message now asks you to check the settings; the dialog stays open, and changes in other panels are kept. If this panel is emptied because another synthesizer is in use, switch back to WorldVoice, then go to another category and back, and the panel shows the settings again.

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
