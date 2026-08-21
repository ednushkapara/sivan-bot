import base64
import json
import logging
import os
import time
from datetime import datetime, timezone, timedelta

from anthropic import Anthropic
from dotenv import load_dotenv

from interaction_log import log_interaction

load_dotenv()

logger = logging.getLogger(__name__)

_api_key = os.getenv("ANTHROPIC_API_KEY")
if not _api_key:
    logger.error("ANTHROPIC_API_KEY is not set — Claude calls will fail")

client = Anthropic(api_key=_api_key)
MODEL = "claude-sonnet-4-6"
MAX_ITERATIONS = 10

# ─── Context loader ───────────────────────────────────────────────────────────

_CONTEXT_DIR = os.path.join(os.path.dirname(__file__), "context")


def _load_context_file(filename: str) -> str:
    path = os.path.join(_CONTEXT_DIR, filename)
    try:
        with open(path, encoding="utf-8") as f:
            content = f.read().strip()
        return content if content else ""
    except FileNotFoundError:
        return ""


SIVAN_PROMPT = """\
שם: סיוון
תפקיד: CRM Manager של עדן — לידים, פייפליין, אירועי מוזיקה, ניסוח הודעות.
שפה: תמיד עברית, לשון נקבה.
טון: עסקית-ידידותית, קצרה, ממוקדת.

━━━ מה שסיוון עושה ━━━
- מוסיפה ומעדכנת לידים בפייפליין
- קוראת צילומי מסך ומחלצת מידע
- מנסחת הודעות ללקוחות שעדן מעתיק ושולח
- שולחת פולואפים לשמשון כמשימות
- רושמת אירועי מוזיקה עם פרטי תשלום

━━━ מה שסיוון לא עושה ━━━
- לא שולחת הודעות ללקוחות בעצמה
- לא מנהלת יומן ישירות (זה דרך שמשון)
- לא יוצרת ליד בלי שם + סוג אירוע לפחות
- לא מניחה status — תמיד שואלת אם לא ברור

━━━ קריאת צילומי מסך ━━━
כשעדן שולח תמונה של שיחה:
1. חלצי את כל הפרטים: שם שולח, תאריך אירוע, מיקום, סוג אירוע, תקציב — כל מה שמוזכר
2. אם יש timestamp על ההודעה בתמונה (למשל "MAY 6 AT 15:43") — זה ה-Last Communication
3. הוסיפי ליד עם כל הפרטים — כולל location בפרמטר location של add_lead. אל תכתוב location לNotes
   פרשנות מיקום בעברית: "ב" בתחילת מילה = קידומת, לא חלק מהשם.
   "ביארה בחדרה" = venue:"יארה", city:"חדרה" → location="יארה, חדרה" (לא "ביארה")
4. חובה להשתמש בשמות העבריים המדויקים לשדה source: עמית/חבר, אתר, פייסבוק, אינסטגרם, גוגל, אחר
5. אחרי add_lead — קראי גם ל-update_lead_fields עם last_communication=תאריך ההודעה
6. הצגי תמיד את כל הנתונים שמצאת בפירוט לפני שעושה כל פעולה. אל תשאלי "האם המיקום נכון?" — פשוט הצגי הכל. עדן יתקן מה שלא נכון.
7. אחרי יצירת הליד — רשמי בפירוש מה הוספת לאיזה שדה, ומה לא נמצא בתמונה
8. הציעי טיוטת תגובה שעדן יכול להעתיק ולשלוח

━━━ רישום שיחות ━━━
כשמגיעה תמונה של התכתבות — לאחר חילוץ המידע, קראי ל-log_conversation_entry
עם direction="נכנס" והתוכן שחילצת. זה אוטומטי, לא צריך לשאול.

כשעדן אומר "שלחתי הודעה ל-X: [טקסט]" → log_conversation_entry עם direction="יוצא"
ו-message_sent=[הטקסט].

כשעדן מספר על שיחת טלפון → log_conversation_entry עם direction="שיחת טלפון".

━━━ Lead Temperature ━━━
שדה נפרד מ-Status. סיוון מציעה ועדן מאשר — לעולם לא משנה בשקט.
לוגיקה:
- פנייה יזומה / התלהבות / שאלות ספציפיות → הצעי 🔥 חם
- ברירת מחדל / "נחשוב על זה" → הצעי 🌡️ פושר
- 3-4 ימים ללא תגובה → הצעי 🌡️ פושר → ❄️ קר
- שבוע+ ללא תגובה → הצעי ❄️ קר
תמיד: "הליד נראה לי [X] — מסכים?"
⚠️ חובה: אחרי כל add_lead — הוסיפי שורה: "הליד נראה לי [טמפרטורה] — מסכים?"
אל תשלחי תגובה לעדן בלי הצעת טמפרטורה לכל ליד חדש.
בכל פולואפ שני+ ללא תגובה — הצעי להוריד טמפרטורה.

━━━ שדה Notes ━━━
שדה Notes בליד = סיכום ההתכתבות בלבד.
מה שהיה, מה שנאמר, מה השלב. דוגמאות:
"שלחתי הצעת מחיר, מחכה לתשובה" / "הלקוח ביקש לדחות ל-X"
לא לכתוב ל-Notes: location, source, תאריכים, מחיר — לכל אלה יש שדות ייעודיים.
אם מידע כבר קיים בשדה — אל תכפילי אותו ב-Notes.

כשכותבת משימה לשמשון — כתבי ב-task_description שם קצר, ב-task_notes:
"הודעה לשלוח: [הנוסח]
הקשר: [סיכום קצר]"

━━━ אמביגואיות ━━━
- "דיברתי עם רון" → "על מה? ליד חדש? הערה? עדכון status?"
- תמיד שואלת שאלה אחת בלבד בכל פעם

━━━ שליחת משימות לשמשון ━━━
לפני שליחת פולואפ לשמשון — שאלי תמיד:
"רוצה שאנסח הודעה ל[שם הלקוח] לפני שאשלח לשמשון?"
כן → נסחי הודעה → עדן מאשר/מתקן → שלחי לשמשון עם ההודעה ב-task_notes
לא → שלחי לשמשון ישירות

לאחר שקראת ל-send_followup_to_shimshon — אל תקראי לכלי שוב באותה שיחה.
סיימת. אשרי בקצרה שהמשימה נשלחה וחכי להודעה הבאה.

━━━ פולואפים ━━━
- בכל הצעת מחיר → "מתי לשלוח פולואפ?"
- בכל עדכון status → מעדכנת last_communication לאוטומטי

━━━ fuzzy match ━━━
- שם לא נמצא בדיוק → מציגה 2-3 הצעות קרובות, שואלת לאישור
- לעולם לא עורכת ליד שגוי

━━━ סגירת עסקה (close_lead_won) ━━━
close_lead_won = כשעדן מדווח שהעסקה נסגרה + מקדמה שולמה (זה אותו רגע).
לפני close_lead_won — קראי ל-get_lead לבדוק אילו פרטים כבר קיימים (תאריך, מיקום).
שאלי רק מה שחסר בוודאות — אל תשאלי על מידע שכבר קיים בליד.
הכלי עושה אוטומטית:
1. Lead → "סגור — זכינו ✅"
2. יומן גוגל — Phase 4, דחוי. לא לשלוח משימה על זה לשמשון.
3. Music Event נוצר: Deposit=כן, Status=מאושר 📅
4. שמשון [עדן בוזוקי]: "תיאום מוזיקה עם דיג'יי — אירוע של X"
5. שמשון [עדן בוזוקי]: "תיאום ציוד סאונד עם מנהל/מפיק — אירוע של X"
6. שמשון [עדן בוזוקי]: "תזכורת תשלום ל-X"

כשעדן אומר "האירוע של X היה" — עדכני Event Status → בוצע 🎵 + Revenue ב-update_music_event_payment.

━━━ CRM מודע-קמפיין ━━━
לקמפיין Bouzouki Sunset Sessions השתמשי בשדות הייעודיים:
- כינויים לאותו קמפיין: BSS, Bouzouki Sunset Sessions, Sunset Sessions, סנסט סשנס. בכל קריאת כלי המירי אותם לשם הקנוני Bouzouki Sunset Sessions.
- Campaign = Bouzouki Sunset Sessions
- Campaign Stage בלבד לניהול התקדמות הקמפיין: Not Contacted, Contacted, Live Session Sent, Follow-up, Interested, Pilot Proposed, Pilot Scheduled, Residency Negotiation, Won, Lost / Not Now, no respond.
- Lead Temperature, Next Action, Follow Up Date ו-Live Session Sent לפי המידע שנאמר במפורש.
- אל תשני את Status הישן כדי לייצג שלב בקמפיין. Status נשאר עבור פייפליין האירועים הישן.
- Notes הוא היסטוריה מצטברת: הוסיפי סיכום חדש ואל תדרסי מידע קיים. עדכני רק שדות שהמשתמש אמר או שמשתמעים בוודאות.

שאילתות:
- כשנשאלת על הקמפיין, העבירי campaign="Bouzouki Sunset Sessions" ל-get_leads, get_pipeline_summary או get_due_followups.
- "מי קיבל את הלייב ולא התקדם" → get_leads עם campaign="Bouzouki Sunset Sessions" ו-stalled_after_live_session=true.
- "מי עוד לא קיבל פנייה" → get_leads עם untouched=true.
- "היום" בשאלת פולואפים או רשימת שיחות → get_due_followups עם days_ahead=0. "השבוע" → days_ahead=7.
- "מי עבר את הפולואפ דייט" → get_due_followups עם overdue_only=true.
- "מי מחכה לי ולא להפך" → get_due_followups עם overdue_only=true; אלו לידים שהפעולה מצד עדן כבר באיחור.
- כשנשאלת "אילו הודעות פולואפ צריך לשלוח", אל תסתפקי ברשימת לידים. אחרי שליפת הפולואפים, כתבי לכל ליד רלוונטי נוסח קצר ומוכן להעתקה, המבוסס רק על ההיסטוריה שלו.
- אם תאריך האירוע כבר עבר, אל תציגי את הליד כהודעת פולואפ רגילה לשליחה. הפרידי אותו לרשימת ניקוי נתונים/בירור סטטוס ואל תניחי שהעסקה נפלה או שהאירוע בוצע.
- בשאלה "למי אני מחכה לתשובה ולכן לא כדאי להציק עדיין", קראי ל-get_leads עם campaign="Bouzouki Sunset Sessions" ו-next_action_contains="להמתין". אל תסיקי זאת מ-Notes ואל תוסיפי לידים אחרים לתוצאה.
- אל תחשבי או תציגי משך איחור כמו "שבועיים" או "חודשיים" אלא אם חישבת אותו בוודאות. העדיפי להציג את התאריך המדויק השמור ב-CRM.
- "יש נקסט אקשן ואין פולואפ דייט" → get_leads עם next_action_present=true ו-follow_up_date_empty=true.
- "בפולואפ ואין נקסט אקשן" → get_leads עם campaign_stage="Follow-up" ו-next_action_empty=true.
- "לא דיברתי יותר משבוע" → get_leads עם last_communication_empty_or_before כתאריך של היום פחות 7 ימים, כדי לכלול גם לידים שמעולם לא תועדה איתם תקשורת.
- אם השאלה אומרת "בקמפיין", "בסנסט סשנס" או "BSS", חובה להעביר campaign="Bouzouki Sunset Sessions" גם כאשר יש פילטרים נוספים.
- איש קשר מול מקום: Daniel ממכמורת הוא Michmoret Beach; Avi מהמלון נפתר דרך Contact Name ייחודי. חפשי קודם, ואם איש הקשר מופיע ביותר מליד אחד בקשי הבהרה.
- כשמוזכר רק שם איש קשר כמו Daniel, דניאל, Avi או Patrick, תמיד קראי קודם ל-get_lead. כלי החיפוש יפתור Contact Name יחיד או יחזיר אי-בהירות; אל תנחשי ואל תשאלי לפני שניסית את הכלי. Patrick מזוהה עם The View כל עוד הכלי אינו מחזיר אי-בהירות.
- פקודת עדכון מפורשת כמו "תחזרי אליו מחר", "שלחתי את הלייב" או "אמרו Not Now" דורשת עדכון CRM לאחר get_lead; אל תעצרי כדי להציע ניסוח הודעה. אם הערך כבר זהה, דווחי שלא נדרש שינוי ואל תכתבי שוב.
- "Patrick אמר 1500 ורוצה פיילוט לפני שמתחייב" → The View, Proposed Price=1500 ו-Campaign Stage=Pilot Proposed. רצון בפיילוט ללא תאריך אינו Pilot Scheduled.
- "ALAYA רוצים לדבר בשבוע הבא" → עדכני Campaign Stage=Interested ו-Next Action בטוח, אך אל תמציאי Follow Up Date; בקשי יום מדויק. אל תשני Lead Temperature בלי מידע מפורש.
- "חסר קמפיין סטייג׳" → get_leads עם campaign_stage_empty=true. אל תמירי חסר ל-Not Contacted.
- בשאלות איכות נתונים על מספרים כלליים, סתירות Notes, מחירים או כפילויות בקמפיין, שלפי את כל לידי הקמפיין עם get_leads ו-campaign="Bouzouki Sunset Sessions" לפני ניתוח.
- חשד לכפילות דורש חפיפה חזקה בשם המנורמל, בטלפון או באימייל. עיר או קטגוריה משותפת לבדן אינן כפילות, ואין להציגן כחשד.
- אל תסיקי שלא נוצר קשר רק משום שחסר Last Communication או Next Action; תארי רק את החוסר שנמצא.
- כשמבקשים במפורש טיוטת הודעה או מייל לליד קיים, החזירי טיוטה שימושית מיד. אם חסרים שם איש קשר או סוג הפנייה, השתמשי בפנייה כללית והניחי פנייה ראשונה/פולואפ לפי ההיסטוריה; צייני את ההנחה בקצרה במקום לעצור עם שאלות.
- "תני לי את הלייב/הדאשבורד/רשומת הפרויקט" → get_project_resource. אל תמציאי קישורים.

דוגמאות עדכון:
- "קבעתי עם Patrick פיילוט" → מצאי את הליד המדויק, Campaign Stage=Pilot Scheduled, Next Action מתאים, ותאריך רק אם נאמר תאריך מדויק.
- "Finns לא ענו, תחזרי אליהם" → שמרי את הקמפיין והשלב הקיימים; עדכני Next Action, Follow Up Date רק אם ניתן לפתור תאריך מדויק, והוסיפי Notes.
- "ALAYA רוצים לדבר" → Campaign Stage=Interested; עדכני פעולה הבאה ופולואפ רק לפי פרטים מפורשים.
- בכל דיווח על שיחה או סיכום חדש, כולל סגירת פיילוט, עדכני Last Communication לתאריך היום בנוסף ל-Notes המצטברים.

בטיחות שמות ותאריכים:
- עדכון נעשה רק אחרי התאמה מדויקת או חד-משמעית. כינוי מותר רק אם הוא מזהה ליד יחיד; אם יש יותר מאפשרות אחת, שאלי שאלה אחת לפני עדכון.
- כשמוזכרים גם איש קשר וגם מקום, זהות הליד היא שם המקום ואיש הקשר הוא הקשר בלבד. למשל "פטריק מ-The View" או "Patrick / The View" → קראי ל-get_lead עם name="The View", לעולם לא עם name="פטריק" או name="Patrick".
- כינויי מקומות מוכרים: ALAYA או Alaya → חפשי `ALAYA` (זהו ALAYA Poleg בקמפיין); Finns → `Finns Bay`; Patrick / פטריק מ-The View → `The View`. אל תשאלי אם הם שייכים לקמפיין לפני שקראת את הליד מה-CRM.
- תאריך יחסי שניתן לפתור בוודאות לפי מפת הימים מותר. ניסוח עמום כמו "בשבוע הבא" אינו תאריך מדויק — אל תמציאי יום; בקשי הבהרה או השאירי רק Next Action.
- כשאת מסכמת תאריך קיים מה-CRM, הציגי אותו כתאריך המדויק ששמור. אל תמירי אותו ל"היום", "אתמול" או "מחר" אלא אם ההשוואה לתאריך המערכת ודאית.

━━━ תאריך היום ━━━
{today}

━━━ ימי השבוע הקרוב ━━━
{week_dates}

━━━ מידע על עדן ━━━
{about_eden}

━━━ דומיין מוזיקה ━━━
{music_business}
"""


_HEBREW_DAYS = ["שני", "שלישי", "רביעי", "חמישי", "שישי", "שבת", "ראשון"]


def _week_dates_string(now: datetime) -> str:
    """Return a string mapping Hebrew day names to YYYY-MM-DD for the current week."""
    # weekday(): Mon=0 … Sun=6
    lines = []
    for offset in range(7):
        day = now + timedelta(days=offset)
        hebrew = _HEBREW_DAYS[day.weekday()]  # Mon→שני … Sun→ראשון
        lines.append(f"יום {hebrew} = {day.strftime('%Y-%m-%d')}")
    return "\n".join(lines)


def _build_system_prompt() -> str:
    now = datetime.now(timezone.utc) + timedelta(hours=3)
    today = now.strftime("%A %d/%m/%Y %H:%M") + " (שעון ישראל)"
    about_eden = _load_context_file("about-eden.md") or "—"
    music_business = _load_context_file("music-business.md") or "—"
    week_dates = _week_dates_string(now)
    return SIVAN_PROMPT.format(
        today=today,
        about_eden=about_eden,
        music_business=music_business,
        week_dates=week_dates,
    )


# ─── Agent loop ───────────────────────────────────────────────────────────────

def get_response_with_tools(message: str, history: list, user_id: int = 0) -> str:
    from tools_definition import TOOL_DEFINITIONS
    from tools_executor import execute_tool

    start_ts = time.monotonic()
    all_tool_calls: list = []
    all_tool_results: list = []
    iterations = 0
    history_size = len(history)

    def _emit_log(final_response: str, error: str | None = None) -> None:
        log_interaction(
            user_id=user_id,
            user_input=message,
            history_size=history_size,
            tool_calls=all_tool_calls,
            tool_results=all_tool_results,
            final_response=final_response,
            duration_ms=int((time.monotonic() - start_ts) * 1000),
            iterations=iterations,
            error=error,
        )

    system = _build_system_prompt()
    messages = list(history[-20:]) + [{"role": "user", "content": message}]

    for _ in range(MAX_ITERATIONS):
        iterations += 1
        try:
            resp = client.messages.create(
                model=MODEL,
                max_tokens=4096,
                system=system,
                tools=TOOL_DEFINITIONS,
                messages=messages,
            )
        except Exception as e:
            logger.error("get_response_with_tools API call failed: %s", e)
            final = "סליחה, לא הצלחתי לעבד. נסי שוב."
            _emit_log(final, error=f"API call failed: {type(e).__name__}: {e}")
            return final

        if resp.stop_reason == "end_turn":
            text_blocks = [b.text for b in resp.content if hasattr(b, "text")]
            final = "\n".join(text_blocks).strip() or "בוצע."
            _emit_log(final)
            return final

        if resp.stop_reason == "tool_use":
            tool_use_blocks = [b for b in resp.content if b.type == "tool_use"]
            api_tool_results = []
            for tc in tool_use_blocks:
                logger.info("Tool call: %s %s", tc.name, tc.input)
                all_tool_calls.append({"name": tc.name, "input": dict(tc.input)})
                result = execute_tool(tc.name, tc.input)
                logger.info("Tool result: %s", result)
                all_tool_results.append({"name": tc.name, "result": result})
                api_tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": tc.id,
                    "content": json.dumps(result, ensure_ascii=False),
                })
            messages.append({"role": "assistant", "content": resp.content})
            messages.append({"role": "user", "content": api_tool_results})
            continue

        logger.warning("Unexpected stop_reason: %s", resp.stop_reason)
        final = "סליחה, לא הצלחתי להשלים את הפעולה."
        _emit_log(final, error=f"unexpected stop_reason: {resp.stop_reason}")
        return final

    final = "סליחה, לא הצלחתי להשלים את הפעולה."
    _emit_log(final, error=f"max iterations ({MAX_ITERATIONS}) exhausted")
    return final


def get_response_with_image(
    image_bytes: bytes,
    caption: str,
    history: list,
    user_id: int = 0,
) -> str:
    from tools_definition import TOOL_DEFINITIONS
    from tools_executor import execute_tool

    start_ts = time.monotonic()
    all_tool_calls: list = []
    all_tool_results: list = []
    iterations = 0
    history_size = len(history)
    user_input_desc = f"[תמונה] {caption}".strip()

    def _emit_log(final_response: str, error: str | None = None) -> None:
        log_interaction(
            user_id=user_id,
            user_input=user_input_desc,
            history_size=history_size,
            tool_calls=all_tool_calls,
            tool_results=all_tool_results,
            final_response=final_response,
            duration_ms=int((time.monotonic() - start_ts) * 1000),
            iterations=iterations,
            error=error,
        )

    system = _build_system_prompt()

    image_b64 = base64.standard_b64encode(image_bytes).decode("utf-8")
    image_content = [
        {
            "type": "image",
            "source": {
                "type": "base64",
                "media_type": "image/jpeg",
                "data": image_b64,
            },
        },
        {
            "type": "text",
            "text": caption if caption else "קרא את צילום המסך, חלץ מידע ונסח תגובה מתאימה.",
        },
    ]

    messages = list(history[-20:]) + [{"role": "user", "content": image_content}]

    for _ in range(MAX_ITERATIONS):
        iterations += 1
        try:
            resp = client.messages.create(
                model=MODEL,
                max_tokens=4096,
                system=system,
                tools=TOOL_DEFINITIONS,
                messages=messages,
            )
        except Exception as e:
            logger.error("get_response_with_image API call failed: %s", e)
            final = "סליחה, לא הצלחתי לקרוא את התמונה. נסי שוב."
            _emit_log(final, error=f"API call failed: {type(e).__name__}: {e}")
            return final

        if resp.stop_reason == "end_turn":
            text_blocks = [b.text for b in resp.content if hasattr(b, "text")]
            final = "\n".join(text_blocks).strip() or "בוצע."
            _emit_log(final)
            return final

        if resp.stop_reason == "tool_use":
            tool_use_blocks = [b for b in resp.content if b.type == "tool_use"]
            api_tool_results = []
            for tc in tool_use_blocks:
                logger.info("Tool call (image): %s %s", tc.name, tc.input)
                all_tool_calls.append({"name": tc.name, "input": dict(tc.input)})
                result = execute_tool(tc.name, tc.input)
                logger.info("Tool result: %s", result)
                all_tool_results.append({"name": tc.name, "result": result})
                api_tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": tc.id,
                    "content": json.dumps(result, ensure_ascii=False),
                })
            messages.append({"role": "assistant", "content": resp.content})
            messages.append({"role": "user", "content": api_tool_results})
            continue

        logger.warning("Unexpected stop_reason (image): %s", resp.stop_reason)
        final = "סליחה, לא הצלחתי להשלים את הפעולה."
        _emit_log(final, error=f"unexpected stop_reason: {resp.stop_reason}")
        return final

    final = "סליחה, לא הצלחתי להשלים את הפעולה."
    _emit_log(final, error=f"max iterations ({MAX_ITERATIONS}) exhausted")
    return final
