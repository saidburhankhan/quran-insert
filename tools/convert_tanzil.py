"""Convert Tanzil XML files (Arabic Uthmani + English names) into src/data/quran.json.

Usage: python3 -I tools/convert_tanzil.py ARABIC_XML NAMES_XML OUT_JSON
"""
import json
import sys
import xml.etree.ElementTree as ET


def main(arabic_xml, names_xml, out_json):
    names = {s.get("no"): s.get("name") for s in ET.parse(names_xml).getroot().iter("surah")}
    surahs = []
    for s in ET.parse(arabic_xml).getroot().iter("surah"):
        no = s.get("no")
        surahs.append({
            "no": int(no),
            "name_ar": s.get("name"),
            "name_en": names[no],
            "bismillah": s.get("bismillah") == "true",
            "ayahs": [a.get("text") for a in s.iter("ayah")],
        })
    assert len(surahs) == 114, len(surahs)
    assert sum(len(s["ayahs"]) for s in surahs) == 6236
    data = {
        "source": "Tanzil Quran Text (Uthmani, version 1.0.2), Copyright (C) 2008-2010 Tanzil.net, "
                  "CC BY 3.0, https://tanzil.net",
        "surahs": surahs,
    }
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))


if __name__ == "__main__":
    main(*sys.argv[1:4])
