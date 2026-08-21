"""
tools_executor.py — dispatch table for Sivan's CRM tools.
Phase 1: 8 core lead management tools.
"""

import logging

logger = logging.getLogger(__name__)


def _not_found_response(name: str, suggestions: list) -> dict:
    if suggestions:
        opts = " | ".join(suggestions)
        return {
            "found": False,
            "suggestions": suggestions,
            "message": f"לא מצאתי ליד בשם '{name}'. אולי התכוונת ל: {opts}?",
        }
    return {
        "found": False,
        "suggestions": [],
        "message": f"לא מצאתי ליד בשם '{name}'. בדקי את השם ונסי שוב.",
    }


def execute_tool(name: str, params: dict) -> dict:
    """Dispatch a tool call by name. Returns result dict for Claude."""
    from notion_leads import (
        create_lead,
        get_leads,
        get_lead_by_name,
        get_task_suggestions,
        update_lead_status,
        update_lead_fields,
        add_lead_note,
        get_pipeline_summary,
        get_due_followups,
    )

    try:
        match name:

            case "add_lead":
                page_id = create_lead(
                    name=params["name"],
                    event_type=params["event_type"],
                    event_date=params.get("event_date"),
                    performance_style=params.get("performance_style", []),
                    music_style=params.get("music_style", []),
                    budget=params.get("budget"),
                    contact_name=params.get("contact_name"),
                    contact_phone=params.get("contact_phone"),
                    location=params.get("location"),
                    source=params.get("source"),
                    notes=params.get("notes"),
                    campaign=params.get("campaign"),
                    campaign_stage=params.get("campaign_stage"),
                    campaign_stage_empty=params.get("campaign_stage_empty", False),
                    next_action=params.get("next_action"),
                    live_session_sent=params.get("live_session_sent"),
                )
                return {
                    "success": True,
                    "lead_id": page_id,
                    "message": f"ליד נוצר: {params['name']}",
                }

            case "get_leads":
                leads = get_leads(
                    status=params.get("status"),
                    event_type=params.get("event_type"),
                    from_date=params.get("from_date"),
                    to_date=params.get("to_date"),
                    campaign=params.get("campaign"),
                    campaign_stage=params.get("campaign_stage"),
                    lead_temperature=params.get("lead_temperature"),
                    live_session_sent=params.get("live_session_sent"),
                    stalled_after_live_session=params.get("stalled_after_live_session", False),
                    untouched=params.get("untouched", False),
                    next_action_present=params.get("next_action_present", False),
                    next_action_empty=params.get("next_action_empty", False),
                    next_action_contains=params.get("next_action_contains"),
                    follow_up_date_empty=params.get("follow_up_date_empty", False),
                    last_communication_before=params.get("last_communication_before"),
                    last_communication_empty_or_before=params.get("last_communication_empty_or_before"),
                    limit=params.get("limit", 100),
                )
                return {"leads": leads, "count": len(leads)}

            case "get_lead":
                lead_name = params["name"]
                lead = get_lead_by_name(lead_name)
                if lead:
                    return {"found": True, "lead": lead}
                suggestions = get_task_suggestions(lead_name)
                return _not_found_response(lead_name, suggestions)

            case "update_lead_status":
                lead_name = params["name"]
                lead = get_lead_by_name(lead_name)
                if not lead:
                    suggestions = get_task_suggestions(lead_name)
                    return _not_found_response(lead_name, suggestions)
                update_lead_status(lead["id"], params["new_status"])
                return {
                    "success": True,
                    "message": f"עודכן: {lead['name']} → {params['new_status']}",
                }

            case "update_lead_fields":
                lead_name = params["name"]
                lead = get_lead_by_name(lead_name)
                if not lead:
                    suggestions = get_task_suggestions(lead_name)
                    return _not_found_response(lead_name, suggestions)
                update_lead_fields(
                    page_id=lead["id"],
                    proposed_price=params.get("proposed_price"),
                    final_price=params.get("final_price"),
                    budget=params.get("budget"),
                    event_date=params.get("event_date"),
                    follow_up_date=params.get("follow_up_date"),
                    last_communication=params.get("last_communication"),
                    location=params.get("location"),
                    contact_name=params.get("contact_name"),
                    contact_phone=params.get("contact_phone"),
                    performance_style=params.get("performance_style"),
                    music_style=params.get("music_style"),
                    lead_temperature=params.get("lead_temperature"),
                    campaign=params.get("campaign"),
                    campaign_stage=params.get("campaign_stage"),
                    next_action=params.get("next_action"),
                    live_session_sent=params.get("live_session_sent"),
                    notes=params.get("notes"),
                )
                return {
                    "success": True,
                    "message": f"עודכן: {lead['name']}",
                }

            case "add_lead_note":
                lead_name = params["name"]
                lead = get_lead_by_name(lead_name)
                if not lead:
                    suggestions = get_task_suggestions(lead_name)
                    return _not_found_response(lead_name, suggestions)
                add_lead_note(lead["id"], params["note"])
                return {
                    "success": True,
                    "message": f"הערה נוספה ל-{lead['name']}",
                }

            case "get_pipeline_summary":
                summary = get_pipeline_summary(campaign=params.get("campaign"))
                return {"summary": summary}

            case "get_due_followups":
                leads = get_due_followups(
                    days_ahead=params.get("days_ahead", 3),
                    campaign=params.get("campaign"),
                    overdue_only=params.get("overdue_only", False),
                )
                return {"leads": leads, "count": len(leads)}

            case "get_project_resource":
                from campaign_resources import get_project_resource
                return get_project_resource(
                    resource=params.get("resource", "all"),
                    campaign=params.get("campaign", "Bouzouki Sunset Sessions"),
                )

            case "log_music_event":
                from notion_leads import create_music_event
                page_id = create_music_event(
                    name=params["name"],
                    event_date=params["event_date"],
                    event_type=params["event_type"],
                    performance_style=params.get("performance_style", []),
                    music_style=params.get("music_style", []),
                    location=params.get("location"),
                    client=params.get("client"),
                    revenue=params.get("revenue"),
                    deposit_paid=params.get("deposit_paid"),
                    contract_signed=params.get("contract_signed"),
                    final_payment_received=params.get("final_payment_received"),
                    notes=params.get("notes"),
                    lead_name=params.get("lead_name"),
                )
                return {"success": True, "event_id": page_id, "message": f"אירוע נרשם: {params['name']}"}

            case "update_music_event_payment":
                from notion_leads import get_music_event_by_name, update_music_event
                event_name = params["name"]
                event = get_music_event_by_name(event_name)
                if not event:
                    return {"error": f"לא נמצא אירוע בשם '{event_name}'"}
                update_music_event(
                    event["id"],
                    deposit_paid=params.get("deposit_paid"),
                    contract_signed=params.get("contract_signed"),
                    final_payment_received=params.get("final_payment_received"),
                )
                return {"success": True, "message": f"תשלום עודכן: {event['name']}"}

            case "log_conversation_entry":
                from notion_leads import log_conversation_entry
                lead_name = params["lead_name"]
                lead = get_lead_by_name(lead_name)
                if not lead:
                    suggestions = get_task_suggestions(lead_name)
                    return _not_found_response(lead_name, suggestions)
                entry_id = log_conversation_entry(
                    lead_id=lead["id"],
                    direction=params["direction"],
                    platform=params["platform"],
                    content=params["content"],
                    message_sent=params.get("message_sent"),
                    current_stage=lead.get("status"),
                )
                return {
                    "success": True,
                    "entry_id": entry_id,
                    "message": f"שיחה נרשמה עבור {lead['name']}",
                }

            case "update_followup":
                from shimshon_bridge import find_shimshon_task, cancel_shimshon_task, update_shimshon_task_date
                from notion_leads import clear_follow_up_date
                lead_name = params["lead_name"]
                lead = get_lead_by_name(lead_name)
                if not lead:
                    suggestions = get_task_suggestions(lead_name)
                    return _not_found_response(lead_name, suggestions)
                task_id = find_shimshon_task(lead_name)
                action = params["action"]
                if action == "cancel":
                    if task_id:
                        cancel_shimshon_task(task_id)
                    clear_follow_up_date(lead["id"])
                    return {
                        "success": True,
                        "message": f"פולואפ ל-{lead['name']} בוטל. Follow Up Date נמחק.",
                    }
                elif action == "update_date":
                    new_date = params.get("new_date")
                    if not new_date:
                        return {"error": "new_date נדרש עבור action='update_date'"}
                    if task_id:
                        update_shimshon_task_date(task_id, new_date)
                    update_lead_fields(lead["id"], follow_up_date=new_date)
                    return {
                        "success": True,
                        "message": f"פולואפ ל-{lead['name']} עודכן ל-{new_date}.",
                    }
                return {"error": f"action לא מוכר: {action}"}

            case "send_followup_to_shimshon":
                from shimshon_bridge import send_task_to_shimshon
                from notion_leads import _today_iso
                lead_name = params["lead_name"]
                lead = get_lead_by_name(lead_name)
                if not lead:
                    suggestions = get_task_suggestions(lead_name)
                    return _not_found_response(lead_name, suggestions)
                task_id = send_task_to_shimshon(
                    description=params["task_description"],
                    scheduled_date=params.get("scheduled_date"),
                    due_date=params.get("due_date"),
                    notes=params.get("task_notes"),
                )
                if params.get("scheduled_date"):
                    update_lead_fields(
                        lead["id"],
                        follow_up_date=params["scheduled_date"],
                        last_communication=_today_iso(),
                    )
                return {
                    "success": True,
                    "task_id": task_id,
                    "message": f"משימה נשלחה לשמשון עבור {lead['name']}",
                }

            case "close_lead_won":
                from shimshon_bridge import send_task_to_shimshon
                from notion_leads import create_music_event, _today_iso
                from datetime import datetime as _dt, timedelta as _td

                lead_name = params["lead_name"]
                lead = get_lead_by_name(lead_name)
                if not lead:
                    suggestions = get_task_suggestions(lead_name)
                    return _not_found_response(lead_name, suggestions)

                event_date = params.get("event_date") or lead.get("event_date") or ""
                event_time = params.get("event_time", "")
                location = params.get("location") or lead.get("location") or ""
                final_price = params.get("final_price")

                # 1. Close lead
                update_lead_status(lead["id"], "סגור — זכינו ✅")
                update_lead_fields(
                    lead["id"],
                    final_price=final_price,
                    location=location if location else None,
                    last_communication=_today_iso(),
                )

                # 2. הוסף ביומן דרך שמשון
                event_type_str = lead.get("event_type") or "אירוע"
                calendar_desc = f"הוסף ליומן: {event_type_str} — {lead_name} | {event_date} {event_time or ''} | {location or ''}".strip()
                send_task_to_shimshon(
                    description=calendar_desc,
                    scheduled_date=event_date,
                    due_date=None,
                    project="עדן בוזוקי",
                )

                # 3. Create Music Event
                event_name = f"{lead.get('event_type') or 'אירוע'} — {lead_name}"
                create_music_event(
                    name=event_name,
                    event_date=event_date,
                    event_type=lead.get("event_type") or "אחר",
                    performance_style=lead.get("performance_style") or [],
                    music_style=lead.get("music_style") or [],
                    location=location,
                    client=lead_name,
                    deposit_paid="כן",
                    event_status="מאושר 📅",
                    lead_name=lead_name,
                )

                # Calculate scheduled/due dates for shimshon tasks
                today = _dt.now().date()
                event_dt = _dt.strptime(event_date, "%Y-%m-%d").date()
                days_until = (event_dt - today).days
                due = (event_dt - _td(days=7)).strftime("%Y-%m-%d")
                if days_until <= 30:
                    scheduled = today.strftime("%Y-%m-%d")
                else:
                    scheduled = (event_dt - _td(days=30)).strftime("%Y-%m-%d")

                # 4. Task: DJ coordination
                send_task_to_shimshon(
                    description=f"תיאום מוזיקה עם דיג'יי — אירוע של {lead_name}",
                    scheduled_date=scheduled,
                    due_date=due,
                    project="עדן בוזוקי",
                )

                # 5. Task: Sound check
                send_task_to_shimshon(
                    description=f"תיאום ציוד סאונד עם מנהל/מפיק — אירוע של {lead_name}",
                    scheduled_date=scheduled,
                    due_date=due,
                    project="עדן בוזוקי",
                )

                # 6. Task: Payment reminder (due only, no scheduled)
                send_task_to_shimshon(
                    description=f"תזכורת תשלום ל{lead_name}",
                    due_date=due,
                    project="עדן בוזוקי",
                )

                loc_str = f" | {location}" if location else ""
                time_str = f" {event_time}" if event_time else ""
                return {
                    "success": True,
                    "message": (
                        f"עסקה נסגרה ✅ | {lead_name} | {event_date}{time_str}{loc_str}\n"
                        f"✅ Music Event נוצר | 3 משימות נשלחו לשמשון (DJ, סאונד, תשלום)"
                    ),
                }

            case "draft_customer_message":
                from notion_leads import get_lead_context_for_message
                context = get_lead_context_for_message(params["lead_name"])
                if not context.get("found"):
                    from notion_leads import get_task_suggestions
                    suggestions = get_task_suggestions(params["lead_name"])
                    return _not_found_response(params["lead_name"], suggestions)
                return {
                    "lead_context": context,
                    "message_type": params["message_type"],
                    "extra_context": params.get("context", ""),
                }

            case _:
                logger.warning("execute_tool: unknown tool '%s'", name)
                return {"error": f"כלי לא מוכר: '{name}'"}

    except Exception as e:
        logger.error("execute_tool '%s' failed: %s", name, e)
        return {"error": str(e)}
