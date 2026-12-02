"""Quran Insert: UNO component that shows the dialog and inserts the chosen ayahs."""
import json
import os
import traceback

import uno
import unohelper
from com.sun.star.awt import XItemListener, XTextListener
from com.sun.star.task import XJobExecutor

import quran_core

EXTENSION_ID = "org.quraninsert.writer"
IMPL_NAME = "org.quraninsert.writer.Insert"

DEFAULT_SETTINGS = {
    "surah": 1, "first": 1, "last": 7,
    "font": "", "size": 20, "style": "sign",
    "heading": True, "bismillah": True,
}
# Fonts to pre-select when the saved/default font is not set, best first.
PREFERRED_FONTS = ("KFGQPC", "Uthman", "Amiri Quran", "Scheherazade", "Noto Naskh Arabic")


class QuranInsert(unohelper.Base, XJobExecutor):
    def __init__(self, ctx):
        self.ctx = ctx
        self.smgr = ctx.ServiceManager

    # ---- entry point (Addons.xcu: service:org.quraninsert.writer.Insert?insert)
    def trigger(self, arg):
        try:
            desktop = self.smgr.createInstanceWithContext("com.sun.star.frame.Desktop", self.ctx)
            doc = desktop.getCurrentComponent()
            if doc is None or not doc.supportsService("com.sun.star.text.TextDocument"):
                self._message("Quran Insert", "Open a Writer document first.")
                return
            self._run(doc)
        except Exception:
            self._message("Quran Insert – error", traceback.format_exc(), error=True)

    # ---- paths and settings
    def _extension_dir(self):
        pip = self.ctx.getValueByName(
            "/singletons/com.sun.star.deployment.PackageInformationProvider")
        return uno.fileUrlToSystemPath(pip.getPackageLocation(EXTENSION_ID))

    def _settings_path(self):
        ps = self.smgr.createInstanceWithContext("com.sun.star.util.PathSettings", self.ctx)
        return os.path.join(uno.fileUrlToSystemPath(ps.UserConfig), "quran-insert.json")

    def _load_settings(self):
        settings = dict(DEFAULT_SETTINGS)
        try:
            with open(self._settings_path(), encoding="utf-8") as f:
                settings.update(json.load(f))
        except (OSError, ValueError):
            pass
        return settings

    def _save_settings(self, settings):
        try:
            with open(self._settings_path(), "w", encoding="utf-8") as f:
                json.dump(settings, f)
        except OSError:
            pass  # remembering settings is a convenience, never fatal

    def _font_names(self):
        toolkit = self.smgr.createInstanceWithContext("com.sun.star.awt.Toolkit", self.ctx)
        device = toolkit.createScreenCompatibleDevice(1, 1)
        return sorted({fd.Name for fd in device.getFontDescriptors() if fd.Name},
                      key=str.lower)

    # ---- dialog
    def _run(self, doc):
        data = quran_core.load_data(os.path.join(self._extension_dir(), "data", "quran.json"))
        surahs = data["surahs"]
        s = self._load_settings()
        fonts = self._font_names()
        font = s["font"] if s["font"] in fonts else next(
            (f for p in PREFERRED_FONTS for f in fonts if p.lower() in f.lower()), "")

        dm = self.smgr.createInstanceWithContext("com.sun.star.awt.UnoControlDialogModel", self.ctx)
        dy = 18  # everything below the search box moves down by one row
        dm.Title, dm.Width, dm.Height = "Insert Quran Ayahs", 250, 172 + dy

        def add(kind, name, x, y, w, h, **props):
            m = dm.createInstance("com.sun.star.awt.UnoControl%sModel" % kind)
            m.PositionX, m.PositionY, m.Width, m.Height = x, y, w, h
            for k, v in props.items():
                setattr(m, k, v)
            dm.insertByName(name, m)
            return m

        lx, cx, cw = 8, 70, 172
        labels = ["%d. %s  —  %s" % (x["no"], x["name_en"], x["name_ar"]) for x in surahs]
        # Inserted first so it has the keyboard focus when the dialog opens.
        add("FixedText", "lSearch", lx, 10, 60, 10, Label="Find surah:")
        add("Edit", "search", cx, 8, cw, 13,
            HelpText="Type a name (Baqara, Yosin, الكهف) or a number; Enter inserts")
        add("FixedText", "lSurah", lx, 10 + dy, 60, 10, Label="Surah:")
        add("ListBox", "surah", cx, 8 + dy, cw, 13, Dropdown=True, LineCount=20,
            StringItemList=tuple(labels))
        # Shift the remaining controls (added below with their old positions) down.
        _add = add

        def add(kind, name, x, y, w, h, **props):  # noqa: F811
            return _add(kind, name, x, y + dy, w, h, **props)
        add("FixedText", "lFrom", lx, 28, 60, 10, Label="From ayah:")
        add("NumericField", "first", cx, 26, 40, 13, DecimalAccuracy=0, Spin=True,
            StrictFormat=True, ValueMin=1)
        add("FixedText", "lTo", cx + 48, 28, 20, 10, Label="to:")
        add("NumericField", "last", cx + 66, 26, 40, 13, DecimalAccuracy=0, Spin=True,
            StrictFormat=True, ValueMin=1)
        add("FixedText", "count", cx + 112, 28, 60, 10, Label="")
        add("FixedText", "lFont", lx, 48, 60, 10, Label="Arabic font:")
        add("ComboBox", "font", cx, 46, cw, 13, Dropdown=True, Autocomplete=True,
            LineCount=20, StringItemList=tuple(fonts), Text=font)
        add("FixedText", "lSize", lx, 66, 60, 10, Label="Font size:")
        add("NumericField", "size", cx, 64, 40, 13, DecimalAccuracy=0, Spin=True,
            StrictFormat=True, ValueMin=6, ValueMax=96, Value=s["size"])
        add("FixedText", "lStyle", lx, 84, 60, 10, Label="Ayah numbers:")
        add("ListBox", "style", cx, 82, cw, 13, Dropdown=True,
            StringItemList=tuple(label for _, label in quran_core.MARKER_STYLES))
        add("CheckBox", "heading", cx, 102, cw, 10, Label="Insert surah name as a heading",
            State=int(bool(s["heading"])))
        add("CheckBox", "bismillah", cx, 116, cw, 10,
            Label="Insert Bismillah (when starting at ayah 1)",
            State=int(bool(s["bismillah"])))
        add("FixedText", "credit", lx, 134, 234, 10,
            Label="Text: Tanzil.net Uthmani 1.0.2 (CC BY 3.0)", TextColor=0x808080)
        add("Button", "ok", 136, 150, 50, 14, Label="Insert", PushButtonType=1, DefaultButton=True)
        add("Button", "cancel", 192, 150, 50, 14, Label="Cancel", PushButtonType=2)

        dlg = self.smgr.createInstanceWithContext("com.sun.star.awt.UnoControlDialog", self.ctx)
        dlg.setModel(dm)
        toolkit = self.smgr.createInstanceWithContext("com.sun.star.awt.Toolkit", self.ctx)
        dlg.createPeer(toolkit, None)

        surah_ctl = dlg.getControl("surah")
        surah_idx = min(max(int(s["surah"]), 1), 114) - 1
        surah_ctl.selectItemPos(surah_idx, True)
        styles = [k for k, _ in quran_core.MARKER_STYLES]
        dlg.getControl("style").selectItemPos(
            styles.index(s["style"]) if s["style"] in styles else 0, True)

        def set_surah(idx, first, last):
            n = len(surahs[idx]["ayahs"])
            for name, value in (("first", first), ("last", last)):
                m = dm.getByName(name)
                m.ValueMax = n
                m.Value = max(1, min(value, n))
            dm.getByName("count").Label = "(%d ayahs)" % n

        set_surah(surah_idx, int(s["first"]), int(s["last"]))
        # shown: surah indices currently listed; current: the selected surah (or None).
        state = {"shown": list(range(len(surahs))), "current": surah_idx}

        def choose(idx):
            # Changing surah selects the whole surah by default.
            state["current"] = idx
            set_surah(idx, 1, len(surahs[idx]["ayahs"]))

        def on_pick(pos):
            if 0 <= pos < len(state["shown"]):
                choose(state["shown"][pos])

        def on_search(text):
            shown = quran_core.search_surahs(surahs, text)
            state["shown"] = shown
            dm.getByName("surah").StringItemList = tuple(labels[i] for i in shown)
            if not shown:
                state["current"] = None
                dm.getByName("count").Label = "(no match)"
                return
            # Keep the current surah while it is still listed and the box is empty;
            # otherwise jump to the best match.
            keep = not text.strip() and state["current"] in shown
            pick = state["current"] if keep else shown[0]
            surah_ctl.selectItemPos(shown.index(pick), True)
            if pick != state["current"]:
                choose(pick)
            else:
                set_surah(pick, int(dm.getByName("first").Value),
                          int(dm.getByName("last").Value))

        surah_ctl.addItemListener(_SurahListener(on_pick))
        dlg.getControl("search").addTextListener(_TextListener(on_search))

        while True:
            if dlg.execute() != 1:
                dlg.dispose()
                return
            if state["current"] is not None:
                break
            self._message("Quran Insert", "No surah matches the search. "
                          "Change the search text or pick a surah from the list.")

        s = {
            "surah": state["current"] + 1,
            "first": int(dm.getByName("first").Value),
            "last": int(dm.getByName("last").Value),
            "font": dm.getByName("font").Text.strip(),
            "size": int(dm.getByName("size").Value),
            "style": styles[max(dlg.getControl("style").getSelectedItemPos(), 0)],
            "heading": dm.getByName("heading").State == 1,
            "bismillah": dm.getByName("bismillah").State == 1,
        }
        dlg.dispose()
        if not s["font"]:
            self._message("Quran Insert", "Choose an Arabic font.")
            return
        if s["font"] not in fonts:
            # Accept a partial name ("KFGQPC") when it matches one installed font.
            matches = [f for f in fonts if s["font"].lower() in f.lower()]
            if len(matches) != 1:
                self._message("Quran Insert", (
                    "The font \"%s\" is not installed or not known to this LibreOffice "
                    "session.\n\nIf you just installed it, quit LibreOffice completely "
                    "and start it again." % s["font"]) if not matches else (
                    "\"%s\" matches several fonts:\n%s\n\nPick one from the list."
                    % (s["font"], "\n".join(matches))))
                return
            s["font"] = matches[0]
        self._save_settings(s)
        quran_core.insert_passage(doc, data, s["surah"], s["first"], s["last"], s["font"],
                                  s["size"], s["style"], s["heading"], s["bismillah"])

    def _message(self, title, text, error=False):
        toolkit = self.smgr.createInstanceWithContext("com.sun.star.awt.Toolkit", self.ctx)
        desktop = self.smgr.createInstanceWithContext("com.sun.star.frame.Desktop", self.ctx)
        frame = desktop.getCurrentFrame()
        parent = frame.getContainerWindow() if frame else None
        kind = uno.Enum("com.sun.star.awt.MessageBoxType", "ERRORBOX" if error else "INFOBOX")
        box = toolkit.createMessageBox(parent, kind, 1, title, text)  # 1 = BUTTONS_OK
        box.execute()


class _SurahListener(unohelper.Base, XItemListener):
    def __init__(self, on_change):
        self.on_change = on_change

    def itemStateChanged(self, event):
        self.on_change(event.Selected)

    def disposing(self, event):
        pass


class _TextListener(unohelper.Base, XTextListener):
    def __init__(self, on_change):
        self.on_change = on_change

    def textChanged(self, event):
        self.on_change(event.Source.getText())

    def disposing(self, event):
        pass


g_ImplementationHelper = unohelper.ImplementationHelper()
g_ImplementationHelper.addImplementation(QuranInsert, IMPL_NAME, (IMPL_NAME,))
