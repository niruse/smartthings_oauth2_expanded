"""Write smartthings_oauth2/translations/{en,he,ru}.json from courses.py."""
import importlib.util
import json
from pathlib import Path

PKG = Path(__file__).resolve().parent.parent / "smartthings_oauth2"
spec = importlib.util.spec_from_file_location("courses", PKG / "courses.py")
courses = importlib.util.module_from_spec(spec)
spec.loader.exec_module(courses)

DRY_LEVEL = {"none": ("None", "ללא", "Нет"), "1": ("Damp", "לח", "Влажная"),
             "2": ("Normal", "רגיל", "Обычная"), "3": ("Very dry", "יבש מאוד", "Очень сухая")}

OPTIONS = {  # Configure: the exclude list
    "title": ("Devices to leave out", "מכשירים להחרגה", "Исключённые устройства"),
    "description": (
        "Devices picked here, and any device whose name has one of the words, get no entities from this "
        "integration and no new-device alert. An offline device stays as it is.",
        "מכשירים שנבחרו כאן, וכל מכשיר ששמו מכיל אחת המילים, לא יקבלו ישויות מהאינטגרציה הזו ולא התראת "
        "מכשיר חדש. מכשיר במצב לא מקוון נשאר כמו שהוא.",
        "Выбранные здесь устройства и любое устройство, в имени которого есть одно из слов, не получают "
        "сущностей этой интеграции и уведомления о новом устройстве. Устройство не в сети остаётся как есть."),
    "exclude_devices": ("Devices (name · MAC)", "מכשירים (שם · MAC)", "Устройства (имя · MAC)"),
    "exclude_names": ("Leave out names with these words (comma-separated)",
                      "החרג שמות שמכילים את המילים (מופרדות בפסיק)",
                      "Исключить имена с этими словами (через запятую)"),
}

for i, lang in enumerate(("en", "he", "ru")):
    def states(table):
        return {k: v[i] for k, v in table.items()}
    data = {"options": {"step": {"init": {
        "title": OPTIONS["title"][i],
        "description": OPTIONS["description"][i],
        "data": {"exclude_devices": OPTIONS["exclude_devices"][i], "exclude_names": OPTIONS["exclude_names"][i]},
    }}}, "entity": {"select": {
        "washer_program": {"state": states(courses.WASHER_TABLE_00)},
        "dryer_program": {"state": states(courses.DRYER_TABLE_03)},
        "dry_level": {"state": states(DRY_LEVEL)},
        "coolselect": {"state": states(courses.COOLSELECT_NAMES)},
    }}}
    (PKG / "translations" / f"{lang}.json").write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(lang, "ok")
