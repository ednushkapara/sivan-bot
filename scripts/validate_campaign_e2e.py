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
             [("get_due_followups", {"campaign": "Bouzouki Sunset Sessions"})]),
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
        response = lead_brain.get_response_with_tools(item["prompt"], history=[], user_id=0)
        failures = validate_calls(item, calls)
        failed += bool(failures)
        print(json.dumps({
            "scenario": item["name"], "group": item["group"], "prompt": item["prompt"],
            "status": "PASS" if not failures else "FAIL", "failures": failures,
            "tool_calls": calls, "final_response": response,
        }, ensure_ascii=False, indent=2))
    print(json.dumps({"summary": {"total": len(selected), "passed": len(selected) - failed, "failed": failed}},
                     ensure_ascii=False))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
