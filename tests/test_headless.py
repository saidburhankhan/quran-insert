"""Headless integration test: install the .oxt into a throwaway profile, check the
component registers, insert passages into a new document and export it to PDF.

Usage: python3 tests/test_headless.py [FONT]     (output: dist/test-output.pdf)
"""
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time

import uno
from com.sun.star.beans import PropertyValue

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src" / "pythonpath"))
import quran_core  # noqa: E402

FONT = sys.argv[1] if len(sys.argv) > 1 else "Noto Naskh Arabic"


def prop(name, value):
    p = PropertyValue()
    p.Name, p.Value = name, value
    return p


def main():
    profile = tempfile.mkdtemp(prefix="quran-insert-test-")
    env_arg = "-env:UserInstallation=" + pathlib.Path(profile).as_uri()
    pipe = "quraninserttest%d" % os.getpid()
    subprocess.run(["unopkg", "add", env_arg, str(ROOT / "dist" / "QuranInsert.oxt")],
                   check=True, input=b"yes\n")
    office = subprocess.Popen(["soffice", env_arg, "--headless", "--invisible", "--norestore",
                               "--accept=pipe,name=%s;urp;" % pipe])
    try:
        local = uno.getComponentContext()
        resolver = local.ServiceManager.createInstanceWithContext(
            "com.sun.star.bridge.UnoUrlResolver", local)
        for _ in range(60):
            try:
                ctx = resolver.resolve(
                    "uno:pipe,name=%s;urp;StarOffice.ComponentContext" % pipe)
                break
            except Exception:
                time.sleep(0.5)
        else:
            raise SystemExit("could not connect to soffice")
        smgr = ctx.ServiceManager

        comp = smgr.createInstanceWithContext("org.quraninsert.writer.Insert", ctx)
        assert comp is not None, "Python component did not register"
        pip = ctx.getValueByName("/singletons/com.sun.star.deployment.PackageInformationProvider")
        ext_dir = uno.fileUrlToSystemPath(pip.getPackageLocation("org.quraninsert.writer"))
        assert os.path.isfile(os.path.join(ext_dir, "data", "quran.json")), ext_dir
        print("OK component registered, extension at", ext_dir)

        data = quran_core.load_data(str(ROOT / "src" / "data" / "quran.json"))
        desktop = smgr.createInstanceWithContext("com.sun.star.frame.Desktop", ctx)
        doc = desktop.loadComponentFromURL("private:factory/swriter", "_blank", 0,
                                           (prop("Hidden", True),))
        doc.getText().setString("Existing paragraph before.")
        doc.getCurrentController().getViewCursor().gotoEnd(False)

        assert quran_core.insert_passage(doc, data, 1, 1, 7, FONT, 20, "sign") == (1, 7)
        assert quran_core.insert_passage(doc, data, 2, 1, 5, FONT, 20, "digits") == (1, 5)
        assert quran_core.insert_passage(doc, data, 9, 1, 2, FONT, 20, "ornate") == (1, 2)
        assert quran_core.insert_passage(doc, data, 114, 9, 3, FONT, 20, "sign") == (3, 6)

        def mark(n):  # "sign" style, as rendered for FONT
            return quran_core.ayah_marker(n, quran_core.effective_style("sign", FONT))

        paras = [p.getString() for p in iter_paragraphs(doc)]
        if quran_core.is_kfgqpc(FONT):
            assert not any(c in "".join(paras) for c in "\u06df\u06e3\u06ea\u06eb\u06dd")
        sizes = [p.getPropertyValue("CharHeightComplex") for p in iter_paragraphs(doc)]
        weights = [p.getPropertyValue("CharWeightComplex") for p in iter_paragraphs(doc)]
        fonts = [p.getPropertyValue("CharFontNameComplex") for p in iter_paragraphs(doc)]
        # Headings 24pt bold, Bismillah and ayahs 20pt normal, all in FONT.
        for i in range(1, 10):
            heading = i in (1, 3, 6, 8)
            assert sizes[i] == (24.0 if heading else 20.0), (i, sizes[i])
            assert weights[i] == (150.0 if heading else 100.0), (i, weights[i])
            assert fonts[i] == FONT, (i, fonts[i])
        assert fonts[0] != FONT and fonts[-1] != FONT, "surrounding text must not change"
        assert paras[0] == "Existing paragraph before.", paras[0]
        assert paras[1] == "سورة الْفَاتِحَة", paras[1]
        # Al-Fatiha: Bismillah is ayah 1, so no separate Bismillah line.
        assert paras[2].startswith(data["surahs"][0]["ayahs"][0]) and paras[2].endswith(mark(7))
        assert paras[4] == quran_core.adapt_for_font(data["surahs"][0]["ayahs"][0], FONT), "Al-Baqarah should get Bismillah"
        assert "سورة التَّوْبَة" in paras[6] and "۝" not in paras[7] and paras[7].endswith("﴾")
        assert paras[8] == "سورة النَّاس (٣–٦)" and paras[9].endswith(mark(6))
        assert paras[-1] == "", "cursor should end in an empty paragraph"
        body = "".join(paras)
        assert "\u00a0" not in body, "no-break spaces show as gray blocks in Writer"
        assert body.count("\u2009\u2060") == 7 + 5 + 2 + 4, "each numbered ayah joined"
        print("OK %d paragraphs inserted as expected" % len(paras))

        test_dialog(ctx, desktop, data)

        out = ROOT / "dist" / "test-output.pdf"
        doc.storeToURL(out.as_uri(), (prop("FilterName", "writer_pdf_Export"),))
        doc.close(True)
        print("OK exported", out)
    finally:
        try:
            desktop.terminate()
        except Exception:
            pass
        office.wait(timeout=30)
        shutil.rmtree(profile, ignore_errors=True)


class _Proxy:
    """Forward everything to a UNO object, except what the subclass overrides."""
    def __init__(self, real):
        self._real = real

    def __getattr__(self, name):
        return getattr(self._real, name)


def test_dialog(ctx, desktop, data):
    """Drive the real dialog code: type searches, pick, press Insert."""
    sys.path.insert(0, str(ROOT / "src"))
    import quran_insert

    log = []

    class Dialog(_Proxy):
        def execute(self):
            search, surah = self._real.getControl("search"), self._real.getControl("surah")
            model = self._real.getModel()

            def listed():
                return list(model.getByName("surah").StringItemList)

            # Typing fires the text listener exactly as a keystroke would.
            for text, first_item, count in (("yosin", "36. Yā-Sīn", "(83 ayahs)"),
                                            ("الكهف", "18. Al-Kahf", "(110 ayahs)"),
                                            ("zzzz", None, "(no match)"),
                                            ("", "1. Al-Fātihah", None),
                                            ("nas", "114. An-Nās", "(6 ayahs)")):
                search.setText(text)
                items = listed()
                if first_item is None:
                    assert items == [], (text, items)
                else:
                    assert items and items[0].startswith(first_item), (text, items[:3])
                    assert surah.getSelectedItemPos() == 0 or text == "", text
                if count:
                    assert model.getByName("count").Label == count, (text, model.getByName("count").Label)
                log.append((text, len(items)))
            assert log[3][1] == 114, "empty search shows all surahs"
            # "nas" lists An-Nas then An-Nasr ...; pick the second row (An-Nasr, 3 ayahs).
            assert listed()[1].startswith("110. An-Naṣr"), listed()[:3]
            surah.selectItemPos(1, True)
            # Programmatic selection does not fire item listeners; a click does.
            ev = uno.createUnoStruct("com.sun.star.awt.ItemEvent")
            ev.Selected = 1
            for l in [x for x in _ITEM_LISTENERS]:
                l.itemStateChanged(ev)
            model.getByName("first").Value, model.getByName("last").Value = 1, 2
            return 1  # Insert

    class Smgr(_Proxy):
        def createInstanceWithContext(self, name, c):
            obj = self._real.createInstanceWithContext(name, ctx)
            return Dialog(obj) if name == "com.sun.star.awt.UnoControlDialog" else obj

    class Ctx(_Proxy):
        ServiceManager = None

    _ITEM_LISTENERS = []
    orig = quran_insert._SurahListener.__init__

    def track(self, on_change):
        orig(self, on_change)
        _ITEM_LISTENERS.append(self)
    quran_insert._SurahListener.__init__ = track

    fake_ctx = Ctx(ctx)
    fake_ctx.ServiceManager = Smgr(ctx.ServiceManager)
    doc = desktop.loadComponentFromURL("private:factory/swriter", "_blank", 0,
                                       (prop("Hidden", True),))
    comp = quran_insert.QuranInsert(fake_ctx)
    comp._font_names = lambda: [FONT]  # screen font list is empty when headless
    comp._run(doc)
    paras = [p.getString() for p in iter_paragraphs(doc)]
    want = quran_core.adapt_for_font(data["surahs"][109]["ayahs"][0], FONT)
    assert any(p.startswith(want) for p in paras), paras
    assert any("النَّصْر" in p for p in paras), "heading for An-Nasr"
    doc.close(True)
    print("OK dialog search: %s, picked An-Nasr 1-2 and inserted" % log)


def iter_paragraphs(doc):
    enum = doc.getText().createEnumeration()
    while enum.hasMoreElements():
        yield enum.nextElement()


if __name__ == "__main__":
    main()
