import unittest
import sys
import types
from unittest.mock import Mock, patch

if "dotenv" not in sys.modules:
    dotenv = types.ModuleType("dotenv")
    dotenv.load_dotenv = lambda: None
    sys.modules["dotenv"] = dotenv

import campaign_resources
import notion_leads
import tools_executor
from tools_definition import TOOL_DEFINITIONS


def lead_page(page_id, name, *, campaign=None, stage=None, sent=False, notes=""):
    properties = {
        "Name": {"title": [{"plain_text": name}]},
        "Campaign": {"multi_select": [{"name": c} for c in (campaign or [])]},
        "Campaign Stage": {"select": {"name": stage} if stage else None},
        "Lead Temperature": {"select": None},
        "Next Action": {"rich_text": []},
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
        query.assert_called_once_with(days_ahead=3, campaign="Bouzouki Sunset Sessions")
        self.assertEqual(result, {"leads": [], "count": 0})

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


if __name__ == "__main__":
    unittest.main()
