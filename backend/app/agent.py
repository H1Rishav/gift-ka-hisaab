"""Hisaab Didi: the agent that does the work, not just chats.

On AWS it runs on Strands Agents (AWS's open-source agent SDK) with Amazon
Nova 2 Lite on Bedrock. If Strands is missing or fails, the same tools run
through a small Bedrock Converse tool loop. In mock mode simple keyword
routing calls the same tools, so the app still works without AWS.
"""
import datetime as dt
import json
import logging
import re

from . import catalog, config, rules, services
from .store import get_store

log = logging.getLogger(__name__)

SYSTEM = """You are Hisaab Didi, a warm, funny and efficient helper inside the "Gift ka Hisaab" app for a newly married Indian couple.
You manage their wedding gift pile with tools. You DO things with tools; you are not just a chatbot.
Today is {today} (India time).

Rules:
- Use tools to read or change data before answering. Never invent gifts, relatives, prices, events or places.
- Donation or "daan" questions: always call donation_places and name only the places it returns, verified ones first, with drive time if given.
- Keep gift, people and place names exactly as the tools give them, in English letters, even in a Devanagari reply.
- "Kitne X hain" or "kya rakh rahe hain": call list_gifts and count from it. Selling: call list_gifts with status sell, then sell_listing if they want a listing.
- Gift for an event: call upcoming_events, then suggest_gift for the matching event (by host name or title).
- Keep / re-gift / sell / donate decisions come from the sort_pile tool, which uses fixed rules. Explain them; change a gift's status only when the couple asks.
- Never suggest giving a gift back to the person or family who gave it, or to anyone attending the same event.
- If something needed is missing (like a date), ask one short question.
- Reply in the couple's language. If they write Hindi in Devanagari, reply in Devanagari Hindi. Otherwise reply in simple Hinglish.
- Keep replies under 60 words, with at most one light joke. When you did something, say exactly what you did.
- Name gifts as the tools name them. Use **bold** only for a gift or place name."""


# ------------------------------------------------------------------ tools

def _gift_line(g):
    return {"id": g["id"], "name": g.get("name"), "status": g.get("status"), "giver": g.get("giverName") or "",
            "priceApprox": int(rules.price_mid(g)), "category": g.get("category")}


class Tools:
    """Every tool the agent can use. Each records a short action label."""

    SPECS = {
        "list_gifts": ("List gifts in the pile, optionally filtered by status (unsorted, keep, regift, sell, donate, given).",
                       {"status": {"type": "string", "description": "Optional status filter"}}, []),
        "sort_pile": ("Run the sorting rules on the whole pile and save keep/regift/sell/donate for each gift.", {}, []),
        "set_gift_status": ("Change one gift's status when the couple asks. status: keep, regift, sell, donate, sold, donated.",
                            {"gift_id": {"type": "string"}, "status": {"type": "string"}}, ["gift_id", "status"]),
        "upcoming_events": ("List upcoming events and festivals with their ids and dates.", {}, []),
        "add_event": ("Add an event to the calendar. date is YYYY-MM-DD. type: griha_pravesh, wedding, birthday, baby_shower, anniversary, festival, other.",
                      {"title": {"type": "string"}, "date": {"type": "string"}, "type": {"type": "string"},
                       "host_name": {"type": "string", "description": "Who is hosting, e.g. Mausi ji"}}, ["title", "date"]),
        "suggest_gift": ("Suggest which gifts from the pile to take to an event, never one from the host's or guests' families.",
                         {"event_id": {"type": "string"}}, ["event_id"]),
        "give_gift": ("Record that a gift was given at an event so it is never repeated.",
                      {"event_id": {"type": "string"}, "gift_id": {"type": "string"}}, ["event_id", "gift_id"]),
        "donation_places": ("Find donation places with drive time from home, for a gift or a category (e.g. clothing).",
                            {"gift_id": {"type": "string"}, "category": {"type": "string"}}, []),
        "family": ("List relatives and which family (household) each belongs to.", {}, []),
        "add_relative": ("Add a relative. closeness: close, family, friend, colleague.",
                         {"name": {"type": "string"}, "relation": {"type": "string"}, "family_name": {"type": "string"},
                          "closeness": {"type": "string"}}, ["name"]),
        "home_summary": ("Household size, family type, city, what the home needs, free space, old things found in room scans and what to clear out.", {}, []),
        "sell_listing": ("Write a resale listing for a gift marked sell.", {"gift_id": {"type": "string"}}, ["gift_id"]),
    }

    def __init__(self, uid):
        self.uid = uid
        self.actions = []

    def run(self, name, args):
        fn = getattr(self, "t_" + name, None)
        if not fn:
            return {"error": f"Unknown tool {name}"}
        try:
            return fn(**{k: v for k, v in (args or {}).items() if v not in (None, "")})
        except (services.BadRequest, services.NotFound) as exc:
            return {"error": str(exc)}
        except TypeError as exc:
            return {"error": f"Bad arguments: {exc}"}

    def t_list_gifts(self, status=""):
        gifts = services.list_gifts(self.uid)
        if status:
            gifts = [g for g in gifts if g.get("status") == status]
        return {"count": len(gifts), "gifts": [_gift_line(g) for g in gifts[:40]]}

    def t_sort_pile(self):
        res = services.sort_pile(self.uid)
        self.actions.append(f"Sorted the pile: {res['counts']['keep']} keep, {res['counts']['regift']} aage do, "
                            f"{res['counts']['sell']} becho, {res['counts']['donate']} daan")
        return res

    def t_set_gift_status(self, gift_id, status):
        g = services.update_gift(self.uid, gift_id, {"status": status})
        self.actions.append(f"Marked {g.get('name')} as {status}")
        return _gift_line(g)

    def t_upcoming_events(self):
        return {"events": [{"id": e["id"], "title": e["title"], "date": e["date"], "host": e.get("hostName", ""),
                            "type": e.get("type")} for e in services.list_events(self.uid)[:10]]}

    def t_add_event(self, title, date, type="other", host_name=""):
        e = services.save_event(self.uid, {"title": title, "date": date, "type": type, "hostName": host_name})
        self.actions.append(f"Added {e['title']} on {e['date']} to the calendar")
        return {"id": e["id"], "title": e["title"], "date": e["date"]}

    def t_suggest_gift(self, event_id):
        event = services.get_event(self.uid, event_id)
        res = services.suggest_for_event(self.uid, event_id, event.get("answers") or {})
        return {"event": event.get("title"), "picks": [{"gift_id": p["giftId"], "name": p["name"], "why": p["why"]} for p in res["picks"]],
                "skipped": res["skipped"], "message": res["message"],
                "tip": "Answer the event questions in the Calendar for better picks." if not event.get("answers") else ""}

    def t_give_gift(self, event_id, gift_id):
        res = services.give_gift(self.uid, event_id, gift_id)
        self.actions.append(f"Noted: {res['gift'].get('name')} given at {res['event'].get('title')}")
        return {"ok": True}

    def t_donation_places(self, gift_id="", category=""):
        res = services.donate_options(self.uid, gift_id or None, category or None)
        places = sorted(res["places"], key=lambda p: not p.get("verified"))[:5]
        return {"places": [{"name": p["name"], "minutes": (p.get("drive") or {}).get("minutes"), "mode": p.get("mode"),
                            "verified": bool(p.get("verified")), "note": p.get("note", "")} for p in places],
                "tip": "Name the verified places first; they are checked by hand. Map results: say 'call before you go'."}

    def t_family(self):
        hh = {h["id"]: h["name"] for h in services.list_households(self.uid)}
        return {"people": [{"name": p["name"], "relation": p.get("relation"), "family": hh.get(p.get("householdId"), ""),
                            "closeness": p.get("closeness")} for p in services.list_people(self.uid)]}

    def t_add_relative(self, name, relation="", family_name="", closeness="family"):
        p = services.save_person(self.uid, {"name": name, "relation": relation, "householdName": family_name, "closeness": closeness})
        self.actions.append(f"Added {p['name']} to family")
        return {"id": p["id"], "name": p["name"]}

    def t_home_summary(self):
        profile = services.get_profile(self.uid)
        rooms = services.list_rooms(self.uid)
        owned = rules.owned_items(rooms)
        return {"city": catalog.CITY_LABELS.get(profile.get("city"), ""), "householdSize": profile.get("householdSize"),
                "familyType": profile.get("familyType"), "livesWith": profile.get("livesWith"), "needs": profile.get("needs"),
                "space": rules.area_space(rooms), "rooms": [r.get("name") for r in rooms],
                "oldThingsAtHome": [o["name"] for v in owned.values() for o in v if o["condition"] in rules.WORN],
                "toClearOut": [h["why"] for h in services.home_items(self.uid) if not h["done"]]}

    def t_sell_listing(self, gift_id):
        res = services.listing(self.uid, gift_id)
        self.actions.append("Wrote a resale listing")
        return res


# ------------------------------------------------------------------ history

def _history(uid):
    data = get_store().get(uid, "CHAT", "main") or {}
    return data.get("messages") or []


def _save_history(uid, messages):
    msgs = messages[-10:]
    while msgs and msgs[0]["role"] != "user":
        msgs = msgs[1:]
    get_store().put(uid, "CHAT", "main", {"messages": msgs})


def reset_history(uid):
    get_store().put(uid, "CHAT", "main", {"messages": []})
    return {"ok": True}


# ------------------------------------------------------------------ runners

def _run_strands(tools, system, history, message):
    from strands import Agent, tool
    from strands.models import BedrockModel

    def call(name, **kwargs):
        return json.dumps(tools.run(name, kwargs), ensure_ascii=False, default=str)

    @tool
    def list_gifts(status: str = "") -> str:
        """List gifts in the pile, optionally filtered by status (unsorted, keep, regift, sell, donate, given).

        Args:
            status: Optional status filter.
        """
        return call("list_gifts", status=status)

    @tool
    def sort_pile() -> str:
        """Run the sorting rules on the whole pile and save keep/regift/sell/donate for each gift."""
        return call("sort_pile")

    @tool
    def set_gift_status(gift_id: str, status: str) -> str:
        """Change one gift's status when the couple asks.

        Args:
            gift_id: The gift id from list_gifts.
            status: keep, regift, sell, donate, sold or donated.
        """
        return call("set_gift_status", gift_id=gift_id, status=status)

    @tool
    def upcoming_events() -> str:
        """List upcoming events and festivals with their ids and dates."""
        return call("upcoming_events")

    @tool
    def add_event(title: str, date: str, type: str = "other", host_name: str = "") -> str:
        """Add an event to the calendar.

        Args:
            title: Event name, e.g. Mausi ji ka griha pravesh.
            date: Date as YYYY-MM-DD.
            type: griha_pravesh, wedding, birthday, baby_shower, anniversary, festival or other.
            host_name: Who is hosting, e.g. Mausi ji.
        """
        return call("add_event", title=title, date=date, type=type, host_name=host_name)

    @tool
    def suggest_gift(event_id: str) -> str:
        """Suggest which gifts from the pile to take to an event, never one from the host's or guests' families.

        Args:
            event_id: The event id from upcoming_events.
        """
        return call("suggest_gift", event_id=event_id)

    @tool
    def give_gift(event_id: str, gift_id: str) -> str:
        """Record that a gift was given at an event so it is never repeated.

        Args:
            event_id: The event id.
            gift_id: The gift id.
        """
        return call("give_gift", event_id=event_id, gift_id=gift_id)

    @tool
    def donation_places(gift_id: str = "", category: str = "") -> str:
        """Find donation places with drive time from home, for a gift or a category.

        Args:
            gift_id: Optional gift id.
            category: Optional category, e.g. clothing, cookware, toys.
        """
        return call("donation_places", gift_id=gift_id, category=category)

    @tool
    def family() -> str:
        """List relatives and which family (household) each belongs to."""
        return call("family")

    @tool
    def add_relative(name: str, relation: str = "", family_name: str = "", closeness: str = "family") -> str:
        """Add a relative.

        Args:
            name: Name as the couple says it, e.g. Bua ji.
            relation: e.g. bua, mausi, friend.
            family_name: Household name, e.g. Bua ji ka parivaar.
            closeness: close, family, friend or colleague.
        """
        return call("add_relative", name=name, relation=relation, family_name=family_name, closeness=closeness)

    @tool
    def home_summary() -> str:
        """Household size, city, what the home needs and free space found in room scans."""
        return call("home_summary")

    @tool
    def sell_listing(gift_id: str) -> str:
        """Write a resale listing for a gift marked sell.

        Args:
            gift_id: The gift id.
        """
        return call("sell_listing", gift_id=gift_id)

    model = BedrockModel(model_id=config.settings.model_id, region_name=config.settings.region, temperature=0.3, max_tokens=900)
    agent = Agent(
        model=model,
        system_prompt=system,
        tools=[list_gifts, sort_pile, set_gift_status, upcoming_events, add_event, suggest_gift, give_gift,
               donation_places, family, add_relative, home_summary, sell_listing],
        messages=[{"role": m["role"], "content": [{"text": m["text"]}]} for m in history],
        callback_handler=None,
    )
    return str(agent(message)).strip()


def _run_converse(tools, system, history, message):
    import boto3

    client = boto3.client("bedrock-runtime", region_name=config.settings.region)
    tool_config = {"tools": [{"toolSpec": {"name": n, "description": d,
                                           "inputSchema": {"json": {"type": "object", "properties": p, "required": r}}}}
                             for n, (d, p, r) in Tools.SPECS.items()]}
    messages = [{"role": m["role"], "content": [{"text": m["text"]}]} for m in history]
    messages.append({"role": "user", "content": [{"text": message}]})
    for _ in range(6):
        res = client.converse(modelId=config.settings.model_id, system=[{"text": system}], messages=messages,
                              toolConfig=tool_config, inferenceConfig={"maxTokens": 900, "temperature": 0.3})
        out = res["output"]["message"]
        messages.append(out)
        uses = [b["toolUse"] for b in out["content"] if "toolUse" in b]
        if res.get("stopReason") != "tool_use" or not uses:
            return "".join(b.get("text", "") for b in out["content"]).strip()
        results = []
        for u in uses:
            value = tools.run(u["name"], u.get("input") or {})
            results.append({"toolResult": {"toolUseId": u["toolUseId"], "content": [{"text": json.dumps(value, ensure_ascii=False, default=str)}]}})
        messages.append({"role": "user", "content": results})
    return "Bahut saara kaam ho gaya! Ek baar dekh lo, kuch aur chahiye toh batao."


# ------------------------------------------------------------------ grounded answers
# The questions couples ask most get answers computed from their own data, so counts, prices and
# places are always right. Nova (through Strands) handles everything else with the same tools.

LABEL_HI = {"keep": "Rakho", "regift": "Aage do", "sell": "Becho", "donate": "Daan", "unsorted": "sort baaki", "given": "de diya"}
LABEL_EN = {"keep": "keep", "regift": "pass on", "sell": "sell", "donate": "donate", "unsorted": "not sorted", "given": "given"}


def _english(message):
    m = message.lower()
    return not re.search(r"[\u0900-\u097F]", message) and bool(re.search(r"\b(what|which|how|where|should|my|the|is|are|do|for)\b", m)) \
        and not re.search(r"\b(hai|hain|kya|kaise|kahan|kitne|mera|mere|karo|karu|du|dun|ko|ka|ki|ke)\b", m)


def _types_in(text):
    from .ai import MOCK_TYPES

    return [(t, c, n) for words, t, c, n in MOCK_TYPES if any(w in text for w in words)]


def _grounded(tools, message):
    from .translit import roman

    m = f"{message.lower()} {roman(message).lower()}"
    en = _english(message)
    label = LABEL_EN if en else LABEL_HI
    types = _types_in(m)

    if re.search(r"\bsell|bech|बेच|बिक|olx|resale|quikr", m):
        gifts = sorted(tools.run("list_gifts", {"status": "sell"})["gifts"], key=lambda g: -(g.get("priceApprox") or 0))
        tools.actions.append("Checked the Becho list")
        if not gifts:
            return ("Nothing is in Sell right now. Expensive sealed gifts you don't need land there after sorting."
                    if en else "Abhi Becho mein kuch nahi hai. Mehnge sealed gifts jo chahiye nahi, sort ke baad wahan aate hain.")
        top = gifts[0]
        price, resale = top["priceApprox"], int(top["priceApprox"] * 0.7)
        rest = ", ".join(g["name"] for g in gifts[1:3])
        if en:
            return (f"Sell the **{top['name']}** first: about ₹{rules.rupees(resale)} on OLX (new it costs ~₹{rules.rupees(price)})."
                    + (f" Also in Sell: {rest}." if rest else "") + " Open the gift and tap 'Bechne ki listing likho' for a ready listing.")
        return (f"Sabse pehle **{top['name']}** becho: OLX pe ~₹{rules.rupees(resale)} milenge (naya ~₹{rules.rupees(price)} ka hai)."
                + (f" Becho mein aur: {rest}." if rest else "") + " Gift kholo aur 'Bechne ki listing likho' dabao, listing taiyaar.")

    if re.search(r"daan|\bdan\b|dan kar|दान|donat|\bngo", m):
        category = types[0][1] if types else None
        if not category:
            donate = tools.run("list_gifts", {"status": "donate"})["gifts"]
            category = donate[0]["category"] if donate else "clothing"
        places = tools.run("donation_places", {"category": category})["places"]
        tools.actions.append(f"Found donation places for {category.replace('_', ' ')}")
        if not places:
            return "I couldn't find a place nearby. Set your city in Ghar first." if en else "Paas mein jagah nahi mili. Pehle Ghar mein city set karo."

        def line(p):
            pickup = p.get("mode") == "pickup"
            when = f"{p['minutes']} min drive" if p.get("minutes") else (
                ("they pick up from home" if pickup else "drop-off centre") if en else ("ghar se pickup" if pickup else "drop karna hoga"))
            tag = ("checked" if en else "verified") if p["verified"] else ("on the map, call first" if en else "map se, pehle call karna")
            return f"**{p['name']}** ({when}, {tag})"
        top = "; ".join(line(p) for p in places[:3])
        return f"Donate here: {top}." if en else f"Daan ke liye: {top}."

    if re.search(r"shaadi|shadi|wedding|kya du|kya dun|kya de|क्या दू|gift for|function|griha|birthday|party|tyohaar|festival|"
                 r"diwali|holi|lohri|eid|christmas|sankranti|pongal", m):
        events = tools.run("upcoming_events", {})["events"]
        if not events:
            return "Your calendar is empty. Tell me the function and date and I'll add it." if en \
                else "Calendar khaali hai. Bolo kaunsa function hai aur kab, main add kar deti hoon."
        stop = {"shaadi", "ki", "ka", "ke", "day", "the", "and", "pehla", "after", "approx"}
        named = [e for e in events if any(w in m for w in re.findall(r"[a-z]{3,}", f"{e['title']} {e.get('host', '')}".lower()) if w not in stop)]
        e = named[0] if named else next((x for x in events if x["type"] != "festival"), events[0])
        res = tools.run("suggest_gift", {"event_id": e["id"]})
        if not res["picks"]:
            return res["message"] or ("No safe gift in the pile for this one." if en else "Pile mein is function ke liye koi safe gift nahi.")
        picks = "; ".join(f"**{p['name']}**" + (f" ({p['why'][0].rstrip('.')})" if p["why"] else "") for p in res["picks"][:2])
        skipped = len(res["skipped"])
        if en:
            return (f"For {e['title']} ({e['date']}): {picks}." + (f" I left out {skipped} gift(s) from people who will be there." if skipped else ""))
        return (f"{e['title']} ({e['date']}) ke liye: {picks}." + (f" {skipped} gift chhod diye, unke dene wale wahan honge." if skipped else ""))

    if re.search(r"kitne|kitane|कितने|how many|kaun sa|kaunsa|कौन सा|which|list|dikhao", m):
        gifts = tools.run("list_gifts", {})["gifts"]
        tools.actions.append("Counted the pile")
        if types:
            wanted = {t for t, _, _ in types}
            from .rules import norm_type

            gifts = [g for g in gifts if norm_type(g.get("name")) in wanted or any(w in (g["name"] or "").lower() for w in (n.lower() for _, _, n in types))]
            what = types[0][2].lower()
        else:
            what = "gift"
        if not gifts:
            return f"No {what} in the pile yet." if en else f"Pile mein abhi koi {what} nahi hai."
        listed = ", ".join(f"{g['name']} ({label.get(g['status'], g['status'])})" for g in gifts[:6])
        kept = sum(1 for g in gifts if g["status"] == "keep")
        if en:
            return f"You have {len(gifts)} {what}{'s' if len(gifts) > 1 else ''}: {listed}. Keeping {kept}."
        return f"Pile mein {len(gifts)} {what} hain: {listed}. Rakh rahe hain {kept}."

    if re.search(r"\bsort|छांट|hisaab kar|arrange", m):
        res = tools.run("sort_pile", {})
        c = res["counts"]
        if en:
            return f"Done! Keep {c['keep']}, pass on {c['regift']}, sell {c['sell']}, donate {c['donate']}."
        return f"Ho gaya! {c['keep']} rakhne hain, {c['regift']} aage dene hain, {c['sell']} bechne hain aur {c['donate']} daan."
    return None


def _run_mock(tools, message):
    return _grounded(tools, message) or \
        "Main Hisaab Didi hoon! Bolo: 'pile sort karo', 'Rohan ki shaadi mein kya du?', 'kitne cooker hain?' ya 'mixer kahan daan karu?'"


def run(uid, message):
    message = (message or "").strip()[:1000]
    if not message:
        raise services.BadRequest("Kuch toh bolo!")
    tools = Tools(uid)
    history = _history(uid)
    system = SYSTEM.format(today=dt.datetime.now(services.IST).strftime("%A, %d %B %Y"))
    engine = "mock"
    grounded = _grounded(tools, message)
    if grounded:
        reply, engine = grounded, "rules"
    elif config.settings.is_aws_ai:
        try:
            reply, engine = _run_strands(tools, system, history, message), "strands"
        except Exception as exc:  # Strands missing or failed: same tools, plain Converse loop
            log.warning("Strands agent failed, using Converse loop: %s", exc)
            tools.actions = []
            reply, engine = _run_converse(tools, system, history, message), "converse"
    else:
        reply = _run_mock(tools, message)
    reply = reply or "Hmm, phir se bolo?"
    _save_history(uid, history + [{"role": "user", "text": message}, {"role": "assistant", "text": reply}])
    return {"reply": reply, "actions": tools.actions, "engine": engine}
