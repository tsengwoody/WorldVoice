"""Stand-ins for wx and NVDA's settings GUI, and loaders for WorldVoice's settings UI modules.

The fakes keep only what WorldVoice's panels, dialogs and global plugin touch: controls hold a
value, a selection and an enabled state, sizers keep their items in order and know which are
shown, and ``Bind`` records handlers so ``fire`` can deliver an event the way wx does (the
handler bound last runs first, ``Skip`` passes the event on, and a command event reaches the
panel's handlers after the control's own). A parent keeps its windows in creation order
(``children``, the order NVDA's object navigation follows) apart from its Tab order
(``tab_order``), and a labelled control's label is a window just before it. The loaders run the real add-on
modules against these fakes, so module-level code and the real ``guardErrors`` take part.
"""

import threading
import weakref
from functools import wraps
from types import SimpleNamespace

from addon_loader import ADDON, REF, WORLDVOICE, alias_package, load_definitions, load_source
from nvda_profiles import nvda_source
from nvda_stubs import (
	NormalConf,
	StubModules,
	configobj_stub,
	nvda_extension_points,
	worldvoice_conf,
)
from pipeline_harness import LOG_SWITCH_ORDER

PLUGIN_DIR = ADDON / "globalPlugins/WorldVoice"
# The settings panel modules under PLUGIN_DIR / "panels", each after the ones it imports.
PANEL_MODULES = ("base", "pipeline", "role", "detection", "engine", "log")
NOT_FOUND = -1
# wx.BOTTOM, the border flag NVDA gives each driver row (settingsDialogs.py:1585-1590).
BOTTOM = 0x80


class Control:
	"""A wx window: label, choices, value, selection, enabled state and bound handlers."""

	def __init__(self, parent=None, label=None, choices=None, value=None, **kwargs):
		self.parent, self.label, self.choices, self.value = parent, label, list(choices or []), value
		self.kwargs = kwargs
		self.selection = NOT_FOUND
		self.enabled = True
		self.focused = False
		self.bindings = []
		# Each list SetItems gave, in order: a rebuilt choice list shows up here.
		self.set_items = []
		self.containing_sizer = None
		self.destroyed = False
		# A parent's children stay in creation order: the HWND sibling order NVDA's object
		# navigation follows. Tab order starts the same but is kept apart, since
		# MoveAfterInTabOrder changes only the Tab order.
		for order in (getattr(parent, "children", None), getattr(parent, "tab_order", None)):
			if order is not None:
				order.append(self)

	def __repr__(self):
		return f"<{type(self).__name__} {self.label!r}>"

	def __bool__(self):
		# wxPython: a destroyed window is falsy, which NVDA's "if self.lastControl:" relies on.
		return not self.destroyed

	def __getattribute__(self, name):
		# wxPython: any wx method or property of a destroyed window raises; Python attributes the
		# test reads (label, value, destroyed, ...) stay readable, as on a real dead wrapper.
		if (
			not name.startswith("_")
			and object.__getattribute__(self, "__dict__").get("destroyed")
			and any(name in vars(cls) for cls in type(self).__mro__ if cls is not object)
		):
			raise RuntimeError(f"wrapped C/C++ object of type {type(self).__name__} has been deleted")
		return object.__getattribute__(self, name)

	# Choice
	def Select(self, index):
		self.selection = index

	SetSelection = Select

	def GetCurrentSelection(self):
		return self.selection

	GetSelection = GetCurrentSelection

	@property
	def Selection(self):
		return self.selection

	@Selection.setter
	def Selection(self, index):
		self.selection = index

	def GetStringSelection(self):
		return self.choices[self.selection] if 0 <= self.selection < len(self.choices) else ""

	def SetItems(self, items):
		self.choices = list(items)
		self.selection = NOT_FOUND
		self.set_items.append(list(items))

	# Value controls
	def SetValue(self, value):
		self.value = value

	def GetValue(self):
		return self.value

	def IsChecked(self):
		return bool(self.value)

	# Window
	def Enable(self, enable=True):
		self.enabled = bool(enable)

	def Disable(self):
		self.enabled = False

	def IsEnabled(self):
		return self.enabled

	def Bind(self, event, handler, source=None):
		self.bindings.append((event, handler))

	def Unbind(self, event):
		"""Disconnect one handler of event, as wx's Unbind without a handler does; True if one was."""
		for index, (bound, _handler) in enumerate(self.bindings):
			if bound == event:
				del self.bindings[index]
				return True
		return False

	def SetFocus(self):
		self.focused = True

	def Wrap(self, width):
		pass

	def SetBackgroundColour(self, colour):
		self.background = colour

	def GetContainingSizer(self):
		return self.containing_sizer

	def MoveAfterInTabOrder(self, other):
		"""Move this window after other in Tab order only; its place among the children stays."""
		if isinstance(other, Control) and not other:
			raise RuntimeError(f"wrapped C/C++ object of type {type(other).__name__} has been deleted")
		# wx asserts when other is not a sibling; the fake must not silently leave the order alone.
		assert getattr(other, "parent", None) is self.parent, f"{other!r} is not a sibling of {self!r}"
		tab_order = getattr(self.parent, "tab_order", None)
		if tab_order is not None and self in tab_order and other in tab_order:
			tab_order.remove(self)
			tab_order.insert(tab_order.index(other) + 1, self)


class CheckBox(Control):
	pass


class Choice(Control):
	pass


class Slider(Control):
	"""A wx.Slider: SetValue moves it without an event, as the constructor's value does.

	Neither is clamped to the range, so a test sees the value that the caller passed. A step is None
	until the caller sets it.
	"""

	LineSize = PageSize = None

	def SetLineSize(self, size):
		self.LineSize = size

	def SetPageSize(self, size):
		self.PageSize = size

	@property
	def Value(self):
		return self.GetValue()

	@property
	def Min(self):
		return self.kwargs["minValue"]

	@property
	def Max(self):
		return self.kwargs["maxValue"]

	@property
	def Handle(self):
		return id(self)

	def GetId(self):
		return id(self)

	def ProcessEvent(self, event):
		"""Deliver a slider event to the slider's handlers, then to those its panel bound for it."""
		assert (event.type, event.id) == ("slider updated", self.GetId())
		return deliver(event, self, EVT_SLIDER, self.parent)


class CommandEvent:
	"""A wx.CommandEvent made by the program: it has an id, by which wx finds the handlers, but no object."""

	def __init__(self, type, id):
		self.type, self.id = type, id
		self.skipped = False

	def SetInt(self, value):
		self.value = value

	def GetEventObject(self):
		return None

	def Skip(self):
		self.skipped = True


class KeyEvent:
	"""A wx.KeyEvent of EVT_CHAR; a skipped one is left to Windows."""

	def __init__(self, key):
		self.KeyCode = key
		self.skipped = False

	def Skip(self):
		self.skipped = True


def enhanced_slider(wx):
	"""NVDA's own EnhancedInputSlider over wx, which has the fake Slider."""
	win_user = SimpleNamespace(
		EVENT_OBJECT_VALUECHANGE=0x800E,
		OBJID_CLIENT=-4,
		CHILDID_SELF=0,
		user32=SimpleNamespace(NotifyWinEvent=lambda *args: None),
	)
	return load_definitions(
		nvda_source("gui/nvdaControls.py"),
		["EnhancedInputSlider"],
		{"wx": wx, "winUser": win_user, "user32": win_user.user32},
	)["EnhancedInputSlider"]


def moveSlider(slider, value):
	"""Move an EnhancedInputSlider as the user does: its SetValue, which NVDA's keys use, sends the event."""
	assert type(slider) is not Slider
	slider.SetValue(value)


def pressKey(slider, key):
	"""Send one of the WXK_ keys to the slider; return False if NVDA leaves it to Windows."""
	event = KeyEvent(key)
	if not deliver(event, slider, EVT_CHAR):
		raise LookupError(f"nothing handles keys in {slider!r}")
	return not event.skipped


class TextCtrl(Control):
	pass


class SpinCtrl(Control):
	"""A wx.SpinCtrl, made with keyword arguments only (min, max, initial), as the panels make it.

	Neither the initial value nor SetValue is clamped to min..max, and GetValue returns what was
	set, so a test sees the value the panel passed rather than one the fake corrected.
	"""

	def __init__(self, parent=None, *, min=0, max=100, initial=0, **kwargs):
		super().__init__(parent, value=initial, **kwargs)
		self.min, self.max = min, max

	def GetMin(self):
		return self.min

	def GetMax(self):
		return self.max


class SelectOnFocusSpinCtrl(SpinCtrl):
	"""NVDA's gui.nvdaControls.SelectOnFocusSpinCtrl: a wx.SpinCtrl that selects its value on focus."""


class StaticText(Control):
	def Wrap(self, width):
		self.wrapped_at = width


class Label(StaticText):
	"""The StaticText NVDA's LabeledControlHelper makes just before a labelled control, in its row."""


class StaticBox(Control):
	pass


class Spacer:
	"""The empty space a sizer adds with AddSpacer: neither a window nor a sizer."""

	def __init__(self, size):
		self.size = size

	def __repr__(self):
		return f"<Spacer {self.size}>"


class SizerItem:
	"""A wxSizerItem. wx deletes the item when it is detached, so reading a detached one raises."""

	def __init__(self, item, proportion=0, flag=0, border=0):
		self.item, self.proportion, self.flag, self.border = item, proportion, flag, border
		self.shown = True
		self.deleted = False

	def _alive(self):
		if self.deleted:
			raise RuntimeError("wxSizerItem was deleted by Detach")
		return self

	def GetSizer(self):
		return self._alive().item if isinstance(self.item, Sizer) else None

	def GetWindow(self):
		return None if isinstance(self._alive().item, Sizer | Spacer) else self.item

	def GetProportion(self):
		return self._alive().proportion

	def GetFlag(self):
		return self._alive().flag

	def GetBorder(self):
		return self._alive().border

	def SetFlag(self, flag):
		self._alive().flag = flag

	def SetBorder(self, border):
		self._alive().border = border


class Sizer:
	"""A wx sizer: its items in order, each shown or hidden."""

	def __init__(self, *args, **kwargs):
		self.items = []
		self.layouts = 0

	def _place(self, item):
		if isinstance(item, Control):
			item.containing_sizer = self

	def Add(self, item, proportion=0, flag=0, border=0):
		self._place(item)
		self.items.append(SizerItem(item, proportion, flag, border))

	def AddSpacer(self, size):
		self.items.append(SizerItem(Spacer(size)))

	def Insert(self, index, item, proportion=0, flag=0, border=0):
		# wx release builds drop an item inserted past the end (wxCHECK_MSG in wxSizer::Insert),
		# where list.insert would clamp the index; fail instead of hiding the lost row.
		assert 0 <= index <= len(self.items), f"index {index} out of range for {len(self.items)} items"
		self._place(item)
		self.items.insert(index, SizerItem(item, proportion, flag, border))

	def _find(self, item):
		for entry in self.items:
			if entry.item is item:
				return entry
		raise LookupError(f"{item!r} is not in this sizer")

	def GetItem(self, item):
		return self._find(item)

	def GetChildren(self):
		return list(self.items)

	def Detach(self, item):
		entry = self._find(item)
		self.items.remove(entry)
		entry.deleted = True

	def Show(self, item):
		self._find(item).shown = True

	def Hide(self, item):
		self._find(item).shown = False

	def IsShown(self, item):
		return self._find(item).shown

	def Layout(self):
		self.layouts += 1

	def Clear(self, delete_windows=False):
		"""Remove every item; with delete_windows, wx destroys the windows they hold, labels too."""
		if delete_windows:
			for window in self.windows():
				window.destroyed = True
				for name in ("children", "tab_order"):
					order = getattr(window.parent, name, None)
					if order is not None and window in order:
						order.remove(window)
		self.items = []

	def _expanded(self):
		result = []
		for entry in self.items:
			result.extend(entry.item._expanded() if isinstance(entry.item, Sizer) else [entry.item])
		return result

	def windows(self):
		"""Every window in this sizer and the sizers it holds, labels included."""
		return [item for item in self._expanded() if isinstance(item, Control)]

	def contents(self):
		"""Every item but labels, with nested sizers expanded in place."""
		return [item for item in self._expanded() if not isinstance(item, Label)]

	def controls(self):
		return [item for item in self.contents() if isinstance(item, Control)]


class StaticBoxSizer(Sizer):
	def __init__(self, box, orient=None):
		super().__init__()
		self.box = box


class BoxSizerHelper:
	"""NVDA's guiHelper.BoxSizerHelper: each labelled control gets a row in the given sizer.

	As in NVDA (gui/guiHelper.py addItem), every item but the helper's first is preceded by a
	spacer, so a test can see a spacer left behind when a row is moved.
	"""

	SPACE = 10

	def __init__(self, parent, orientation=None, sizer=None):
		self.parent = parent
		self.sizer = sizer if sizer is not None else Sizer()
		self.hasFirstItemBeenAdded = False

	def addLabeledControl(self, label, cls, **kwargs):
		# NVDA's LabeledControlHelper (gui/guiHelper.py:288-291): the label, then the control, in one row.
		row = Sizer()
		row.Add(Label(self.parent, label=label))
		control = cls(self.parent, **kwargs)
		control.label = label
		row.Add(control)
		self.addItem(row)
		return control

	def addItem(self, item, **kwargs):
		if self.hasFirstItemBeenAdded:
			self.sizer.AddSpacer(self.SPACE)
		self.sizer.Add(item)
		self.hasFirstItemBeenAdded = True
		return item


class Event:
	def __init__(self, source=None):
		self.source = source
		self.skipped = False

	def GetEventObject(self):
		return self.source

	def IsChecked(self):
		return bool(self.source.GetValue())

	def GetSelection(self):
		# wx.CommandEvent: a choice event carries the selection, which NVDA's changers read.
		return self.source.GetSelection()

	def Skip(self):
		self.skipped = True


def fire(control, event_type, *, panel=None):
	"""Deliver event_type from control as wx would and return the event.

	Handlers bound on the control run first, then the event propagates to those the panel bound
	for this control; within each, the one bound last runs first and the event goes on only after
	Skip().
	"""
	event = Event(control)
	if not deliver(event, control, event_type, panel):
		raise LookupError(f"nothing handles {event_type} from {control!r}")
	return event


def deliver(event, control, event_type, panel=None):
	"""Run the handlers of event_type from control in the order of fire; return whether there are any."""
	handlers = [h for e, h in reversed(control.bindings) if e == event_type]
	if panel is not None:
		handlers += [h for e, h, source in reversed(panel.bindings) if e == event_type and source is control]
	for handler in handlers:
		event.skipped = False
		handler(event)
		if not event.skipped:
			break
	return bool(handlers)


class SettingsPanel:
	"""NVDA's gui.settingsDialogs.SettingsPanel as far as WorldVoice's panels reach it."""

	panelDescription = ""
	# NVDA hides the panel while the dialog shows another category.
	shown = True

	def __init__(self):
		self.bindings = []
		self.children = []
		self.tab_order = []

	def IsShown(self):
		return self.shown

	def onPanelActivated(self):
		self.shown = True

	def onPanelDeactivated(self):
		self.shown = False

	def scaleSize(self, size):
		return size * 2

	def Bind(self, event, handler, source=None):
		self.bindings.append((event, handler, source))

	def GetBackgroundColour(self):
		return "panel colour"

	def GetSize(self):
		return (600, 400)


class CategoryEvent:
	"""The list event for choosing another category; it is skipped when NVDA has nothing to change."""

	def __init__(self, index):
		self.index = index
		self.Skipped = False

	def GetIndex(self):
		return self.index

	def Skip(self):
		self.Skipped = True


class MultiCategorySettingsDialog:
	"""NVDA's dialog as far as its title goes: makeSettings runs in __init__ and shows the first category.

	currentCategory is an instance of the category's class, which this dialog does not build.
	"""

	title = ""

	def __init__(self, parent):
		self.parent = parent
		self.opened_with = list(self.categoryClasses)
		self.currentCategory = None
		# Each title set, in order.
		self.titles = []
		self.makeSettings(Sizer())

	def makeSettings(self, settingsSizer):
		self._showCategory(0)

	def _showCategory(self, index):
		self.currentCategory = self.categoryClasses[index].__new__(self.categoryClasses[index])

	def onCategoryChange(self, evt):
		if evt.GetIndex() != self.categoryClasses.index(type(self.currentCategory)):
			self._showCategory(evt.GetIndex())
		else:
			evt.Skip()

	def SetTitle(self, title):
		self.title = title
		self.titles.append(title)


class DriverSetting:
	def __init__(self, id, displayName=None):
		self.id, self.displayName = id, displayName or id

	def __repr__(self):
		return f"<{type(self).__name__} {self.id}>"


class NumericDriverSetting(DriverSetting):
	pass


class BooleanDriverSetting(DriverSetting):
	pass


class VoiceSettingsPanel(SettingsPanel):
	"""NVDA's VoiceSettingsPanel (AutoSettingsMixin) as far as WorldVoice's subclass reaches it.

	Controls are made as NVDA makes them: a slider or a choice in its own sizer, a checkbox as
	itself, each inserted after the driver controls made before it and bound to write the
	setting. makeSettings updates the driver controls, then adds NVDA's own controls after them.
	load_voice_panel adds NVDA's own _updateValueForControl.
	"""

	def __init__(self, driver):
		super().__init__()
		self.sizerDict = {}
		self.lastControl = None
		self._driver = driver
		self.settingsSizer = Sizer()
		self.base_calls = []

	@property
	def driver(self):
		return self._driver

	def getSettings(self):
		return self._driver

	def _getSettingsStorage(self):
		return self._driver

	def _createNewControl(self, setting, settingsStorage):
		value = getattr(settingsStorage, setting.id)
		if isinstance(setting, BooleanDriverSetting):
			control = made = CheckBox(self, label=setting.displayName, value=value)
			setattr(self, f"{setting.id}Checkbox", control)
			control.Bind(EVT_CHECKBOX, lambda event: setattr(settingsStorage, setting.id, event.IsChecked()))
		elif isinstance(setting, NumericDriverSetting):
			made = Sizer()
			# NVDA's LabeledControlHelper makes the label first, in the same row.
			made.Add(Label(self, label=f"{setting.displayName}:"))
			control = Slider(self, label=setting.displayName, value=value)
			setattr(self, f"{setting.id}Slider", control)
			made.Add(control)
		else:
			# NVDA makes a choice row through _getSettingMaker, so a subclass can override the maker.
			made = self._makeStringSettingControl(setting, settingsStorage)
			control = getattr(self, f"{setting.id}List")
		# NVDA moves each new driver control after the previous one (settingsDialogs.py:1457-1459).
		if self.lastControl:
			control.MoveAfterInTabOrder(self.lastControl)
		self.lastControl = control
		self.sizerDict[setting.id] = made
		self.settingsSizer.Insert(len(self.sizerDict) - 1, made, border=10, flag=BOTTOM)

	def _makeStringSettingControl(self, setting, settingsStorage):
		"""NVDA's choice row: its label, then a wx.Choice over available<Id>s, bound to write the setting."""
		made = Sizer()
		made.Add(Label(self, label=f"{setting.displayName}:"))
		options = list(getattr(self.getSettings(), f"available{setting.id.capitalize()}s").values())
		setattr(self, f"_{setting.id}s", options)
		control = Choice(self, label=setting.displayName, choices=[x.displayName for x in options])
		control.Select([x.id for x in options].index(getattr(settingsStorage, setting.id)))
		setattr(self, f"{setting.id}List", control)

		def write(event, id=setting.id):
			# NVDA's StringDriverSettingChanger: the option at the selection, from the list in use.
			options = getattr(self, f"_{id}s")
			setattr(settingsStorage, id, options[event.GetEventObject().GetSelection()].id)

		control.Bind(EVT_CHOICE, write)
		made.Add(control)
		return made

	def updateDriverSettings(self, changedSetting=None):
		# NVDA's version: hide unsupported controls, then update or create the supported ones.
		settingsInst = self.getSettings()
		for name, sizer in self.sizerDict.items():
			if name != changedSetting and not settingsInst.isSupported(name):
				self.settingsSizer.Hide(sizer)
		for setting in settingsInst.supportedSettings:
			if setting.id == changedSetting:
				continue
			if setting.id in self.sizerDict:
				self._updateValueForControl(setting, self._getSettingsStorage())
			elif not setting.id.startswith("_"):
				self._createNewControl(setting, self._getSettingsStorage())
		self.settingsSizer.Layout()

	def makeSettings(self, settingsSizer):
		self.base_calls.append("makeSettings")
		self.updateDriverSettings()
		helper = BoxSizerHelper(self, sizer=settingsSizer)
		self.autoLanguageSwitchingCheckbox = helper.addItem(
			CheckBox(self, label="Automatic language switching (when supported)"),
		)

	def onSave(self):
		self.base_calls.append("onSave")
		# NVDA's (settingsDialogs.py:1630-1631).
		saveSettings = getattr(self.getSettings(), "saveSettings", None)
		if saveSettings is not None:
			saveSettings()

	def onDiscard(self):
		self.base_calls.append("onDiscard")
		# NVDA's (settingsDialogs.py:1621-1628): wx closes combo boxes on cancel, so their one change
		# handler goes first; then the driver reloads its saved settings.
		for settingId in self.sizerDict:
			if combo := getattr(self, f"{settingId}List", None):
				combo.Unbind(EVT_CHOICE)
		loadSettings = getattr(self.getSettings(), "loadSettings", None)
		if loadSettings is not None:
			loadSettings()

	def refreshGui(self):
		# NVDA's AutoSettingsMixin.refreshGui once the settings instance changed (a synth change):
		# every row and window goes, then makeSettings runs again on the same panel. NVDA leaves
		# lastControl as it was, and so does this.
		self.sizerDict.clear()
		self.settingsSizer.Clear(delete_windows=True)
		self.makeSettings(self.settingsSizer)
		self.settingsSizer.Layout()


EVT_CHECKBOX, EVT_CHOICE, EVT_SLIDER, EVT_CHAR, EVT_MENU, EVT_WINDOW_DESTROY = (
	"EVT_CHECKBOX",
	"EVT_CHOICE",
	"EVT_SLIDER",
	"EVT_CHAR",
	"EVT_MENU",
	"EVT_WINDOW_DESTROY",
)


class MenuItem:
	def __init__(self, label, help=None, submenu=None):
		self.label, self.help, self.submenu = label, help, submenu
		self.destroyed = False

	def Destroy(self):
		self.destroyed = True
		for item in self.submenu.items if self.submenu else ():
			item.Destroy()


class Menu:
	def __init__(self):
		self.items = []

	def Append(self, id, label, help=None):
		item = MenuItem(label, help)
		self.items.append(item)
		return item

	def Insert(self, position, id, label, submenu):
		item = MenuItem(label, submenu=submenu)
		self.items.insert(position, item)
		return item

	def Remove(self, item):
		self.items.remove(item)


def fake_wx(stubs):
	"""Register a wx module made of the fakes above and return it.

	CallAfter only records: tests run what was scheduled through ``wx.called_after``.
	"""
	wx = stubs.module(
		"wx",
		Control=Control,
		CheckBox=CheckBox,
		Choice=Choice,
		Slider=Slider,
		TextCtrl=TextCtrl,
		SpinCtrl=SpinCtrl,
		StaticText=StaticText,
		StaticBox=StaticBox,
		StaticBoxSizer=StaticBoxSizer,
		BoxSizer=Sizer,
		Menu=Menu,
		EVT_CHECKBOX=EVT_CHECKBOX,
		EVT_CHOICE=EVT_CHOICE,
		EVT_SLIDER=EVT_SLIDER,
		EVT_CHAR=EVT_CHAR,
		CommandEvent=CommandEvent,
		wxEVT_COMMAND_SLIDER_UPDATED="slider updated",
		**{f"WXK_{key}": key for key in ("UP", "DOWN", "PAGEUP", "PAGEDOWN", "HOME", "END", "LEFT", "RIGHT")},
		EVT_MENU=EVT_MENU,
		EVT_WINDOW_DESTROY=EVT_WINDOW_DESTROY,
		NOT_FOUND=NOT_FOUND,
		ID_ANY=-1,
		ID_OK=5100,
		ID_CANCEL=5101,
		OK=0x4,
		YES=0x2,
		NO=0x8,
		CANCEL=0x10,
		ICON_WARNING=0x100,
		ICON_ERROR=0x200,
		ICON_INFORMATION=0x800,
		VERTICAL=0x8,
		EXPAND=0x2000,
		BOTTOM=BOTTOM,
		SL_HORIZONTAL=0x4,
		TE_READONLY=0x10,
		TE_MULTILINE=0x20,
		TE_WORDWRAP=0x1,
		BORDER_NONE=0x200000,
		called_after=[],
	)
	wx.CallAfter = lambda function, *args: wx.called_after.append((function, args))
	wx.GetTopLevelParent = lambda window: window.top_level_parent
	return wx


def gui_stubs(monkeypatch, *, answers=None):
	"""Register the NVDA GUI modules every settings UI module imports; return them as one namespace.

	gui.messageBox records (message, caption, style) and answers from answers, else wx.OK.
	"""
	stubs = StubModules(monkeypatch)
	stubs.translation()
	wx = fake_wx(stubs)
	shown, logged, popped = [], [], []
	answers = list(answers or [])

	def message_box(message, caption, style=0, parent=None):
		shown.append((message, caption, style))
		return answers.pop(0) if answers else wx.OK

	main_frame = SimpleNamespace(
		popupSettingsDialog=lambda dialog, *args: popped.append(dialog),
		onSaveConfigurationCommand=lambda event: popped.append("save configuration"),
	)
	gui = stubs.module("gui", messageBox=message_box, mainFrame=main_frame, _isDebug=lambda: False)
	gui.__path__ = []
	# modal_dialogs holds what NVDA counts as an open question.
	modal_dialogs = []
	stubs.module(
		"gui.message",
		displayDialogAsModal=lambda dialog: dialog.ShowModal(),
		isModalMessageBoxActive=lambda: bool(modal_dialogs),
	)
	gui.guiHelper = stubs.module("gui.guiHelper", BoxSizerHelper=BoxSizerHelper)
	gui.nvdaControls = stubs.module(
		"gui.nvdaControls",
		SelectOnFocusSpinCtrl=SelectOnFocusSpinCtrl,
		EnhancedInputSlider=enhanced_slider(wx),
	)
	gui.settingsDialogs = stubs.module(
		"gui.settingsDialogs",
		SettingsPanel=SettingsPanel,
		MultiCategorySettingsDialog=MultiCategorySettingsDialog,
		VoiceSettingsPanel=VoiceSettingsPanel,
		PANEL_DESCRIPTION_WIDTH=544,
	)

	def record(level):
		return lambda *args, **kwargs: logged.append((level, args[0] if args else None))

	log = SimpleNamespace(
		**{
			level: record(level)
			for level in ("debug", "debugWarning", "info", "warning", "error", "exception")
		},
	)
	stubs.module("logHandler", log=log)
	stubs.module("addonHandler", initTranslation=lambda: None)
	return SimpleNamespace(
		stubs=stubs,
		wx=wx,
		gui=gui,
		shown=shown,
		answers=answers,
		logged=logged,
		popped=popped,
		modal_dialogs=modal_dialogs,
	)


def load_utils(monkeypatch):
	"""The real globalPlugins/WorldVoice/utils.py against the GUI stubs."""
	env = gui_stubs(monkeypatch)
	env.module = load_source(monkeypatch, "worldvoice_ui_utils", PLUGIN_DIR / "utils.py")
	return env


def _pipeline_ui(monkeypatch, stubs, conf):
	"""The real pipeline settings, layout rules and control builder; return (settings, controls).

	The alias packages have no submodules of their own, so every module the panels import from
	the synth package is loaded here, after the GUI stubs it needs.
	"""
	stubs.module("config", conf=conf)
	configobj_stub(stubs)
	alias_package(monkeypatch, "synthDrivers")
	alias_package(monkeypatch, "synthDrivers.WorldVoice")
	alias_package(monkeypatch, "synthDrivers.WorldVoice.pipeline")
	alias_package(monkeypatch, "synthDrivers.WorldVoice.ui")
	load_source(monkeypatch, "synthDrivers.WorldVoice.globalSwitches", WORLDVOICE / "globalSwitches.py")
	load_source(monkeypatch, "synthDrivers.WorldVoice.listeners", WORLDVOICE / "listeners.py")
	load_source(monkeypatch, "synthDrivers.WorldVoice.numberLanguage", WORLDVOICE / "numberLanguage.py")
	settings = load_source(
		monkeypatch,
		"synthDrivers.WorldVoice.pipeline.settings",
		WORLDVOICE / "pipeline/settings.py",
	)
	load_source(
		monkeypatch,
		"synthDrivers.WorldVoice.ui.panelLayout",
		WORLDVOICE / "ui/panelLayout.py",
	)
	controls = load_source(
		monkeypatch,
		"synthDrivers.WorldVoice.ui.controls",
		WORLDVOICE / "ui/controls.py",
	)
	return settings, controls


def load_ui_controls(monkeypatch, *, conf=None):
	"""The real ui/controls.py and the pipeline settings it builds controls for."""
	env = gui_stubs(monkeypatch)
	env.conf = conf if conf is not None else worldvoice_conf()
	env.settings, env.controls = _pipeline_ui(monkeypatch, env.stubs, env.conf)
	return env


def dialog_conf(**sections):
	"""NVDA's configuration for the settings dialog: worldvoice_conf(**sections) and an empty speech section."""
	return NormalConf(worldvoice_conf(**sections), speech={"WorldVoice": {}})


class PipelineLog:
	"""The pipeline log service the plugin switches."""

	def __init__(self, enabled=False, calls=None):
		self.enabled = enabled
		self.calls = [] if calls is None else calls

	def enable(self):
		self.enabled = True
		self.calls.append("enable")

	def disable(self):
		self.enabled = False
		self.calls.append("disable")

	def export(self):
		self.calls.append("export")


def load_settings_dialog(
	monkeypatch,
	*,
	conf=None,
	synth=None,
	engines=(),
	too_new=None,
	waiting=(),
	answers=None,
):
	"""The real dialog.py and panels/, their real utils, pipeline settings and pipeline context.

	``env.module`` is the dialog module, which imports every panel class it offers;
	``env.panels.<name>`` is each panel module of PANEL_MODULES, where a test replaces a name the
	panel looks up. conf defaults to a fresh WorldVoice profile plus an empty speech section;
	synth is what getSynth returns (``env.current[0]`` changes it later). engines are (name,
	label, default) for ENGINE_SPECS, and those in too_new, {name: version}, need that newer
	WorldVoice; waiting is WAITING_IMPORTS. available_engine_specs leaves out the names in
	``env.unavailable_engines``, and get_engine_enabled reads the stored flag. ``env.pipeline_log`` is
	the real pipeline log service; its export and the prompts are recorded in ``env.log_calls``. Tests
	replace RolePanelPresenter on ``env.panels.role``.
	"""
	env = gui_stubs(monkeypatch, answers=answers)
	stubs = env.stubs
	env.conf = conf if conf is not None else dialog_conf()
	env.current = [synth]
	env.queued = []
	env.beeps = []
	env.restarts, env.later = [], []
	env.restart = lambda: env.restarts.append(list(env.modal_dialogs))
	stubs.module(
		"core",
		restart=env.restart,
		callLater=lambda delay, function: env.later.append(function),
	)
	stubs.module("tones", beep=lambda *args: env.beeps.append(args))
	stubs.module(
		"queueHandler",
		eventQueue="event queue",
		queueFunction=lambda queue, function: env.queued.append((queue, function)),
	)
	env.voice_changes = []
	stubs.module(
		"synthDriverHandler",
		getSynth=lambda: env.current[0],
		changeVoice=lambda synth, voice: env.voice_changes.append((synth, voice)),
	)
	env.settings, env.controls = _pipeline_ui(monkeypatch, stubs, env.conf)
	env.pipeline_settings = env.settings.pipeline_settings
	load_source(
		monkeypatch,
		"synthDrivers.WorldVoice.languageDetection.scriptLanguages",
		WORLDVOICE / "languageDetection/scriptLanguages.py",
	)
	env.detection_settings = load_source(
		monkeypatch,
		"synthDrivers.WorldVoice.languageDetection.settings",
		WORLDVOICE / "languageDetection/settings.py",
	).detection_settings
	env.engine_specs = tuple(
		SimpleNamespace(
			name=name,
			label=label,
			default_enabled=default,
			needs_worldvoice=(too_new or {}).get(name),
		)
		for name, label, default in engines
	)

	# The flag is read by the add-on's own engine discovery rules.
	alias_package(monkeypatch, "worldvoice_ui_engines", WORLDVOICE)
	alias_package(monkeypatch, "worldvoice_ui_engines.engineRegistry", WORLDVOICE / "engineRegistry")
	load_source(monkeypatch, "worldvoice_ui_engines.bringup", WORLDVOICE / "bringup.py")
	discovery = load_source(
		monkeypatch,
		"worldvoice_ui_engines.engineRegistry.discovery",
		WORLDVOICE / "engineRegistry/discovery.py",
	)

	def get_engine_enabled(name, section):
		(spec,) = [spec for spec in env.engine_specs if spec.name == name]
		return discovery.get_engine_enabled(section, spec)

	# A test names the engines whose ready check fails; the panel lists only the others.
	env.unavailable_engines = set()
	stubs.module(
		"synthDrivers.WorldVoice.engineRegistry",
		ENGINE_SPECS=env.engine_specs,
		WAITING_IMPORTS=[SimpleNamespace(archive=archive, too_new=refused) for archive, refused in waiting],
		WORLDVOICE_VERSION="7.2",
		available_engine_specs=lambda: tuple(
			spec for spec in env.engine_specs if spec.name not in env.unavailable_engines
		),
		get_engine_enabled=get_engine_enabled,
	)
	stubs.module(
		"synthDrivers.WorldVoice.pipeline.registry",
		LOG_SWITCHES=tuple(LOG_SWITCH_ORDER),
		pl=None,
	)
	load_source(monkeypatch, "synthDrivers.WorldVoice.pipeline.context", WORLDVOICE / "pipeline/context.py")
	env.log_calls = []
	env.export_answer = [False]
	env.confirm_answer = [env.wx.YES]
	package = "worldvoice_ui_test"
	alias_package(monkeypatch, package, PLUGIN_DIR)
	pipeline_log = load_source(monkeypatch, package + ".pipelineLog", PLUGIN_DIR / "pipelineLog.py")
	env.pipeline_log = pipeline_log.pipelineLogService
	env.pipeline_log.export = lambda: env.log_calls.append("export")
	pipeline_log.askExport = lambda: env.log_calls.append("ask export") or env.export_answer[0]
	pipeline_log.confirmEnable = lambda *, allowCancel: (
		env.log_calls.append(("confirm", allowCancel)) or env.confirm_answer[0]
	)
	stubs.module(package + ".rolePresenter", RolePanelPresenter=None)
	# Loaded here, not by the relative imports, so they leave sys.modules after the test.
	load_source(monkeypatch, package + ".utils", PLUGIN_DIR / "utils.py")
	alias_package(monkeypatch, package + ".panels", PLUGIN_DIR / "panels")
	env.panels = SimpleNamespace(
		**{
			name: load_source(monkeypatch, f"{package}.panels.{name}", PLUGIN_DIR / "panels" / f"{name}.py")
			for name in PANEL_MODULES
		},
	)
	env.module = load_source(monkeypatch, package + ".dialog", PLUGIN_DIR / "dialog.py")
	return env


def make_panel(cls):
	"""A panel instance without NVDA's constructor, which would call makeSettings itself."""
	panel = cls.__new__(cls)
	SettingsPanel.__init__(panel)
	return panel


def build_panel(env, name):
	"""Open the settings panel whose class env.module calls name; return it and its sizer."""
	panel = make_panel(getattr(env.module, name))
	sizer = Sizer()
	panel.makeSettings(sizer)
	return panel, sizer


def load_voice_panel(monkeypatch, *, conf=None):
	"""The real synthDrivers/WorldVoice/ui/voicePanel.py with real pipeline settings.

	env.updated has the id of each setting whose control NVDA's own _updateValueForControl updated.
	"""
	env = gui_stubs(monkeypatch)
	env.updated = []
	update = load_definitions(
		nvda_source("gui/settingsDialogs.py"),
		["AutoSettingsMixin._updateValueForControl"],
		{"NumericDriverSetting": NumericDriverSetting, "BooleanDriverSetting": BooleanDriverSetting},
	)["_updateValueForControl"]

	def updateValueForControl(self, setting, settingsStorage):
		env.updated.append(setting.id)
		update(self, setting, settingsStorage)

	monkeypatch.setattr(VoiceSettingsPanel, "_updateValueForControl", updateValueForControl, raising=False)
	env.conf = conf if conf is not None else worldvoice_conf()
	env.settings, env.controls = _pipeline_ui(monkeypatch, env.stubs, env.conf)
	env.pipeline_settings = env.settings.pipeline_settings
	env.stubs.module("autoSettingsUtils").__path__ = []
	env.stubs.module(
		"autoSettingsUtils.driverSetting",
		DriverSetting=DriverSetting,
		NumericDriverSetting=NumericDriverSetting,
		BooleanDriverSetting=BooleanDriverSetting,
	)
	env.cancels = []
	speech = env.stubs.module("speech", cancelSpeech=lambda: env.cancels.append(True))
	# NVDA's own setting changers, which the panel's engine changer derives from.
	changers = load_definitions(
		REF / "nvda/source/gui/settingsDialogs.py",
		["DriverSettingChanger", "StringDriverSettingChanger"],
		{
			"weakref": weakref,
			"speech": speech,
			# NVDA's also updates the settings ring and loads the voice dictionary.
			"changeVoice": lambda synth, voice: setattr(synth, "voice", voice),
		},
	)
	env.gui.settingsDialogs.DriverSettingChanger = changers["DriverSettingChanger"]
	env.gui.settingsDialogs.StringDriverSettingChanger = changers["StringDriverSettingChanger"]
	env.module = load_source(
		monkeypatch,
		"synthDrivers.WorldVoice.ui.voicePanel",
		WORLDVOICE / "ui/voicePanel.py",
	)
	return env


def load_global_plugin(monkeypatch, *, secure=False, log_enabled=False):
	"""The real globalPlugins/WorldVoice/__init__.py with its collaborators recorded in env.calls.

	env.config has NVDA's two configuration events; a test notifies them with NVDA's arguments.
	"""
	env = gui_stubs(monkeypatch)
	stubs = env.stubs
	env.calls = []
	calls = env.calls

	def record(name):
		return lambda *args, **kwargs: calls.append((name, *args))

	tray = SimpleNamespace(menu=Menu(), bindings=[])
	tray.Bind = lambda event, handler, item: tray.bindings.append((event, handler, item))

	def unbind(event, source):
		"""Disconnect the handler of source, as wx does; an item without its C++ object has no id."""
		if source.destroyed:
			raise RuntimeError("wrapped C/C++ object of type MenuItem has been deleted")
		kept = [binding for binding in tray.bindings if (binding[0], binding[2]) != (event, source)]
		found = len(kept) < len(tray.bindings)
		tray.bindings[:] = kept
		return found

	tray.Unbind = unbind
	env.gui.mainFrame.sysTrayIcon = tray
	env.tray = tray

	class GlobalPlugin:
		def __init__(self):
			pass

	stubs.module("globalPluginHandler", GlobalPlugin=GlobalPlugin)
	stubs.module("globalVars", appArgs=SimpleNamespace(secure=secure))
	ui = stubs.module("ui", message=record("message"), delayedMessage=record("message"))
	secure_mode = SimpleNamespace(
		blockActionIf=lambda: secure,
		translatedMessage="Action unavailable in secure context",
		callback=None,
	)
	env.gui.blockAction = SimpleNamespace(
		Context=SimpleNamespace(SECURE_MODE=secure_mode),
		# NVDA's own decorator.
		when=load_definitions(
			REF / "nvda/source/gui/blockAction.py",
			["when"],
			{"Context": object, "ui": ui, "wraps": wraps},
		)["when"],
	)
	stubs.module("scriptHandler", script=lambda **kwargs: lambda function: function)
	stubs.module(
		"addonHandler",
		initTranslation=lambda: None,
		getCodeAddon=lambda: SimpleNamespace(manifest={"summary": "WorldVoice"}),
	)
	env.restart = lambda: None
	stubs.module("core", restart=env.restart)
	stubs.module("queueHandler", eventQueue="event queue", queueFunction=record("queue"))
	Action = nvda_extension_points(monkeypatch, stubs).Action
	env.config = stubs.module("config", post_configProfileSwitch=Action(), post_configReset=Action())
	alias_package(monkeypatch, "synthDrivers")
	alias_package(monkeypatch, "synthDrivers.WorldVoice")
	alias_package(monkeypatch, "synthDrivers.WorldVoice.pipeline")
	stubs.module(
		"synthDrivers.WorldVoice.pipeline.scope",
		pipeline_scope=SimpleNamespace(
			attach_global=record("attach"),
			detach_global=record("detach"),
			resync=record("resync"),
		),
	)
	stubs.module("synthDrivers.WorldVoice.pipeline.sayAll", patch=record("patch"), unpatch=record("unpatch"))

	class IndeterminateProgressDialog:
		def __init__(self, parent, title, message):
			calls.append(("progress", title, message))

		def done(self):
			calls.append(("progress done",))
			if env.exiting:
				raise RuntimeError(
					"wrapped C/C++ object of type IndeterminateProgressDialog has been deleted",
				)

	# Set by a test in which NVDA destroys its windows during the import.
	env.exiting = False
	env.gui.IndeterminateProgressDialog = IndeterminateProgressDialog

	class ExecAndPump(threading.Thread):
		"""NVDA's: errors are raised again here. NVDA keeps the function's result in funcRes, which is
		left out, as the plugin does not read it."""

		def __init__(self, func, *args, **kwargs):
			super().__init__()
			self.task, self.error = lambda: func(*args, **kwargs), None
			self.start()
			self.join()
			if self.error:
				raise self.error

		def run(self):
			try:
				self.task()
			except Exception as error:  # noqa: BLE001 - handed to the caller, as NVDA does
				self.error = error

	stubs.module("systemUtils", ExecAndPump=ExecAndPump)
	package = "worldvoice_plugin_test"
	env.pipeline_log = PipelineLog(enabled=log_enabled, calls=calls)
	env.answers_for = {"confirm": env.wx.YES, "export": True, "disable on start": True}

	def answer(name):
		def ask(*args, **kwargs):
			calls.append(("ask", name))
			return env.answers_for[name]

		return ask

	stubs.module(
		package + ".pipelineLog",
		pipelineLogService=env.pipeline_log,
		askDisableOnStart=answer("disable on start"),
		askExport=answer("export"),
		confirmEnable=answer("confirm"),
	)
	env.settings_dialog = type("WorldVoiceSettingsDialog", (), {})
	stubs.module(package + ".dialog", WorldVoiceSettingsDialog=env.settings_dialog)
	# The (label, version) of the engines in the archive that need a newer WorldVoice.
	env.too_new = []
	# Tests replace it to fail, or to look around during the import.
	env.import_archive = lambda path: list(env.too_new)

	def import_archive(path):
		calls.append(("import", path, threading.current_thread() is not threading.main_thread()))
		return env.import_archive(path)

	stubs.module(
		"synthDrivers.WorldVoice.engineRegistry",
		WORLDVOICE_VERSION="7.2",
		import_archive=import_archive,
	)
	load_source(monkeypatch, package + ".utils", PLUGIN_DIR / "utils.py")
	env.module = load_source(monkeypatch, package, PLUGIN_DIR / "__init__.py")
	return env


def pipeline_snapshot(panel):
	"""The pipeline settings a voice settings panel saved to restore on discard, or None."""
	return panel._pipelineSnapshot
