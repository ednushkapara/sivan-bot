"""Small, verified resource registry for campaign-aware CRM conversations."""

CAMPAIGN_NAME = "Bouzouki Sunset Sessions"

RESOURCES = {
    "live_session": {
        "title": "Bouzouki Sunset Sessions | Organic House × Live Bouzouki | Eden Bar Sever",
        "url": "https://youtu.be/FdYGJBdvS1M?is=XxIEWVVVMEjsjjOT",
    },
    "dashboard": {
        "title": "Bouzouki Sunset Sessions — Operating Dashboard",
        "url": "https://app.notion.com/p/3b9759ba5d1081deba61c76400b3ebf4",
    },
    "project_record": {
        "title": "Bouzouki Sunset Sessions — Project Record",
        "url": "https://app.notion.com/p/3b9759ba5d1081808295de495b92c6d5",
    },
}


def get_project_resource(resource: str = "all", campaign: str = CAMPAIGN_NAME) -> dict:
    aliases = {CAMPAIGN_NAME.lower(), "bss", "bouzouki sunset", "sunset sessions"}
    if campaign.strip().lower() not in aliases:
        return {"error": f"No verified resources are registered for campaign '{campaign}'."}
    if resource == "all":
        return {"campaign": CAMPAIGN_NAME, "resources": RESOURCES}
    item = RESOURCES.get(resource)
    if not item:
        return {"error": f"Unknown resource '{resource}'."}
    return {"campaign": CAMPAIGN_NAME, "resource": resource, **item}
