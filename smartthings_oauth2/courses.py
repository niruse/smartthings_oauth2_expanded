"""Program (course) names for the Samsung washer and dryer, keyed by the machine's own course table.

SmartThings reports the program only as a code (``Table_00_Course_D0``) and the same code means
different things on different boards, so a name is only valid together with its table. Sources:
wilbiev/smartthingswasher (Table_00 washer, Table_03 dryer) and AdyRock/com.smartthings, checked
against each program's allowed temperature / spin / dry options on this house's machines, and the
dryer's "19 = Delicates" against the SmartThings app (2026-10-21).

The select entities use the lower-case code as the option and HA translates it per user language
(translations/<lang>.json, built from this table by tools/build_translations.py).
"""
from __future__ import annotations

# code -> (English, Hebrew, Russian)
WASHER_TABLE_00 = {
    "d0": ("Cotton", "כותנה", "Хлопок"),
    "d1": ("eCotton", "כותנה חסכונית", "Эко хлопок"),
    "d2": ("Synthetics", "סינתטי", "Синтетика"),
    "d3": ("Delicates", "עדין", "Деликатная"),
    "d4": ("Rinse + Spin", "שטיפה + סחיטה", "Полоскание + отжим"),
    "d5": ("Eco Drum Clean", "ניקוי תוף", "Очистка барабана"),
    "d6": ("Bedding", "מצעים", "Постельное бельё"),
    "d7": ("Outdoor", "בגדי חוץ", "Верхняя одежда"),
    "d8": ("Wool", "צמר", "Шерсть"),
    "d9": ("Dark Garment", "בגדים כהים", "Тёмные вещи"),
    "da": ("Super Eco Wash", "סופר חסכוני", "Супер эко"),
    "db": ("Super Speed", "סופר מהיר", "Супер быстрая"),
    "dc": ("15' Quick Wash", "כביסה מהירה 15'", "Быстрая 15'"),
    "ba": ("Drain / Spin", "ריקון / סחיטה", "Слив / отжим"),
}

DRYER_TABLE_03 = {
    "16": ("Cotton", "כותנה", "Хлопок"),
    "18": ("Synthetics", "סינתטי", "Синтетика"),
    "19": ("Delicates", "עדין", "Деликатная"),
    "1a": ("Wool", "צמר", "Шерсть"),
    "1b": ("Bedding", "מצעים", "Постельное бельё"),
    "1c": ("Shirts", "חולצות", "Рубашки"),
    "1d": ("Towels", "מגבות", "Полотенца"),
    "1e": ("Outdoor", "בגדי חוץ", "Верхняя одежда"),
    "1f": ("Mixed Load", "מעורב", "Смешанная"),
    "20": ("Iron Dry", "לגיהוץ", "Под утюг"),
    "23": ("Quick Dry 35'", "ייבוש מהיר 35'", "Быстрая 35'"),
    "24": ("Cool Air", "אוויר קר", "Холодный воздух"),
    "25": ("Warm Air", "אוויר חם", "Тёплый воздух"),
    "27": ("Time Dry", "ייבוש לפי זמן", "Сушка по времени"),
}

TABLES = {("washer", "table_00"): WASHER_TABLE_00, ("dryer", "table_03"): DRYER_TABLE_03}

# Cool Select+ (FlexZone) drawer: SmartThings value -> option key.
COOLSELECT = {
    "CV_TTYPE_FREEZER": "freezer",
    "CV_TTYPE_SOFT_FREEZER": "soft_freezer",
    "CV_TTYPE_CHILL": "chill",
    "CV_TTYPE_COOL": "cool",
}
COOLSELECT_NAMES = {
    "freezer": ("Freezer", "מקפיא", "Морозилка"),
    "soft_freezer": ("Soft freeze", "הקפאה רכה", "Мягкая заморозка"),
    "chill": ("Chill", "צינון", "Охлаждение"),
    "cool": ("Cool", "קירור", "Холод"),
}


def course_name(kind: str, table: str, code: str, lang: int = 0) -> str | None:
    row = TABLES.get((kind, table.lower()), {}).get(code.lower())
    return row[lang] if row else None
