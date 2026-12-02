"""Unit test for surah search (no LibreOffice needed): python3 tests/test_search.py"""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src" / "pythonpath"))
import quran_core  # noqa: E402

SURAHS = quran_core.load_data(str(ROOT / "src" / "data" / "quran.json"))["surahs"]

# query -> surah number expected as the FIRST result
FIRST = {
    # English / transliteration, with or without article, accents ignored
    "baqara": 2, "Al-Baqarah": 2, "al baqarah": 2, "fatiha": 1, "Fātiḥah": 1,
    "nisa": 4, "an-nisa": 4, "yusuf": 12, "kahf": 18, "maryam": 19,
    "yasin": 36, "ya-sin": 36, "rahman": 55, "mulk": 67, "ikhlas": 112, "nas": 114,
    "shams": 91, "ash-shams": 91, "kawthar": 108,
    # Uzbek-style spellings (different vowels, x for kh)
    "yosin": 36, "fotiha": 1, "ixlos": 112, "niso": 4, "kavsar": 108,
    # Arabic, with or without harakat / article
    "يوسف": 12, "يُوسُف": 12, "البقرة": 2, "بقرة": 2, "الكهف": 18, "الإخلاص": 112,
    # Number
    "36": 36, "114": 114,
}
NONE = ["0", "115", "zzzz", "!!"]


def main():
    failures = []
    for query, want in FIRST.items():
        got = quran_core.search_surahs(SURAHS, query)
        if not got or got[0] + 1 != want:
            failures.append("%r: want %d first, got %s" % (query, want, [i + 1 for i in got[:5]]))
    for query in NONE:
        got = quran_core.search_surahs(SURAHS, query)
        if got:
            failures.append("%r: want no match, got %s" % (query, [i + 1 for i in got[:5]]))
    assert quran_core.search_surahs(SURAHS, "") == list(range(114))
    assert quran_core.search_surahs(SURAHS, "  ") == list(range(114))
    if failures:
        raise SystemExit("FAIL\n" + "\n".join(failures))
    print("OK %d search queries" % (len(FIRST) + len(NONE) + 2))


if __name__ == "__main__":
    main()
