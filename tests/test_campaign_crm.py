import unittest
import sys
import types
from datetime import datetime
from unittest.mock import Mock, patch

if "dotenv" not in sys.modules:
    dotenv = types.ModuleType("dotenv")
    dotenv.load_dotenv = lambda: None
    sys.modules["dotenv"] = dotenv

import campaign_resources
import notion_leads
import tools_executor
from tools_definition import TOOL_DEFINITIONS


def lead_page(page_id, name, *, campaign=None, stage=None, sent=False, notes="", contact_name=""):
    properties = {
        "Name": {"title": [{"plain_text": name}]},
        "Campaign": {"multi_select": [{"name": c} for c in (campaign or [])]},
        "Campaign Stage": {"select": {"name": stage} if stage else None},
        "Lead Temperature": {"select": None},
        "Next Action": {"rich_text": []},
        "Contact Name": {"rich_text": [{"plain_text": contact_name}] if contact_name else []},
        "Live Session Sent": {"checkbox": sent},
        "Notes": {"rich_text": [{"plain_text": notes}] if notes else []},
    }
    return {"id": page_id, "properties": properties}


class CampaignCrmTests(unittest.TestCase):
    def test_extracts_campaign_fields(self):
        lead = notion_leads._extract_lead(
            lead_page("1", "Camel / כאמל", campaign=["Bouzouki Sunset Sessions"], stage="Interested", sent=True)
        )
        self.assertEqual(lead["campaign"], ["Bouzouki Sunset Sessions"])
        self.assertEqual(lead["campaign_stage"], "Interested")
        self.assertTrue(lead["live_session_sent"])

    def test_campaign_query_paginates_and_does_not_truncate_at_twenty(self):
        notion = Mock()
        first = [lead_page(str(i), f"Lead {i}") for i in range(100)]
        second = [lead_page(str(i), f"Lead {i}") for i in range(100, 119)]
        notion.databases.query.side_effect = [
            {"results": first, "has_more": True, "next_cursor": "next"},
            {"results": second, "has_more": False},
        ]
        with patch.object(notion_leads, "_get_client", return_value=notion):
            result = notion_leads.get_leads(campaign="Bouzouki Sunset Sessions", limit=200)
        self.assertEqual(len(result), 119)
        first_call = notion.databases.query.call_args_list[0].kwargs
        self.assertEqual(first_call["filter"]["multi_select"]["contains"], "Bouzouki Sunset Sessions")
        self.assertEqual(notion.databases.query.call_args_list[1].kwargs["start_cursor"], "next")

    def test_stalled_query_uses_live_sent_stage(self):
        notion = Mock()
        notion.databases.query.return_value = {"results": [], "has_more": False}
        with patch.object(notion_leads, "_get_client", return_value=notion):
            notion_leads.get_leads(stalled_after_live_session=True)
        filters = notion.databases.query.call_args.kwargs["filter"]["and"]
        self.assertIn({"property": "Campaign Stage", "select": {"equals": "Live Session Sent"}}, filters)

    def test_update_preserves_notes_and_maps_campaign_fields(self):
        notion = Mock()
        notion.pages.retrieve.return_value = lead_page("1", "Patrick", notes="old history")
        with patch.object(notion_leads, "_get_client", return_value=notion):
            notion_leads.update_lead_fields(
                "1", campaign=["Bouzouki Sunset Sessions"], campaign_stage="Pilot Scheduled",
                next_action="Confirm pilot", live_session_sent=True, notes="pilot agreed",
            )
        props = notion.pages.update.call_args.kwargs["properties"]
        self.assertEqual(props["Campaign Stage"]["select"]["name"], "Pilot Scheduled")
        self.assertEqual(props["Campaign"]["multi_select"][0]["name"], "Bouzouki Sunset Sessions")
        note_text = props["Notes"]["rich_text"][0]["text"]["content"]
        self.assertIn("old history", note_text)
        self.assertIn("pilot agreed", note_text)

    def test_ambiguous_alias_is_not_updated(self):
        notion = Mock()
        notion.databases.query.return_value = {
            "results": [lead_page("1", "Beach Club Haifa"), lead_page("2", "Beach Club Netanya")],
            "has_more": False,
        }
        with patch.object(notion_leads, "_get_client", return_value=notion):
            self.assertIsNone(notion_leads.get_lead_by_name("Beach Club"))

    def test_the_view_resolves_case_insensitively_and_from_hebrew_alias(self):
        notion = Mock()
        notion.databases.query.return_value = {
            "results": [lead_page("view-1", "The View")], "has_more": False,
        }
        with patch.object(notion_leads, "_get_client", return_value=notion):
            self.assertEqual(notion_leads.get_lead_by_name("the view")["id"], "view-1")
            self.assertEqual(notion_leads.get_lead_by_name("דה וויו")["id"], "view-1")

    def test_unique_contact_and_michmoret_alias_resolve_to_venue(self):
        notion = Mock()
        notion.databases.query.return_value = {
            "results": [
                lead_page("mich-1", "Michmoret Beach", contact_name="Daniel"),
                lead_page("garden-1", "Garden Hotel", contact_name="Avi"),
            ],
            "has_more": False,
        }
        with patch.object(notion_leads, "_get_client", return_value=notion):
            self.assertEqual(notion_leads.get_lead_by_name("Daniel מכמורת")["id"], "mich-1")
            self.assertEqual(notion_leads.get_lead_by_name("Avi")["id"], "garden-1")

    def test_ambiguous_contact_name_does_not_resolve(self):
        notion = Mock()
        notion.databases.query.return_value = {
            "results": [
                lead_page("one", "Venue One", contact_name="Daniel"),
                lead_page("two", "Venue Two", contact_name="Daniel"),
            ],
            "has_more": False,
        }
        with patch.object(notion_leads, "_get_client", return_value=notion):
            self.assertIsNone(notion_leads.get_lead_by_name("Daniel"))

    def test_project_resources_are_verified(self):
        item = campaign_resources.get_project_resource("live_session")
        self.assertEqual(item["url"], "https://youtu.be/FdYGJBdvS1M?is=XxIEWVVVMEjsjjOT")
        self.assertIn("error", campaign_resources.get_project_resource(campaign="Unknown"))

    def test_tool_contract_exposes_campaign_operations(self):
        tools = {tool["name"]: tool for tool in TOOL_DEFINITIONS}
        get_props = tools["get_leads"]["input_schema"]["properties"]
        update_props = tools["update_lead_fields"]["input_schema"]["properties"]
        self.assertIn("campaign", get_props)
        self.assertIn("stalled_after_live_session", get_props)
        self.assertIn("untouched", get_props)
        self.assertIn("campaign_stage", update_props)
        self.assertIn("get_project_resource", tools)

    def test_followup_prompt_maps_to_campaign_query(self):
        with patch.object(notion_leads, "get_due_followups", return_value=[]) as query:
            result = tools_executor.execute_tool(
                "get_due_followups", {"campaign": "Bouzouki Sunset Sessions", "days_ahead": 3}
            )
        query.assert_called_once_with(
            days_ahead=3, campaign="Bouzouki Sunset Sessions", overdue_only=False
        )
        self.assertEqual(result, {"leads": [], "count": 0})

    def test_daily_query_filters_are_applied_at_database_level(self):
        notion = Mock()
        notion.databases.query.return_value = {"results": [], "has_more": False}
        with patch.object(notion_leads, "_get_client", return_value=notion):
            notion_leads.get_leads(
                campaign="Bouzouki Sunset Sessions",
                next_action_present=True,
                follow_up_date_empty=True,
                last_communication_before="2026-08-11",
            )
        filters = notion.databases.query.call_args.kwargs["filter"]["and"]
        self.assertIn({"property": "Next Action", "rich_text": {"is_not_empty": True}}, filters)
        self.assertIn({"property": "Follow Up Date", "date": {"is_empty": True}}, filters)
        self.assertIn(
            {"property": "Last Communication", "date": {"before": "2026-08-11"}}, filters
        )

    def test_overdue_followups_exclude_today(self):
        notion = Mock()
        notion.databases.query.return_value = {"results": [], "has_more": False}
        with patch.object(notion_leads, "_get_client", return_value=notion), \
             patch.object(notion_leads, "_now_israel", return_value=datetime(2026, 8, 18)):
            notion_leads.get_due_followups(overdue_only=True)
        filters = notion.databases.query.call_args.kwargs["filter"]["and"]
        self.assertIn({"property": "Follow Up Date", "date": {"before": "2026-08-18"}}, filters)

    def test_stale_communication_filter_includes_missing_dates(self):
        notion = Mock()
        notion.databases.query.return_value = {"results": [], "has_more": False}
        with patch.object(notion_leads, "_get_client", return_value=notion):
            notion_leads.get_leads(last_communication_empty_or_before="2026-08-13")
        filters = notion.databases.query.call_args.kwargs["filter"]["or"]
        self.assertIn(
            {"property": "Last Communication", "date": {"before": "2026-08-13"}}, filters
        )
        self.assertIn(
            {"property": "Last Communication", "date": {"is_empty": True}}, filters
        )

    def test_next_action_text_filter_is_applied_at_database_level(self):
        notion = Mock()
        notion.databases.query.return_value = {"results": [], "has_more": False}
        with patch.object(notion_leads, "_get_client", return_value=notion):
            notion_leads.get_leads(
                campaign="Bouzouki Sunset Sessions", next_action_contains="להמתין"
            )
        filters = notion.databases.query.call_args.kwargs["filter"]["and"]
        self.assertIn(
            {"property": "Next Action", "rich_text": {"contains": "להמתין"}}, filters
        )

    def test_missing_campaign_stage_filter_is_applied_at_database_level(self):
        notion = Mock()
        notion.databases.query.return_value = {"results": [], "has_more": False}
        with patch.object(notion_leads, "_get_client", return_value=notion):
            notion_leads.get_leads(
                campaign="Bouzouki Sunset Sessions", campaign_stage_empty=True
            )
        filters = notion.databases.query.call_args.kwargs["filter"]["and"]
        self.assertIn(
            {"property": "Campaign Stage", "select": {"is_empty": True}}, filters
        )

    def test_hot_and_stalled_prompts_map_to_filters(self):
        with patch.object(notion_leads, "get_leads", return_value=[]) as query:
            tools_executor.execute_tool("get_leads", {
                "campaign": "Bouzouki Sunset Sessions", "lead_temperature": "🔥 חם"
            })
            hot_args = query.call_args.kwargs
            tools_executor.execute_tool("get_leads", {
                "campaign": "Bouzouki Sunset Sessions", "stalled_after_live_session": True
            })
            stalled_args = query.call_args.kwargs
        self.assertEqual(hot_args["lead_temperature"], "🔥 חם")
        self.assertTrue(stalled_args["stalled_after_live_session"])

    def test_resource_tool_returns_dashboard(self):
        result = tools_executor.execute_tool("get_project_resource", {
            "resource": "dashboard", "campaign": "BSS"
        })
        self.assertEqual(result["url"], "https://app.notion.com/p/3b9759ba5d1081deba61c76400b3ebf4")

    def test_pilot_update_maps_fields_without_legacy_status(self):
        existing = {"id": "view-1", "name": "The View"}
        with patch.object(notion_leads, "get_lead_by_name", return_value=existing), \
             patch.object(notion_leads, "update_lead_fields") as update, \
             patch.object(notion_leads, "update_lead_status") as legacy_update:
            result = tools_executor.execute_tool("update_lead_fields", {
                "name": "Patrick / The View",
                "campaign_stage": "Pilot Scheduled",
                "event_date": "2026-09-08",
                "next_action": "Confirm pilot logistics",
                "last_communication": "2026-08-17",
                "notes": "Pilot agreed for September 8",
            })
        self.assertTrue(result["success"])
        self.assertEqual(update.call_args.kwargs["campaign_stage"], "Pilot Scheduled")
        self.assertEqual(update.call_args.kwargs["event_date"], "2026-09-08")
        self.assertEqual(update.call_args.kwargs["next_action"], "Confirm pilot logistics")
        self.assertNotIn("status", update.call_args.kwargs)
        legacy_update.assert_not_called()

    def test_ambiguous_lead_dispatch_never_writes(self):
        with patch.object(notion_leads, "get_lead_by_name", return_value=None), \
             patch.object(notion_leads, "get_task_suggestions", return_value=["Beach Club Haifa", "Beach Club Netanya"]), \
             patch.object(notion_leads, "update_lead_fields") as update:
            result = tools_executor.execute_tool("update_lead_fields", {
                "name": "Beach Club", "next_action": "Call"
            })
        self.assertFalse(result["found"])
        self.assertEqual(len(result["suggestions"]), 2)
        update.assert_not_called()

    def test_prompt_covers_campaign_aliases_and_ambiguous_dates(self):
        with open("lead_brain.py", encoding="utf-8") as prompt_file:
            prompt = prompt_file.read()
        for alias in ["BSS", "Sunset Sessions", "סנסט סשנס"]:
            self.assertIn(alias, prompt)
        self.assertIn('campaign="Bouzouki Sunset Sessions" ו-stalled_after_live_session=true', prompt)
        self.assertIn('"בשבוע הבא" אינו תאריך מדויק', prompt)

    def test_prompt_requires_followup_drafts_and_waiting_semantics(self):
        with open("lead_brain.py", encoding="utf-8") as prompt_file:
            prompt = prompt_file.read()
        self.assertIn("נוסח קצר ומוכן להעתקה", prompt)
        self.assertIn("מי מחכה לי ולא להפך", prompt)
        self.assertIn('next_action_contains="להמתין"', prompt)
        self.assertIn("רשימת ניקוי נתונים/בירור סטטוס", prompt)
        self.assertIn("העדיפי להציג את התאריך המדויק", prompt)
        self.assertIn("רצון בפיילוט ללא תאריך אינו Pilot Scheduled", prompt)
        self.assertIn("עיר או קטגוריה משותפת לבדן אינן כפילות", prompt)
        self.assertIn("החזירי טיוטה שימושית מיד", prompt)
        self.assertIn('name="The View"', prompt)
        self.assertIn('לעולם לא עם name="פטריק"', prompt)
        self.assertIn("עדכני Last Communication לתאריך היום", prompt)
        self.assertIn("ALAYA Poleg", prompt)
        self.assertIn('אל תמירי אותו ל"היום", "אתמול" או "מחר"', prompt)

    def test_schema_matches_live_campaign_stage_options(self):
        tools = {tool["name"]: tool for tool in TOOL_DEFINITIONS}
        options = tools["update_lead_fields"]["input_schema"]["properties"]["campaign_stage"]["enum"]
        self.assertIn("Pilot Proposed", options)
        self.assertIn("Pilot Scheduled", options)
        self.assertIn("Live Session Sent", options)
        self.assertIn("Residency Negotiation", options)
        self.assertIn("Lost / Not Now", options)

    def test_finns_history_read_returns_crm_context_without_invention(self):
        finns = {
            "id": "finns-1", "name": "Finns Bay", "contact_name": "Gal",
            "campaign": ["Bouzouki Sunset Sessions"], "campaign_stage": "Live Session Sent",
            "live_session_sent": True, "next_action": "Follow up with Gal",
            "notes": "Daniela said she would speak with Gal internally.",
        }
        with patch.object(notion_leads, "get_lead_by_name", return_value=finns):
            result = tools_executor.execute_tool("get_lead", {"name": "Finns Bay"})
        self.assertTrue(result["found"])
        self.assertEqual(result["lead"], finns)
        self.assertNotIn("Gal replied", str(result))

    def test_live_validation_runner_intercepts_writes(self):
        with open("scripts/validate_campaign_e2e.py", encoding="utf-8") as runner_file:
            runner = runner_file.read()
        self.assertIn('"write_simulated": name not in READ_ONLY_TOOLS', runner)
        self.assertIn("if name not in READ_ONLY_TOOLS:", runner)
        self.assertIn("Notion was not changed", runner)
        self.assertIn('parser.add_argument("--scenario"', runner)
        self.assertIn('parser.add_argument("--group"', runner)
        self.assertIn('"status": "PASS" if not failures else "FAIL"', runner)
        for group in ["core", "resources", "aliases", "reads", "writes", "safety"]:
            self.assertIn(f'"{group}"', runner)
        for scenario in [
            "campaign_overview", "lead_history", "pilot_update", "live_session_stalled",
            "hot_leads", "live_resource", "dashboard_resource", "ambiguous_date",
            "ambiguous_lead",
        ]:
            self.assertIn(scenario, runner)


if __name__ == "__main__":
    unittest.main()
