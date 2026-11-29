"""Direct Hebrew commands for visible Windows applications."""
import asyncio
import ctypes
from ctypes import wintypes
import re
import win32con
import win32gui
import win32process

from backtalk import windows_apps as apps


def identity(window):
    hwnd, title = window
    if not win32gui.IsWindow(hwnd) or win32gui.GetWindowText(hwnd) != title:
        raise ValueError("החלון השתנה. בקש את הפעולה שוב.")
    return win32process.GetWindowThreadProcessId(hwnd)


async def dispatch(sentence, approve):
    fields = re.fullmatch(r"(?:הצג|תציג|הראה)(?: לי)? (?:את )?(?:השדות|שדות)(?: הזמינים)? בחלון (.+)", sentence)
    write = re.fullmatch(r"(?:הקלד|תקליד|כתוב|תכתוב)(?: לי)? (.+) בשדה (.+?) בחלון (.+)", sentence)
    scroll = re.fullmatch(r"(?:גלול|תגלול) (למעלה|למטה) בחלון (.+)", sentence)
    resize = re.fullmatch(r"(מזער|תמזער|הגדל|תגדיל|שחזר|תשחזר)(?: את)? (?:החלון|חלון) (.+)", sentence)
    read = re.fullmatch(r"(?:מה כתוב|מה מופיע|קרא (?:לי )?את הטקסט) בחלון (.+)", sentence)
    choices = re.fullmatch(r"(?:הצג|תציג)(?: לי)? (?:פריטים|אפשרויות בחירה) בחלון (.+)", sentence)
    select = re.fullmatch(r"(?:בחר|תבחר)(?: את)? (.+?) בחלון (.+)", sentence)
    match = fields or write or scroll or resize or read or choices or select
    if not match:
        return None

    try:
        window = apps.target(match.groups()[-1])
        initial = identity(window)
        if read:
            result = await asyncio.to_thread(apps.controls, window, operation="visibleText")
            return result["text"][:1800] or "לא זוהה טקסט גלוי דרך ממשק הנגישות בחלון הזה."
        if choices or select:
            items = await asyncio.to_thread(apps.controls, window, operation="choices")
            if choices:
                return (", ".join(x["name"] for x in items)[:1200] or "אין פריטים זמינים לבחירה.")
            matches = [x for x in items if apps.clean(x["name"]) == apps.clean(select[1])]
            if len(matches) != 1:
                return "לא מצאתי פריט יחיד בשם הזה."
            approved = await approve("בחירת פריט", select[1]+" | "+window[1])
        elif fields or write:
            items = await asyncio.to_thread(apps.controls, window, operation="fields")
            if fields:
                labels = [x["name"] or x["id"] for x in items if x["name"] or x["id"]]
                return "השדות הזמינים הם " + ", ".join(labels) if labels else "אין בחלון שדה טקסט מזוהה וניתן לעריכה."
            name = apps.clean(write[2])
            viable = [x for x in items if name in (apps.clean(x["id"]), apps.clean(x["name"]))]
            if len(viable) != 1:
                return "לא נמצא שדה יחיד בשם הזה. אמור הצג שדות בחלון ואחר כך את שם היישום."
            field = viable[0]
            approved = await approve("הקלדה בשדה ריק", f"{window[1]} | {write[2]} | {write[1]}")
        else:
            approved = await approve("גלילת חלון" if scroll else "שינוי תצוגת חלון", match[1]+" | "+window[1])
        if not approved:
            return "הפעולה בוטלה."
        if identity(window) != initial:
            return "זהות החלון השתנתה. בקש את הפעולה שוב."
        if select:
            result = await asyncio.to_thread(apps.controls, window, operation="select", **matches[0])
            return "הפריט נבחר." if result["selected"] else "ווינדוס לא אישר שהפריט נבחר."
        if write:
            result = await asyncio.to_thread(apps.controls, window, operation="write", text=write[1], **field)
            if result["status"] == "verified":
                return "הטקסט הוזן ונבדק בשדה "+write[2]+"."
            if result["status"] == "occupied":
                return "השדה כבר מכיל טקסט. התוכן הקיים נשמר."
            return "ההקלדה נשלחה, אבל לא הצלחתי לאמת את תוכן השדה."
        if scroll:
            result = await asyncio.to_thread(apps.controls, window, operation="scroll",
                                             direction="down" if scroll[1]=="למטה" else "up")
            return {"moved":"החלון נגלל "+scroll[1]+".", "unchanged":"מיקום הגלילה נשאר זהה.",
                    "noUniqueArea":"לא זיהיתי אזור גלילה יחיד בחלון."}[result["status"]]
        if resize[1] in ("מזער", "תמזער"):
            mode = win32con.SW_MINIMIZE
        elif resize[1] in ("הגדל", "תגדיל"):
            mode = win32con.SW_MAXIMIZE
        else:
            mode = win32con.SW_SHOWNORMAL
        hwnd = window[0]
        ctypes.windll.user32.ShowWindowAsync(wintypes.HWND(hwnd), mode)
        expected = {win32con.SW_MINIMIZE:win32con.SW_SHOWMINIMIZED, win32con.SW_MAXIMIZE:win32con.SW_SHOWMAXIMIZED,
                    win32con.SW_SHOWNORMAL:win32con.SW_SHOWNORMAL}[mode]
        for _ in range(10):
            if win32gui.GetWindowPlacement(hwnd)[1] == expected:
                return "תצוגת החלון עודכנה."
            await asyncio.sleep(.05)
        return "ווינדוס קיבל את הבקשה. שינוי החלון לא אומת."
    except ValueError as error:
        return str(error)


async def local_command(stripped, approve):
    if stripped in {"אילו חלונות פתוחים","הצג חלונות","הצג חלונות פתוחים"}:
        return "החלונות הפתוחים כוללים "+", ".join(f"{t} (מספר {h})" for h,t in apps.windows()[:25])
    if stripped in {"מה מוצג במחשבון","קרא את תוצאת המחשבון"}:
        w=apps.target("מחשבון")
        display=await asyncio.to_thread(apps.controls,w,display="CalculatorResults")
        return display["text"]
    direct = await dispatch(stripped, approve)
    if direct is not None:
        return direct
    control=re.fullmatch(r"(?:הצג|תציג)(?: לי)? (?:את ה)?כפתורים בחלון (.+)",stripped)
    click=re.fullmatch(r"(?:לחץ|תלחץ) על (.+?) בחלון (.+)",stripped)
    if control or click:
        try:
            window=apps.target(control[1] if control else click[2])
        except ValueError as error:
            return str(error)
        items=await asyncio.to_thread(apps.controls,window)
        if control:return "הכפתורים כוללים "+", ".join(x["name"] for x in items if x["name"])[:1000]
        matches=[x for x in items if apps.clean(x["name"])==apps.clean(click[1])]
        if len(matches)!=1:return "לא מצאתי כפתור יחיד בשם הזה בחלון."
        if re.search(r"שליח|שלח|רכיש|רכוש|תשלום|מחק|מחיקה|פרס[ום]|שיתו[ףפ]|send|submit|pay|delete|purchase|publish|share",matches[0]["name"],re.I):
            return "לפעולה הזאת דרושים פרטי היעד והתוכן. אמור משימת מחשב ותאר את הפעולה המדויקת."
        if not await approve("לחיצה על כפתור",matches[0]["name"]+" בחלון "+window[1]):return "הלחיצה בוטלה."
        outcome=await asyncio.to_thread(apps.controls,window,matches[0])
        return "ווינדוס הפעיל את הכפתור "+outcome["name"]+" בחלון "+outcome["window"]+"."
    app=re.fullmatch(r"(?:בבקשה[, ]+)?(?:אתה יכול |אפשר |תוכל )?(?:לפתוח|פתח|תפתח|תפעיל|להפעיל|הפעל)(?: לי)? (?:בבקשה )?(?:את )?(?:(?:האפליקציה|אפליקציית|התוכנה|תוכנת|היישום|אפליקציה) (?:של )?)?(.{1,65}?)(?:[, ]+בבקשה)?",stripped)
    if app:
        app=await asyncio.to_thread(apps.lookup,app[1])
        if app:
            if not await approve("פתיחת יישום",app["Name"]):return "הפתיחה בוטלה."
            return await asyncio.to_thread(apps.launch,app)
    focus=re.fullmatch(r"(?:עבור|תעבור)(?: בבקשה)? לחלון (.+)",stripped)
    if focus:
        if not await approve("העברת מיקוד",focus[1]):return "המעבר בוטל."
        return apps.focus(focus[1])
    return None
