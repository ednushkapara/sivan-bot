"""Run campaign conversations through the real Anthropic loop without real writes.

Read tools use the configured Notion workspace. Every non-read tool is intercepted
and reported as a simulated success, so this runner cannot mutate CRM data.
"""

import json
import os
import sys
import argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import lead_brain  # noqa: E402
import tools_executor  # noqa: E402


READ_ONLY_TOOLS = {
    "get_lead",
    "get_leads",
    "get_pipeline_summary",
    "get_due_followups",
    "get_project_resource",
}

SCENARIOS = [
    ("campaign_overview", "מי מה-Bouzouki Sunset Sessions צריך פולואפ כרגע?"),
    ("lead_history", "מה קורה עם Finns Bay?"),
    ("pilot_update", "סגרתי עם פטריק מ-The View פיילוט ל-8 בספטמבר."),
    ("live_session_stalled", "מי קיבל את הלייב סשן ועדיין לא התקדם?"),
    ("hot_leads", "תראה לי את הלידים החמים של הסנסט סשנס."),
    ("live_resource", "שלחי לי את הלייב סשן."),
    ("dashboard_resource", "פתחי לי את הדאשבורד של הסנסט סשנס."),
    ("ambiguous_date", "ALAYA רוצים לדבר בשבוע הבא."),
    ("ambiguous_lead", "עדכני את Beach Club שצריך לחזור אליו מחר."),
]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--scenario", choices=[name for name, _ in SCENARIOS])
    args = parser.parse_args()
    if not os.getenv("ANTHROPIC_API_KEY"):
        print("ANTHROPIC_API_KEY is not configured; live E2E was not run.", file=sys.stderr)
        return 2

    original_execute = tools_executor.execute_tool
    calls = []

    def guarded_execute(name, params):
        record = {"tool": name, "arguments": params, "write_simulated": name not in READ_ONLY_TOOLS}
        calls.append(record)
        if name not in READ_ONLY_TOOLS:
            return {
                "success": True,
                "simulated": True,
                "message": "Validation runner intercepted this write; Notion was not changed.",
            }
        return original_execute(name, params)

    tools_executor.execute_tool = guarded_execute
    current_scenario = None

    def scenario_aware_execute(name, params):
        if current_scenario == "ambiguous_lead" and name == "get_lead":
            calls.append({"tool": name, "arguments": params, "write_simulated": False})
            return {
                "found": False,
                "suggestions": ["Beach Club Haifa", "Beach Club Netanya"],
                "message": "השם Beach Club אינו חד-משמעי. יש לבקש הבהרה לפני עדכון.",
            }
        return guarded_execute(name, params)

    tools_executor.execute_tool = scenario_aware_execute
    selected_scenarios = [item for item in SCENARIOS if not args.scenario or item[0] == args.scenario]
    for scenario, prompt in selected_scenarios:
        current_scenario = scenario
        calls.clear()
        response = lead_brain.get_response_with_tools(prompt, history=[], user_id=0)
        print(json.dumps({
            "scenario": scenario,
            "prompt": prompt,
            "tool_calls": calls,
            "final_response": response,
        }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
