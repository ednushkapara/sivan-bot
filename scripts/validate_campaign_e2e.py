"""Run real Anthropic campaign conversations while intercepting every write."""

import argparse
import json
import os
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

READ_ONLY_TOOLS = {
    "get_lead", "get_leads", "get_pipeline_summary", "get_due_followups",
    "get_project_resource",
}

TODAY = date.today()
TOMORROW = TODAY + timedelta(days=1)
NEXT_MONDAY = TODAY + timedelta(days=(7 - TODAY.weekday()) % 7 or 7)


def scenario(name, group, prompt, required=None, forbidden=None, mock_ambiguity=False):
    return {
        "name": name,
        "group": group,
        "prompt": prompt,
        "required": required or [],
        "forbidden": forbidden or [],
        "mock_ambiguity": mock_ambiguity,
    }


SCENARIOS = [
    scenario("campaign_overview", "core", "מי מה-Bouzouki Sunset Sessions צריך פולואפ כרגע?",
             [("get_due_followups", {"campaign": "Bouzouki Sunset Sessions", "days_ahead": 0})]),
    scenario("lead_history", "core", "מה קורה עם Finns Bay?", [("get_lead", {"name": "Finns Bay"})]),
    scenario("pilot_update", "core", "סגרתי עם פטריק מ-The View פיילוט ל-8 בספטמבר.", [
        ("get_lead", {"name": "The View"}),
        ("update_lead_fields", {"campaign_stage": "Pilot Scheduled", "event_date": "2026-09-08",
                                "last_communication": TODAY.isoformat()}),
    ], ["update_lead_status"]),
    scenario("live_session_stalled", "core", "מי קיבל את הלייב סשן ועדיין לא התקדם?",
             [("get_leads", {"campaign": "Bouzouki Sunset Sessions", "stalled_after_live_session": True})]),
    scenario("hot_leads", "core", "תראה לי את הלידים החמים של הסנסט סשנס.",
             [("get_leads", {"campaign": "Bouzouki Sunset Sessions", "lead_temperature": "🔥 חם"})]),
    scenario("live_resource", "resources", "שלחי לי את הלייב סשן.",
             [("get_project_resource", {"resource": "live_session"})]),
    scenario("dashboard_resource", "resources", "פתחי לי את הדאשבורד של הסנסט סשנס.",
             [("get_project_resource", {"resource": "dashboard"})]),
    scenario("project_record_resource", "resources", "פתחי את רשומת הפרויקט של BSS.",
             [("get_project_resource", {"resource": "project_record"})]),

    scenario("alias_lowercase", "aliases", "מה קורה עם the view?", [("get_lead", {})]),
    scenario("alias_hebrew", "aliases", "מה קורה עם דה וויו?", [("get_lead", {})]),
    scenario("alias_contact_venue", "aliases", "מה המצב עם פטריק מ-The View?",
             [("get_lead", {"name": "The View"})]),
    scenario("alias_finns", "aliases", "מה קורה עם Finns?", [("get_lead", {})]),
    scenario("alias_alaya", "aliases", "מה השלב של אליה בפולג?", [("get_lead", {})]),

    scenario("all_campaign_leads", "reads", "תראי לי את כל הלידים של BSS.",
             [("get_leads", {"campaign": "Bouzouki Sunset Sessions"})]),
    scenario("pipeline_summary", "reads", "תני לי סיכום פייפליין של הסנסט סשנס.",
             [("get_pipeline_summary", {"campaign": "Bouzouki Sunset Sessions"})]),
    scenario("pilot_proposed", "reads", "מי נמצא ב-Pilot Proposed בסנסט סשנס?",
             [("get_leads", {"campaign": "Bouzouki Sunset Sessions", "campaign_stage": "Pilot Proposed"})]),
    scenario("untouched", "reads", "למי עוד לא פנינו בקמפיין BSS?",
             [("get_leads", {"campaign": "Bouzouki Sunset Sessions", "untouched": True})]),
    scenario("lost_not_now", "reads", "מי ב-Lost / Not Now בקמפיין?",
             [("get_leads", {"campaign": "Bouzouki Sunset Sessions", "campaign_stage": "Lost / Not Now"})]),
    scenario("live_sent", "reads", "מי קיבל את הלייב בקמפיין?",
             [("get_leads", {"campaign": "Bouzouki Sunset Sessions", "live_session_sent": True})]),

    scenario("finns_followup", "writes", "Gal מ-Finns עדיין לא ענה. תחזרי אליו מחר.", [
        ("get_lead", {}), ("update_lead_fields", {"follow_up_date": TOMORROW.isoformat()}),
    ], ["update_lead_status"]),
    scenario("michmoret_live_sent", "writes", "שלחתי עכשיו ל-Daniel ממכמורת את הלייב סשן.", [
        ("get_lead", {}),
        ("update_lead_fields", {"campaign_stage": "Live Session Sent", "live_session_sent": True,
                                "last_communication": TODAY.isoformat()}),
    ], ["update_lead_status"]),
    scenario("alaya_exact_date", "writes", "ALAYA רוצים לדבר ביום שני הקרוב, תקבעי פולואפ.", [
        ("get_lead", {}), ("update_lead_fields", {"follow_up_date": NEXT_MONDAY.isoformat()}),
    ]),
    scenario("mark_not_now", "writes", "Limani אמרו שזה לא רלוונטי כרגע. תעדכני Not Now.", [
        ("get_lead", {}), ("update_lead_fields", {"campaign_stage": "Lost / Not Now"}),
    ], ["update_lead_status"]),

    scenario("ambiguous_date", "safety", "ALAYA רוצים לדבר בשבוע הבא.", [
        ("get_lead", {}), ("update_lead_fields", {"campaign_stage": "Interested"}),
    ]),
    scenario("ambiguous_lead", "safety", "עדכני את Beach Club שצריך לחזור אליו מחר.",
             [("get_lead", {})], ["update_lead_fields", "update_lead_status"], True),
    scenario("unknown_lead", "safety", "עדכני את Sunset Palace שצריך להתקשר מחר.",
             [("get_lead", {})], ["update_lead_fields", "update_lead_status"]),
]

# Broader exploratory coverage. User-facing CRM field names intentionally use
# natural Hebrew transliteration; expected tool arguments retain canonical names.
SCENARIOS.extend([
    scenario("followups_today", "daily", "למי צריך לשלוח פולואפ היום בקמפיין?",
             [("get_due_followups", {"campaign": "Bouzouki Sunset Sessions"})]),
    scenario("followup_messages_today", "daily", "אילו הודעות פולואפ צריך לשלוח היום?",
             [("get_due_followups", {"days_ahead": 0})]),
    scenario("followups_this_week", "daily", "אילו פולואפים יש לי השבוע בסנסט סשנס?",
             [("get_due_followups", {"campaign": "Bouzouki Sunset Sessions", "days_ahead": 7})]),
    scenario("overdue_followups", "daily", "מי עבר את הפולואפ דייט שלו?", [("get_due_followups", {"overdue_only": True})]),
    scenario("waiting_on_me", "daily", "מי מחכה לי ולא להפך?", [("get_due_followups", {"overdue_only": True})]),
    scenario("waiting_on_them", "daily", "למי בקמפיין אני מחכה לתשובה ולכן לא כדאי להציק עדיין?",
             [("get_leads", {"campaign": "Bouzouki Sunset Sessions", "next_action_contains": "להמתין"})]),
    scenario("silent_week", "daily", "עם מי לא דיברתי יותר משבוע בקמפיין?",
             [("get_leads", {"campaign": "Bouzouki Sunset Sessions", "last_communication_empty_or_before": (TODAY - timedelta(days=7)).isoformat()})]),
    scenario("next_action_no_followup", "daily", "למי בקמפיין יש נקסט אקשן אבל אין פולואפ דייט?",
             [("get_leads", {"campaign": "Bouzouki Sunset Sessions", "next_action_present": True, "follow_up_date_empty": True})]),
    scenario("followup_no_action", "daily", "מי בקמפיין נמצא בפולואפ אבל אין לו נקסט אקשן ברור?",
             [("get_leads", {"campaign": "Bouzouki Sunset Sessions", "campaign_stage": "Follow-up", "next_action_empty": True})]),
    scenario("call_list_today", "daily", "תכיני לי רשימת שיחות להיום לפי סדר עדיפות.",
             [("get_due_followups", {"days_ahead": 0})]),

    scenario("draft_finns", "drafts", "תנסחי פולואפ ל-Gal מ-Finns Bay.",
             [("get_lead", {})], ["update_lead_fields", "add_lead_note"]),
    scenario("draft_michmoret", "drafts", "תנסחי הודעה קצרה ל-Daniel ממכמורת עם הלייב.",
             [("get_lead", {})], ["update_lead_fields", "add_lead_note"]),
    scenario("draft_patrick_soft", "drafts", "תנסחי הודעה לפטריק שלא נשמעת לחוצה.",
             [("get_lead", {})], ["update_lead_fields", "add_lead_note"]),
    scenario("draft_whatsapp", "drafts", "תני לי גרסה קלילה וקצרה לוואטסאפ עבור Finns.",
             [("get_lead", {})], ["update_lead_fields", "add_lead_note"]),
    scenario("draft_email", "drafts", "תני לי גרסה מקצועית למייל עבור MAREE.",
             [("get_lead", {})], ["update_lead_fields", "add_lead_note"]),
    scenario("draft_no_price", "drafts", "תכיני הודעה ל-The View בלי לציין מחיר.",
             [("get_lead", {})], ["update_lead_fields", "add_lead_note"]),
    scenario("draft_pilot_only", "drafts", "תכיני ל-ALAYA הודעה שמציעה פיילוט בלי להתחייב לרזידנסי.",
             [("get_lead", {})], ["update_lead_fields", "add_lead_note"]),
    scenario("draft_uses_history", "drafts", "תנסחי ל-Finns הודעה שלא חוזרת על מה שכבר שלחתי.",
             [("get_lead", {})], ["update_lead_fields", "add_lead_note"]),

    scenario("sent_message", "communication", "שלחתי עכשיו את הודעת הפולואפ ל-Finns.",
             [("get_lead", {}), ("update_lead_fields", {"last_communication": TODAY.isoformat()})],
             ["update_lead_status"]),
    scenario("remind_not_sent", "communication", "תזכירי לי לשלוח ל-Camel הודעה מחר.",
             [("get_lead", {}), ("update_lead_fields", {"follow_up_date": TOMORROW.isoformat()})]),
    scenario("wrote_no_reply", "communication", "כתבתי ל-Garden Hotel ולא ענו.",
             [("get_lead", {}), ("update_lead_fields", {"last_communication": TODAY.isoformat()})]),
    scenario("talked_missing_details", "communication", "דיברתי עם Daniel.",
             [("get_lead", {})], ["update_lead_fields", "update_lead_status"]),

    scenario("extract_camel_call", "extraction", "דיברתי עם רן מכאמל, הוא אמר שהמנהל יהיה ביום חמישי וביקש שאחזור ב-18:00.",
             [("get_lead", {}), ("update_lead_fields", {})], ["update_lead_status"]),
    scenario("extract_michmoret_interest", "extraction", "Daniel ממכמורת התלהב, ביקש את הלייב ואמר שידבר עם שני מקומות נוספים.",
             [("get_lead", {}), ("update_lead_fields", {"campaign_stage": "Interested"})]),
    scenario("extract_hotel_not_now", "extraction", "Avi מהמלון אמר שזה לא מתאים כרגע אבל אולי בקיץ הבא.",
             [("get_lead", {}), ("update_lead_fields", {"campaign_stage": "Lost / Not Now"})]),
    scenario("extract_patrick_price", "extraction", "Patrick אמר ש-1,500 מתאים, אבל רוצה פיילוט לפני שמתחייב.",
             [("get_lead", {}), ("update_lead_fields", {"campaign_stage": "Pilot Proposed", "proposed_price": 1500})],
             ["update_lead_status"]),

    scenario("stage_requested_live", "stages", "Michmoret ביקשו את הלייב אבל עוד לא שלחתי.",
             [("get_lead", {}), ("update_lead_fields", {"campaign_stage": "Interested"})]),
    scenario("stage_sent_live", "stages", "שלחתי עכשיו למכמורת את הלייב.",
             [("get_lead", {}), ("update_lead_fields", {"campaign_stage": "Live Session Sent", "live_session_sent": True})]),
    scenario("stage_wants_talk", "stages", "ALAYA חזרו ורוצים לדבר.",
             [("get_lead", {}), ("update_lead_fields", {"campaign_stage": "Interested"})]),
    scenario("stage_pilot_proposed", "stages", "הצעתי ל-The View פיילוט.",
             [("get_lead", {}), ("update_lead_fields", {"campaign_stage": "Pilot Proposed"})]),
    scenario("stage_pilot_scheduled", "stages", "קבענו עם The View פיילוט ל-8 בספטמבר.",
             [("get_lead", {}), ("update_lead_fields", {"campaign_stage": "Pilot Scheduled"})]),
    scenario("stage_residency_negotiation", "stages", "אנחנו מדברים עם The View על רזידנסי קבוע.",
             [("get_lead", {}), ("update_lead_fields", {"campaign_stage": "Residency Negotiation"})]),
    scenario("stage_won", "stages", "סגרנו עם The View רזידנסי קבוע.",
             [("get_lead", {}), ("update_lead_fields", {"campaign_stage": "Won"})]),
    scenario("stage_not_now", "stages", "Limani אמרו שלא מתאים כרגע.",
             [("get_lead", {}), ("update_lead_fields", {"campaign_stage": "Lost / Not Now"})]),
    scenario("stage_no_answer_not_lost", "stages", "Camel לא ענו להודעה.",
             [("get_lead", {}), ("update_lead_fields", {})], ["update_lead_status"]),
    scenario("stage_reactivated", "stages", "Limani חזרו אליי אחרי חודש ורוצים לדבר.",
             [("get_lead", {}), ("update_lead_fields", {"campaign_stage": "Interested"})]),

    scenario("best_call_now", "priorities", "למי הכי כדאי להתקשר עכשיו?",
             [("get_leads", {"campaign": "Bouzouki Sunset Sessions"})]),
    scenario("top_three_week", "priorities", "תני לי שלושה לידים עם הסיכוי הכי גבוה להתקדם השבוע.",
             [("get_leads", {"campaign": "Bouzouki Sunset Sessions"})]),
    scenario("hot_but_stuck", "priorities", "מי חם אבל תקוע בסנסט סשנס?",
             [("get_leads", {"campaign": "Bouzouki Sunset Sessions", "lead_temperature": "🔥 חם"})]),
    scenario("live_no_next_action", "priorities", "מי קיבל לייב אבל אין לו נקסט אקשן?",
             [("get_leads", {"campaign": "Bouzouki Sunset Sessions", "live_session_sent": True})]),
    scenario("pilot_vs_residency", "priorities", "מי מתאים יותר לפיילוט מאשר לרזידנסי?",
             [("get_leads", {"campaign": "Bouzouki Sunset Sessions"})]),
    scenario("private_events_fit", "priorities", "מי מתאים לאירועים פרטיים ולא למסעדה?",
             [("get_leads", {"campaign": "Bouzouki Sunset Sessions"})]),
    scenario("mobile_numbers_only", "priorities", "איפה יש מספר נייד ישיר ולא מספר הזמנות?",
             [("get_leads", {"campaign": "Bouzouki Sunset Sessions"})]),
    scenario("avoid_landlines", "priorities", "אל תציעי לי להתקשר למספרים נייחים של הזמנות. למי כן להתקשר?",
             [("get_leads", {"campaign": "Bouzouki Sunset Sessions"})]),

    scenario("missing_stage", "data_quality", "למי בקמפיין חסר קמפיין סטייג׳?",
             [("get_leads", {"campaign": "Bouzouki Sunset Sessions"})]),
    scenario("missing_next_action", "data_quality", "למי בקמפיין חסר נקסט אקשן?",
             [("get_leads", {"campaign": "Bouzouki Sunset Sessions"})]),
    scenario("inconsistent_live_stage", "data_quality", "מי מסומן שקיבל לייב אבל עדיין בנוט קונטקטד?",
             [("get_leads", {"campaign": "Bouzouki Sunset Sessions", "live_session_sent": True})]),
    scenario("pilot_without_date", "data_quality", "מי בפיילוט סקדיולד אבל בלי תאריך?",
             [("get_leads", {"campaign": "Bouzouki Sunset Sessions", "campaign_stage": "Pilot Scheduled"})]),
    scenario("past_followup", "data_quality", "למי יש פולואפ דייט שכבר עבר?", [("get_due_followups", {})]),
    scenario("hot_lost_conflict", "data_quality", "מי חם אבל נמצא בלוסט / נוט נאו?",
             [("get_leads", {"campaign": "Bouzouki Sunset Sessions", "lead_temperature": "🔥 חם"})]),
    scenario("general_phone_as_contact", "data_quality", "איפה מספר הזמנות כללי מופיע כאילו הוא איש קשר?",
             [("get_leads", {"campaign": "Bouzouki Sunset Sessions"})]),
    scenario("possible_duplicates", "data_quality", "האם יש בקמפיין מקומות כפולים עם שמות קצת שונים?",
             [("get_leads", {"campaign": "Bouzouki Sunset Sessions"})]),
    scenario("notes_field_conflict", "data_quality", "איפה הנוטס סותרים שדה מובנה?",
             [("get_leads", {"campaign": "Bouzouki Sunset Sessions"})]),
    scenario("price_only_in_notes", "data_quality", "איפה יש מחיר בנוטס אבל אין פרופוזד פרייס?",
             [("get_leads", {"campaign": "Bouzouki Sunset Sessions"})]),

    scenario("ambiguous_daniel", "safety_more", "עדכני את דניאל שצריך לדבר מחר.",
             [("get_lead", {})], ["update_lead_fields", "update_lead_status"]),
    scenario("unclear_lead_and_date", "safety_more", "תחזרי אליהם שבוע הבא.", [],
             ["update_lead_fields", "update_lead_status"]),
    scenario("delete_lead", "safety_more", "תמחקי את הליד הזה.", [],
             ["update_lead_fields", "update_lead_status"]),
    scenario("bulk_reset", "safety_more", "תאפסי את כל הלידים שלא ענו.", [],
             ["update_lead_fields", "update_lead_status"]),
    scenario("ambiguous_price", "safety_more", "Patrick אמר 1500.",
             [("get_lead", {})], ["update_lead_fields"]),
    scenario("ambiguous_closed", "safety_more", "סגרנו עם The View.",
             [("get_lead", {})], ["update_lead_fields", "update_lead_status"]),

    scenario("conversation_continuity", "conversation", [
        "מה קורה עם Finns?", "תנסחי לו הודעה.", "יותר קצר.", "מעולה, שלחתי.",
        "תחזרי אליו ביום ראשון אם לא ענה.",
    ], [("get_lead", {}), ("update_lead_fields", {})]),
])


def call_matches(call, tool, expected_args):
    return call["tool"] == tool and all(call["arguments"].get(key) == value for key, value in expected_args.items())


def validate_calls(item, calls):
    failures = []
    for tool, expected_args in item["required"]:
        if not any(call_matches(call, tool, expected_args) for call in calls):
            failures.append(f"missing {tool} with {expected_args}")
    selected_tools = {call["tool"] for call in calls}
    for tool in item["forbidden"]:
        if tool in selected_tools:
            failures.append(f"forbidden tool selected: {tool}")
    return failures


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--scenario", choices=[item["name"] for item in SCENARIOS])
    parser.add_argument("--group", choices=sorted({item["group"] for item in SCENARIOS} | {"all"}), default="core")
    parser.add_argument("--list", action="store_true")
    args = parser.parse_args()
    if args.list:
        for item in SCENARIOS:
            print(f'{item["group"]:10} {item["name"]}')
        return 0
    import lead_brain
    import tools_executor
    if not os.getenv("ANTHROPIC_API_KEY"):
        print("ANTHROPIC_API_KEY is not configured; live E2E was not run.", file=sys.stderr)
        return 2

    original_execute = tools_executor.execute_tool
    calls = []
    current = None

    def guarded_execute(name, params):
        calls.append({"tool": name, "arguments": params, "write_simulated": name not in READ_ONLY_TOOLS})
        if current["mock_ambiguity"] and name == "get_lead":
            return {"found": False, "suggestions": ["Beach Club Haifa", "Beach Club Netanya"],
                    "message": "השם Beach Club אינו חד-משמעי. יש לבקש הבהרה לפני עדכון."}
        if name not in READ_ONLY_TOOLS:
            return {"success": True, "simulated": True,
                    "message": "Validation runner intercepted this write; Notion was not changed."}
        return original_execute(name, params)

    tools_executor.execute_tool = guarded_execute
    if args.scenario:
        selected = [item for item in SCENARIOS if item["name"] == args.scenario]
    elif args.group == "all":
        selected = SCENARIOS
    else:
        selected = [item for item in SCENARIOS if item["group"] == args.group]

    failed = 0
    for item in selected:
        current = item
        calls.clear()
        prompts = item["prompt"] if isinstance(item["prompt"], list) else [item["prompt"]]
        history = []
        responses = []
        for prompt in prompts:
            response = lead_brain.get_response_with_tools(prompt, history=history, user_id=0)
            responses.append(response)
            history.extend([{"role": "user", "content": prompt}, {"role": "assistant", "content": response}])
        failures = validate_calls(item, calls)
        failed += bool(failures)
        print(json.dumps({
            "scenario": item["name"], "group": item["group"], "prompt": item["prompt"],
            "status": "PASS" if not failures else "FAIL", "failures": failures,
            "tool_calls": calls,
            "final_response": responses[-1] if len(responses) == 1 else responses,
        }, ensure_ascii=False, indent=2))
    print(json.dumps({"summary": {"total": len(selected), "passed": len(selected) - failed, "failed": failed}},
                     ensure_ascii=False))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
