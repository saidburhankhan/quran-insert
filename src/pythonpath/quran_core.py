"""Core logic of the Quran Insert extension: data loading and text insertion.

Kept free of any dialog code so it can be tested against a headless LibreOffice.
"""
import json
import re
import unicodedata

import uno

ARABIC_DIGITS = "٠١٢٣٤٥٦٧٨٩"
END_OF_AYAH = "۝"  # ۝
ORNATE_OPEN, ORNATE_CLOSE = "﴿", "﴾"  # ﴿ ﴾ (open/close in RTL reading order)
# Between an ayah and its number: a thin space for the gap, plus a word joiner
# so the line never breaks before the number. (A no-break space U+00A0 does the
# same, but Writer draws it with gray field shading on screen.)
AYAH_JOIN = " ⁠"

# Ayah number styles: (key, label shown in the dialog)
MARKER_STYLES = (
    ("sign", "۝١  end-of-ayah sign + number"),
    ("digits", "١  number only (KFGQPC draws the circle)"),
    ("ornate", "﴿١﴾  ornate parentheses"),
    ("none", "no ayah numbers"),
)

# com.sun.star.style.ParagraphAdjust values (the properties are typed short)
ADJUST_LEFT, ADJUST_RIGHT, ADJUST_BLOCK, ADJUST_CENTER = 0, 1, 2, 3
WRITING_MODE_RL_TB = 1  # com.sun.star.text.WritingMode2.RL_TB

# Adjustments for the KFGQPC Uthmanic Script HAFS font, whose shaping expects the
# King Fahd Complex encoding rather than Tanzil's. Applied only at insertion time;
# the stored Tanzil text is kept verbatim. Each pair was checked by rendering.
KFGQPC_SUBSTITUTIONS = (
    ("۟", "۠"),        # silent-letter small zero: font only attaches U+06E0
    ("ٍۭ", "ࣲۭ"),  # iqlab under kasratan: font needs open kasratan
    # Three one-off recitation marks the font cannot attach at all (would show ◌):
    ("ۣ", ""),              # small low seen, ٱلْمُصَيْطِرُونَ 52:37
    ("۪", ""),              # imala mark, مَجْرىٰهَا 11:41
    ("۫", ""),              # ishmam mark, تَأْمَنَّا 12:11
)

_data_cache = {}


def is_kfgqpc(font):
    return "kfgqpc" in font.lower()


def adapt_for_font(text, font):
    if is_kfgqpc(font):
        for old, new in KFGQPC_SUBSTITUTIONS:
            text = text.replace(old, new)
    return text


def effective_style(style, font):
    # KFGQPC draws every Arabic-Indic digit inside an ayah circle already, so an
    # extra ۝ would give a double marker.
    return "digits" if style == "sign" and is_kfgqpc(font) else style


def load_data(path):
    """Return the parsed quran.json, cached per path."""
    if path not in _data_cache:
        with open(path, encoding="utf-8") as f:
            _data_cache[path] = json.load(f)
    return _data_cache[path]


def _latin_key(text):
    """Lowercase ASCII letters/digits only: 'Al-Ikhlāṣ' -> 'alikhlas'."""
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(c for c in text if c.isascii() and c.isalnum())
    # Make English transliteration and Uzbek spelling meet (applied to both the
    # query and the names): Al-Kawthar ~ Kavsar, Al-Ikhlas ~ Ixlos, Ash-Shams ~ Şams.
    for old, new in (("kh", "x"), ("sh", "s"), ("th", "s"), ("dh", "z"),
                     ("gh", "g"), ("ch", "c"), ("w", "v")):
        text = text.replace(old, new)
    return text


def _skeleton(key):
    """Consonants only, so vowel spellings don't matter: 'yosin' ~ 'yasin' -> 'ysn'."""
    return "".join(c for c in key if c not in "aeiou")


def _arabic_key(text):
    """Arabic letters without harakat/Quranic marks, alef variants unified."""
    text = "".join(c for c in unicodedata.normalize("NFKD", text)
                   if unicodedata.category(c) != "Mn" and c not in "ـ ")
    for alef in "ٱأإآ":
        text = text.replace(alef, "ا")
    return text


def search_surahs(surahs, query):
    """Return indices (0-based) of surahs matching query, best matches first.

    Matches the number, the English name (accents, hyphens and spaces ignored,
    with or without "al"), the Arabic name (harakat ignored), and as a fallback
    the consonants of the English name, so "yosin" finds Ya-Sin.
    """
    query = query.strip()
    if not query:
        return list(range(len(surahs)))
    if query.isdigit():
        n = int(query)
        return [n - 1] if 1 <= n <= len(surahs) else []

    arabic_q = _arabic_key(query)
    if any("؀" <= c <= "ۿ" for c in arabic_q):
        ranked = []
        for i, s in enumerate(surahs):
            name = _arabic_key(s["name_ar"])
            if name.startswith(arabic_q) or name.startswith("ال" + arabic_q):
                ranked.append((0, i))
            elif arabic_q in name:
                ranked.append((1, i))
        return [i for _, i in sorted(ranked)]

    key = _latin_key(query)
    if not key:
        return []
    skel = _skeleton(key)
    ranked = []
    for i, s in enumerate(surahs):
        name = _latin_key(s["name_en"])
        # Without the article, in any assimilated form: "An-Nisā" -> "nisa".
        bare = _latin_key(re.sub(r"^A(l|n|r|s|sh|t|th|z|d|dh|ḍ|ṣ|ṭ)-", "", s["name_en"]))
        if key in (name, bare):
            ranked.append((0, i))  # exact: "nas" -> An-Nas before An-Nasr
        elif name.startswith(key) or bare.startswith(key):
            ranked.append((1, i))
        elif key in name:
            ranked.append((2, i))
        elif len(skel) >= 2 and skel in _skeleton(name):
            ranked.append((3, i))
    return [i for _, i in sorted(ranked)]


def arabic_number(n):
    return "".join(ARABIC_DIGITS[int(d)] for d in str(n))


def ayah_marker(n, style):
    num = arabic_number(n)
    if style == "sign":
        return END_OF_AYAH + num
    if style == "digits":
        return num
    if style == "ornate":
        return ORNATE_OPEN + num + ORNATE_CLOSE
    return ""


def build_passage(surah, first, last, style):
    """Return the ayahs first..last (1-based, inclusive) joined with their markers."""
    parts = []
    for n in range(first, last + 1):
        text = surah["ayahs"][n - 1]
        marker = ayah_marker(n, style)
        parts.append(text + AYAH_JOIN + marker if marker else text)
    return " ".join(parts)


def clamp_range(surah, first, last):
    count = len(surah["ayahs"])
    first = max(1, min(int(first), count))
    last = max(1, min(int(last), count))
    if first > last:
        first, last = last, first
    return first, last


def _arabic_locale():
    loc = uno.createUnoStruct("com.sun.star.lang.Locale")
    loc.Language, loc.Country = "ar", "SA"
    return loc


def _format_range(rng, font, size, adjust, bold=False):
    """Apply RTL paragraph settings and the Arabic font to a text range."""
    rng.setPropertyValue("WritingMode", WRITING_MODE_RL_TB)
    rng.setPropertyValue("ParaAdjust", adjust)
    rng.setPropertyValue("ParaLastLineAdjust", ADJUST_LEFT)  # "start" = right in RTL
    weight = 150.0 if bold else 100.0  # com.sun.star.awt.FontWeight BOLD / NORMAL
    # Arabic is "complex" (CTL) text, but digits and punctuation may be classed as
    # Western, so set both so every character gets the Quran font.
    for suffix in ("Complex", ""):
        rng.setPropertyValue("CharFontName" + suffix, font)
        rng.setPropertyValue("CharHeight" + suffix, float(size))
        rng.setPropertyValue("CharWeight" + suffix, weight)
    rng.setPropertyValue("CharLocaleComplex", _arabic_locale())


def insert_passage(doc, data, surah_no, first, last, font, size,
                   style="sign", heading=True, bismillah=True):
    """Insert the passage at the document's view cursor as new RTL paragraphs.

    Returns the (first, last) range actually inserted.
    """
    from com.sun.star.text.ControlCharacter import PARAGRAPH_BREAK

    surah = data["surahs"][surah_no - 1]
    first, last = clamp_range(surah, first, last)
    style = effective_style(style, font)

    paragraphs = []  # (text, adjust, size, bold)
    if heading:
        title = "سورة " + surah["name_ar"]
        if (first, last) != (1, len(surah["ayahs"])):
            title += " (" + arabic_number(first) + "–" + arabic_number(last) + ")"
        paragraphs.append((title, ADJUST_CENTER, size * 1.2, True))
    # Al-Fatiha's Bismillah is its first ayah; At-Tawbah has none.
    if bismillah and first == 1 and surah["bismillah"]:
        bism = data["surahs"][0]["ayahs"][0]
        paragraphs.append((bism, ADJUST_CENTER, size, False))
    paragraphs.append((build_passage(surah, first, last, style), ADJUST_BLOCK, size, False))

    view_cursor = doc.getCurrentController().getViewCursor()
    text = view_cursor.getText()
    cursor = text.createTextCursorByRange(view_cursor.getEnd())

    # Start in an empty paragraph so we never reformat the user's existing text.
    if not (cursor.isStartOfParagraph() and cursor.isEndOfParagraph()):
        text.insertControlCharacter(cursor, PARAGRAPH_BREAK, False)

    for i, (para, adjust, para_size, bold) in enumerate(paragraphs):
        if i:
            text.insertControlCharacter(cursor, PARAGRAPH_BREAK, False)
        text.insertString(cursor, adapt_for_font(para, font), False)
        # Each paragraph holds only our text, so select it from the paragraph start.
        cursor.gotoStartOfParagraph(True)
        _format_range(cursor, font, para_size, adjust, bold)
        cursor.collapseToEnd()

    # Leave the cursor in a fresh, normally formatted paragraph after the passage.
    text.insertControlCharacter(cursor, PARAGRAPH_BREAK, False)
    cursor.setPropertiesToDefault((
        "WritingMode", "ParaAdjust", "ParaLastLineAdjust",
        "CharFontName", "CharHeight", "CharWeight",
        "CharFontNameComplex", "CharHeightComplex", "CharWeightComplex",
        "CharLocaleComplex",
    ))
    view_cursor.gotoRange(cursor, False)
    return first, last
