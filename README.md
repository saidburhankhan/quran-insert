# Quran Insert

**Install:** download `QuranInsert.oxt` from [Releases](https://github.com/saidburhankhan/quran-insert/releases), then in LibreOffice choose **Tools → Extension Manager → Add**. Restart LibreOffice fully with **File → Exit**, not just by closing the window.

A LibreOffice Writer extension, written in pure Python (no Java needed), that inserts a surah or a range of ayahs in Uthmani script as right-to-left paragraphs in an Arabic font of your choice, such as KFGQPC Uthmanic Script HAFS.

## Use

Writer menu **Quran → Insert Surah / Ayahs...** lets you set:

- **Find surah:** type a name or a number to filter the list. Accents, hyphens and
  the article are ignored, Uzbek-style spellings work (`baqara`, `yosin`, `fotiha`,
  `ixlos`, `kavsar`), and so do Arabic names with or without harakat (`الكهف`).
  The best match is selected, and Enter inserts it.
- surah, plus the ayah range (choosing a surah selects all of it)
- Arabic font and size (your last choices are saved in the LibreOffice profile as `quran-insert.json`)
- ayah number style: `۝١`, `١` (number only), `﴿١﴾` or none
- whether to add the surah name as a heading and a Bismillah (added only when starting at ayah 1; At-Tawbah never gets one, and in Al-Fatiha the Bismillah is ayah 1)

The text goes in at the cursor as new paragraphs. Existing text is left alone.

## KFGQPC Uthmanic Script HAFS

This font expects the King Fahd Complex text encoding, while the bundled text uses Tanzil's encoding. When the chosen font name contains "KFGQPC", the text is adjusted as it is inserted (see `KFGQPC_SUBSTITUTIONS` in `quran_core.py`). The stored data is not changed. Each adjustment was checked by rendering:

- U+06DF (silent-letter zero) becomes U+06E0. This is the only form the font attaches.
- Kasratan + U+06ED (iqlab) becomes open kasratan U+08F2 + U+06ED.
- Three marks that occur once each and that the font cannot attach are left out: U+06E3 (52:37), U+06EA (11:41), U+06EB (12:11).
- The `۝١` number style becomes `١`, because the font already draws a circle around each Arabic-Indic digit.

## Develop

```
make build       # -> dist/QuranInsert.oxt
make install     # close LibreOffice first
make uninstall
make test        # search unit test + headless test (throwaway profile); writes dist/test-output.pdf
python3 tests/test_headless.py "KFGQPC Uthmanic Script HAFS"   # test with another font
```

Layout: `src/quran_insert.py` (UNO component, dialog) and `src/pythonpath/quran_core.py` (data and insertion logic). `src/data/quran.json` was generated from Tanzil XML by `tools/convert_tanzil.py`.

## License

Code: MIT (see `LICENSE`).

### Qur'an text

Tanzil Quran Text (Uthmani, version 1.0.2), Copyright (C) 2008-2010 Tanzil.net, CC BY 3.0, https://tanzil.net. The text is included verbatim, without changes.
