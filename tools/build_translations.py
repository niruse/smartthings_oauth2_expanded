"""Write custom_components/smartthings_oauth2/translations/{en,he,ru}.json from courses.py."""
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
    "detailed_logs": ("Detailed logs (memory only, last 300 lines: see Download diagnostics)",
                      "לוגים מפורטים (בזיכרון בלבד, 300 השורות האחרונות: ראו הורדת אבחון)",
                      "Подробные логи (только в памяти, последние 300 строк: см. «Скачать диагностику»)"),
    "event_stream": ("Live updates (needs a paid SmartThings API plan)",
                     "עדכון חי (דורש מנוי API בתשלום של SmartThings)",
                     "Живые обновления (нужен платный тариф SmartThings API)"),
    "event_stream_desc": (
        "Off: the status is read every minute (fridge, machines in a cycle) to 5 minutes. On: SmartThings pushes every change, as with Home Assistant's own integration. It only works with a SmartThings plan that includes SSE and a login made with the sse scope; otherwise it is refused and the usual reading carries on.",
        "כבוי: המצב נקרא כל דקה (מקרר, מכונות בזמן תוכנית) עד 5 דקות. דלוק: SmartThings שולח כל שינוי מיד, כמו באינטגרציה הרשמית. עובד רק עם מנוי SmartThings שכולל SSE והתחברות עם ההרשאה sse; אחרת הבקשה נדחית והקריאה הרגילה ממשיכה.",
        "Выкл.: состояние читается раз в минуту (холодильник, машины в цикле) до 5 минут. Вкл.: SmartThings сразу присылает каждое изменение, как в официальной интеграции. Работает только с тарифом SmartThings, включающим SSE, и входом с правом sse; иначе запрос отклоняется, обычное чтение продолжается."),
    "detailed_logs_desc": (
        "The integration's log never goes to disk, so it cannot fill it. Warnings and errors still appear in Home Assistant's log.",
        "הלוג של האינטגרציה לא נכתב לדיסק, אז הוא לא יכול למלא אותו. אזהרות ושגיאות עדיין מופיעות בלוג של Home Assistant.",
        "Лог интеграции не пишется на диск и не может его заполнить. Предупреждения и ошибки по-прежнему видны в логе Home Assistant."),
}

SETUP = {  # the setup flow (config_flow.py)
    "user_title": ("Connect SmartThings", "חיבור SmartThings", "Подключение SmartThings"),
    "user_desc": ("How should this integration reach SmartThings?",
                  "איך האינטגרציה תתחבר ל-SmartThings?",
                  "Как этой интеграции подключаться к SmartThings?"),
    "official": ("Use Home Assistant's SmartThings integration (nothing to enter)",
                 "שימוש באינטגרציית SmartThings של Home Assistant (בלי להזין כלום)",
                 "Использовать интеграцию SmartThings в Home Assistant (ничего вводить не нужно)"),
    "pat": ("Automatic login with a Personal Access Token",
            "התחברות אוטומטית עם Personal Access Token",
            "Автоматический вход с Personal Access Token"),
    "manual": ("Manual: client ID, client secret and refresh token",
               "ידני: client ID, client secret ו-refresh token",
               "Вручную: client ID, client secret и refresh token"),
    "pat_title": ("Automatic login", "התחברות אוטומטית", "Автоматический вход"),
    "pat_desc": (
        "1. Open the [SmartThings tokens page]({token_url}), sign in and generate a token. Tick all the "
        "**Devices**, **Locations** and **Apps** scopes.\n2. Paste it here. It is used once, to create "
        "your own SmartThings OAuth app, and is not stored.\n3. Then sign in to SmartThings and allow "
        "access. The rest is automatic.\n\nThe SmartThings API needs an active [API plan]({plans_url}).",
        "1. פתחו את [דף הטוקנים של SmartThings]({token_url}), התחברו וצרו טוקן. סמנו את כל ההרשאות של "
        "**Devices**, **Locations** ו-**Apps**.\n2. הדביקו אותו כאן. הוא משמש פעם אחת ליצירת אפליקציית "
        "OAuth משלכם ב-SmartThings, ולא נשמר.\n3. אחר כך התחברו ל-SmartThings ואשרו גישה. כל השאר "
        "אוטומטי.\n\nה-API של SmartThings דורש [מנוי API]({plans_url}) פעיל.",
        "1. Откройте [страницу токенов SmartThings]({token_url}), войдите и создайте токен. Отметьте все "
        "разрешения **Devices**, **Locations** и **Apps**.\n2. Вставьте его сюда. Он используется один раз, "
        "чтобы создать ваше OAuth-приложение SmartThings, и не сохраняется.\n3. Затем войдите в SmartThings "
        "и разрешите доступ. Остальное автоматически.\n\nДля API SmartThings нужен активный "
        "[API-план]({plans_url})."),
    "pat_token": ("Personal Access Token", "Personal Access Token", "Personal Access Token"),
    "manual_title": ("Manual login", "התחברות ידנית", "Ручной вход"),
    "manual_desc": ("From an OAuth app you created with the SmartThings CLI (see the README).",
                    "מאפליקציית OAuth שיצרתם עם SmartThings CLI (ראו README).",
                    "Из OAuth-приложения, созданного в SmartThings CLI (см. README)."),
    "client_id": ("OAuth Client ID", "OAuth Client ID", "OAuth Client ID"),
    "client_secret": ("OAuth Client Secret", "OAuth Client Secret", "OAuth Client Secret"),
    "refresh": ("Refresh token", "Refresh token", "Refresh token"),
    "invalid_pat": ("That token was not accepted. Check it was copied whole and has not expired (they last 24 hours).",
                    "הטוקן לא התקבל. ודאו שהועתק במלואו ושלא פג (תוקפו 24 שעות).",
                    "Токен не принят. Проверьте, что он скопирован целиком и не истёк (действует 24 часа)."),
    "entitlement_required": (
        "SmartThings refused to create the app: the token needs the Apps scopes, and the account needs an active API plan.",
        "SmartThings סירב ליצור את האפליקציה: לטוקן חסרות הרשאות Apps, או שאין לחשבון מנוי API פעיל.",
        "SmartThings отказался создать приложение: токену нужны разрешения Apps, а аккаунту — активный API-план."),
    "app_forbidden": (
        "The token works (it can read your devices), but SmartThings won't let it create an app. Either the token is missing the Apps scopes (make a new one with every Apps box ticked), or the account has no active SmartThings API plan. Until then, choose \"Use Home Assistant's SmartThings integration\" or Manual.",
        "הטוקן תקין (הוא קורא את המכשירים), אבל SmartThings לא מרשה לו ליצור אפליקציה. או שחסרות בו הרשאות Apps (צרו טוקן חדש עם כל תיבות Apps מסומנות), או שאין לחשבון מנוי API פעיל של SmartThings. עד אז בחרו \"שימוש באינטגרציית SmartThings\" או ידני.",
        "Токен рабочий (читает устройства), но SmartThings не даёт ему создать приложение. Либо у токена нет разрешений Apps (создайте новый со всеми галочками Apps), либо у аккаунта нет активного API-плана SmartThings. Пока выберите «Использовать интеграцию SmartThings» или вручную."),
    "scopes_missing": (
        "This token cannot read your devices or create an app. Make a new one with every Devices, Locations and Apps box ticked.",
        "הטוקן הזה לא יכול לקרוא מכשירים או ליצור אפליקציה. צרו טוקן חדש עם כל התיבות של Devices, Locations ו-Apps מסומנות.",
        "Этот токен не может читать устройства и создавать приложения. Создайте новый со всеми галочками Devices, Locations и Apps."),
    "quota_exceeded": ("The SmartThings API quota is used up for now.", "מכסת ה-API של SmartThings נגמרה כרגע.",
                       "Квота API SmartThings сейчас исчерпана."),
    "cannot_connect": ("Could not reach SmartThings. Try again.", "אין חיבור ל-SmartThings. נסו שוב.",
                       "Не удалось связаться со SmartThings. Попробуйте ещё раз."),
    "no_url": ("Home Assistant does not know its own address for the login to return to. Set it in Settings > System > Network, or enable My Home Assistant.",
               "Home Assistant לא יודע את הכתובת שלו כדי לחזור אליה אחרי ההתחברות. הגדירו אותה ב-הגדרות > מערכת > רשת, או הפעילו את My Home Assistant.",
               "Home Assistant не знает свой адрес для возврата после входа. Укажите его в Настройки > Система > Сеть или включите My Home Assistant."),
    "single_instance_allowed": ("SmartThings OAuth2 is already set up.", "SmartThings OAuth2 כבר מוגדרת.",
                                "SmartThings OAuth2 уже настроена."),
    "official_missing": ("Set up Home Assistant's SmartThings integration first.",
                         "הגדירו קודם את אינטגרציית SmartThings של Home Assistant.",
                         "Сначала настройте интеграцию SmartThings в Home Assistant."),
    "no_refresh_token": ("SmartThings did not return a refresh token. Try again.",
                         "SmartThings לא החזיר refresh token. נסו שוב.",
                         "SmartThings не вернул refresh token. Попробуйте ещё раз."),
    "already_configured": ("Already set up.", "כבר מוגדר.", "Уже настроено."),
}
ERRORS = ("invalid_pat", "entitlement_required", "app_forbidden", "scopes_missing", "quota_exceeded", "cannot_connect", "no_url")
ABORTS = ("single_instance_allowed", "official_missing", "no_refresh_token", "already_configured")

for i, lang in enumerate(("en", "he", "ru")):
    def states(table):
        return {k: v[i] for k, v in table.items()}
    s = {k: v[i] for k, v in SETUP.items()}
    config = {
        "step": {
            "user": {"title": s["user_title"], "description": s["user_desc"],
                     "menu_options": {"official": s["official"], "pat": s["pat"], "manual": s["manual"]}},
            "pat": {"title": s["pat_title"], "description": s["pat_desc"], "data": {"pat_token": s["pat_token"]}},
            "manual": {"title": s["manual_title"], "description": s["manual_desc"],
                       "data": {"oauth_client_id": s["client_id"], "oauth_client_secret": s["client_secret"],
                                "seed_oauth_refresh_token": s["refresh"]}},
        },
        "error": {k: s[k] for k in ERRORS},
        "abort": {k: s[k] for k in ABORTS},
    }
    data = {"config": config, "options": {"step": {"init": {
        "title": OPTIONS["title"][i],
        "description": OPTIONS["description"][i],
        "data": {"exclude_devices": OPTIONS["exclude_devices"][i], "exclude_names": OPTIONS["exclude_names"][i],
                 "detailed_logs": OPTIONS["detailed_logs"][i], "event_stream": OPTIONS["event_stream"][i]},
        "data_description": {"detailed_logs": OPTIONS["detailed_logs_desc"][i],
                             "event_stream": OPTIONS["event_stream_desc"][i]},
    }}}, "entity": {"select": {
        "washer_program": {"state": states(courses.WASHER_TABLE_00)},
        "dryer_program": {"state": states(courses.DRYER_TABLE_03)},
        "dry_level": {"state": states(DRY_LEVEL)},
        "coolselect": {"state": states(courses.COOLSELECT_NAMES)},
    }}}
    (PKG / "translations" / f"{lang}.json").write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(lang, "ok")
