"""What each API call does. Every function takes the signed-in user's id."""
import datetime as dt
import uuid

from . import ai, catalog, places, quotes, rules, voice
from .blobs import get_blobs, new_key, owns
from .store import get_store

IST = dt.timezone(dt.timedelta(hours=5, minutes=30))


class NotFound(Exception):
    pass


class BadRequest(Exception):
    pass


def now():
    return dt.datetime.now(IST).isoformat(timespec="seconds")


def today():
    return dt.datetime.now(IST).date()


def new_id():
    return uuid.uuid4().hex[:12]


# ------------------------------------------------------------------ profile

PROFILE_FIELDS = {"displayName", "city", "lat", "lng", "householdSize", "familyType", "livesWith", "needs", "setupDone", "partnerName"}


def get_profile(uid):
    p = get_store().get(uid, "PROFILE", "me") or {}
    base = {"displayName": "", "city": "", "householdSize": 2, "familyType": "nuclear", "livesWith": "", "needs": [], "setupDone": False}
    base.update(p)
    return base


def save_profile(uid, data):
    profile = get_profile(uid)
    for k, v in (data or {}).items():
        if k in PROFILE_FIELDS:
            profile[k] = v
    if profile.get("city") and profile["city"] not in catalog.CITY_CENTRES:
        raise BadRequest("City must be one of Delhi, Mumbai, Bengaluru, Hyderabad or Pune")
    try:
        profile["householdSize"] = max(1, min(20, int(profile.get("householdSize") or 2)))
    except (TypeError, ValueError):
        profile["householdSize"] = 2
    profile["needs"] = [rules.norm_type(n) for n in profile.get("needs") or []][:30]
    profile["updatedAt"] = now()
    get_store().put(uid, "PROFILE", "me", profile)
    return profile


# ------------------------------------------------------------------ uploads

def upload_link(uid, kind, content_type):
    try:
        key = new_key(uid, kind, content_type)
    except ValueError as exc:
        raise BadRequest(str(exc)) from exc
    return {"key": key, "url": get_blobs().upload_url(key, content_type), "contentType": content_type}


def _images(uid, keys, limit=3):
    out = []
    for key in (keys or [])[:limit]:
        if not owns(uid, key):
            raise BadRequest("Photo not found")
        ext = key.rsplit(".", 1)[-1].lower()
        fmt = {"jpg": "jpeg", "jpeg": "jpeg", "png": "png", "webp": "webp"}.get(ext)
        if not fmt:
            raise BadRequest("Photos must be JPEG, PNG or WebP")
        try:
            out.append((get_blobs().read(key), fmt))
        except Exception as exc:
            raise BadRequest("Photo upload not finished. Try again.") from exc
    return out


# ------------------------------------------------------------------ people

def list_people(uid):
    return sorted(get_store().list(uid, "PERSON"), key=lambda p: p.get("name", "").lower())


def list_households(uid):
    return sorted(get_store().list(uid, "HOUSEHOLD"), key=lambda h: h.get("name", "").lower())


def save_household(uid, data):
    data = data or {}
    if not (data.get("name") or "").strip():
        raise BadRequest("Give the family a name, e.g. Mausi ji ka parivaar")
    hid = data.get("id") or new_id()
    existing = get_store().get(uid, "HOUSEHOLD", hid) or {"id": hid, "createdAt": now()}
    existing.update({"name": data["name"].strip()[:60], "city": data.get("city") or existing.get("city", ""),
                     "size": data.get("size") or existing.get("size", "")})
    return get_store().put(uid, "HOUSEHOLD", hid, existing)


def save_person(uid, data):
    data = data or {}
    name = (data.get("name") or "").strip()
    if not name:
        raise BadRequest("Name is required")
    pid = data.get("id") or new_id()
    person = get_store().get(uid, "PERSON", pid) or {"id": pid, "createdAt": now()}
    household_id = data.get("householdId") or person.get("householdId")
    if not household_id and data.get("householdName"):
        household_id = save_household(uid, {"name": data["householdName"]})["id"]
    if not household_id:
        household_id = save_household(uid, {"name": f"{name} ka parivaar"})["id"]
    closeness = data.get("closeness") if data.get("closeness") in catalog.CLOSENESS_BUDGET else person.get("closeness", "family")
    person.update({"name": name[:60], "relation": (data.get("relation") or person.get("relation") or "")[:40],
                   "householdId": household_id, "closeness": closeness})
    return get_store().put(uid, "PERSON", pid, person)


def delete_person(uid, pid):
    get_store().delete(uid, "PERSON", pid)
    return {"ok": True}


def delete_household(uid, hid):
    for p in list_people(uid):
        if p.get("householdId") == hid:
            raise BadRequest("Move or delete the people in this family first")
    get_store().delete(uid, "HOUSEHOLD", hid)
    return {"ok": True}


def find_or_create_person(uid, name, relation="", closeness="family"):
    wanted = (name or "").strip().lower()
    if not wanted:
        return None
    for p in list_people(uid):
        if p.get("name", "").strip().lower() == wanted:
            return p
    return save_person(uid, {"name": name, "relation": relation, "closeness": closeness})


# ------------------------------------------------------------------ gifts

GIFT_FIELDS = {"name", "itemType", "category", "brand", "colour", "size", "capacityLitres", "pieces", "quantity",
               "condition", "priceMin", "priceMax", "giverId", "giverName", "notes", "occasion"}


def _view(gift):
    g = dict(gift)
    g["photoUrl"] = get_blobs().view_url(g.get("photoKey")) if g.get("photoKey") else None
    g["priceMid"] = int(rules.price_mid(g))
    return g


def list_gifts(uid):
    gifts = get_store().list(uid, "GIFT")
    gifts.sort(key=lambda g: g.get("createdAt", ""), reverse=True)
    return [_view(g) for g in gifts]


def get_gift(uid, gid):
    g = get_store().get(uid, "GIFT", gid)
    if not g:
        raise NotFound("Gift not found")
    return g


def analyze_gift(uid, photo_keys, note=""):
    images = _images(uid, photo_keys)
    if not images and not note:
        raise BadRequest("Add a photo or say what the gift is")
    result = ai.get_tasks().analyze_gift(images, note)
    gifts = get_store().list(uid, "GIFT")
    owned = rules.owned_counts(list_rooms(uid))
    first = result["items"][0]
    same = sum(1 for g in gifts if rules.group_key(g) == rules.group_key(first)) + owned.get(rules.group_key(first), 0)
    for item in result["items"]:
        key = rules.group_key(item)
        item["alreadyHave"] = sum(1 for g in gifts if rules.group_key(g) == key) + owned.get(key, 0)
    result["reaction"] = quotes.reaction(first, existing_same=same, pile_count=len(gifts), seed=f"{uid}{len(gifts)}{first['itemType']}")
    return result


def describe_gift(uid, text, photo_keys=None):
    """Voice-first add: 'Yeh Prestige ka 5 litre cooker hai, Bua ji ne diya'."""
    text = (text or "").strip()
    if not text and not photo_keys:
        raise BadRequest("Gift ke baare mein kuch bolo")
    said = ai.get_tasks().parse_dictation(text, list_people(uid)) if text else {}
    result = analyze_gift(uid, photo_keys or [], text)
    giver = {"name": said.get("giverName", ""), "relation": said.get("relation", ""), "personId": said.get("personId", "")}
    if said.get("condition") and result["items"]:
        result["items"][0]["condition"] = said["condition"]
    if not giver["name"] and not giver["personId"]:
        result["questions"] = [{"field": "giver", "question": "Yeh gift kisne diya?"}] + result["questions"]
    result["giver"] = giver
    result["heard"] = text
    return result


def answer_question(uid, field, question, text):
    """Turn a spoken or typed answer into a field value: rules first, AI if needed."""
    value = voice.extract_answer(field, text)
    if value is None and ai.get_tasks().__class__.__name__ == "BedrockTasks" and text:
        try:
            raw = ai.get_tasks().ask_json(
                ai.GIFT_SYSTEM,
                f'Question to the couple: "{question}"\nTheir answer: "{text}"\nField: {field}\n'
                'Return JSON {"value": ...}: a number for capacityLitres/pieces/quantity/priceMin/priceMax, '
                'one of sealed/new/used for condition, a short name for giver, otherwise short text. Use null if unclear.',
            )
            value = raw.get("value")
        except Exception:
            value = None
    return {"field": field, "value": value, "heard": text}


def parse_dictation(uid, text):
    if not (text or "").strip():
        raise BadRequest("Nothing was said")
    return ai.get_tasks().parse_dictation(text, list_people(uid))


def create_gifts(uid, data):
    data = data or {}
    items = data.get("items") or []
    if not items:
        raise BadRequest("No gift to save")
    photo_key = data.get("photoKey")
    if photo_key and not owns(uid, photo_key):
        raise BadRequest("Photo not found")
    giver = None
    if data.get("giverId"):
        giver = get_store().get(uid, "PERSON", data["giverId"])
    if not giver and data.get("giverName"):
        giver = find_or_create_person(uid, data["giverName"], data.get("giverRelation", ""), data.get("giverCloseness") or "family")
    saved = []
    for raw in items[:6]:
        item = ai.clean_item(raw)
        gift = {k: item.get(k) for k in GIFT_FIELDS if k in item}
        gift.update({
            "id": new_id(),
            "photoKey": photo_key,
            "giverId": giver["id"] if giver else "",
            "giverName": giver["name"] if giver else (data.get("giverName") or ""),
            "occasion": data.get("occasion") or "Shaadi",
            "status": "unsorted",
            "decision": None,
            "priceSource": item.get("priceSource"),
            "createdAt": now(),
            "updatedAt": now(),
        })
        get_store().put(uid, "GIFT", gift["id"], gift)
        saved.append(_view(gift))
    return {"gifts": saved, "giver": giver}


def update_gift(uid, gid, patch):
    gift = get_gift(uid, gid)
    patch = patch or {}
    for k, v in patch.items():
        if k in GIFT_FIELDS:
            gift[k] = v
    if "giverId" in patch:
        p = get_store().get(uid, "PERSON", patch["giverId"]) if patch["giverId"] else None
        gift["giverName"] = p["name"] if p else gift.get("giverName", "")
    gift.update({k: v for k, v in ai.clean_item(gift).items() if k in ("itemType", "category", "capacityLitres", "pieces", "quantity", "condition", "priceMin", "priceMax")})
    status = patch.get("status")
    if status in ("keep", "regift", "sell", "donate"):
        gift["status"] = status
        gift["decision"] = {"action": status, "manual": True, "reasons": [{"code": "manual", "text": "Aapne khud chuna. Final!"}], "notes": []}
    elif status in ("unsorted",):
        gift["status"] = "unsorted"
        gift["decision"] = None
    elif status in ("sold", "donated", "given"):
        gift["status"] = status
    gift["updatedAt"] = now()
    get_store().put(uid, "GIFT", gid, gift)
    return _view(gift)


def delete_gift(uid, gid):
    get_gift(uid, gid)
    get_store().delete(uid, "GIFT", gid)
    return {"ok": True}


def sort_pile(uid):
    store = get_store()
    gifts = store.list(uid, "GIFT")
    decisions = rules.decide_all(gifts, get_profile(uid), list_rooms(uid), list_people(uid))
    counts = {"keep": 0, "regift": 0, "sell": 0, "donate": 0}
    changed = []
    for g in gifts:
        d = decisions.get(g["id"])
        if not d:
            if g.get("status") in counts:
                counts[g["status"]] += 1
            continue
        d["decidedAt"] = now()
        g["decision"] = d
        g["status"] = d["action"]
        g["updatedAt"] = now()
        store.put(uid, "GIFT", g["id"], g)
        counts[d["action"]] += 1
        changed.append({"id": g["id"], "name": g.get("name"), "action": d["action"]})
    return {"counts": counts, "changed": changed, "message": quotes.sort_done(seed=uid + str(len(changed)))}


def listing(uid, gid):
    gift = get_gift(uid, gid)
    result = ai.get_tasks().write_listing(gift)
    gift["listing"] = result
    get_store().put(uid, "GIFT", gid, gift)
    return result


def donate_options(uid, gid=None, category=None):
    if gid:
        category = get_gift(uid, gid).get("category")
    return places.donation_options(get_profile(uid), category or "other")


# ------------------------------------------------------------------ rooms

def list_rooms(uid):
    return sorted(get_store().list(uid, "ROOM"), key=lambda r: r.get("createdAt", ""))


def rooms_view(uid):
    out = []
    for r in list_rooms(uid):
        r = dict(r)
        r["photoUrls"] = [get_blobs().view_url(k) for k in r.get("photoKeys") or []]
        out.append(r)
    return out


def analyze_room(uid, name, photo_keys, description):
    if not (description or "").strip():
        raise BadRequest("Room ke baare mein bolo ya likho. Yeh zaroori hai.")
    images = _images(uid, photo_keys, limit=3)
    if not images:
        raise BadRequest("Add at least one photo of the room")
    return ai.get_tasks().analyze_room(images, description, name or "room")


def save_room(uid, data):
    data = data or {}
    if not data.get("analysis"):
        raise BadRequest("Scan the room first")
    for key in data.get("photoKeys") or []:
        if not owns(uid, key):
            raise BadRequest("Photo not found")
    rid = data.get("id") or new_id()
    room = get_store().get(uid, "ROOM", rid) or {"id": rid, "createdAt": now()}
    room.update({
        "name": (data.get("name") or "Room")[:40],
        "photoKeys": (data.get("photoKeys") or [])[:3],
        "description": (data.get("description") or "")[:1000],
        "analysis": data["analysis"],
        "answers": data.get("answers") or {},
        "area": data["analysis"].get("area"),
        "updatedAt": now(),
    })
    get_store().put(uid, "ROOM", rid, room)
    return room


def delete_room(uid, rid):
    get_store().delete(uid, "ROOM", rid)
    return {"ok": True}


# ------------------------------------------------------------------ events

EVENT_TYPES = {"griha_pravesh", "wedding", "festival", "birthday", "baby_shower", "anniversary", "other"}


def _festival_events(profile):
    city = profile.get("city") or ""
    out = []
    for f in catalog.FESTIVALS:
        if f["cities"] and city and city not in f["cities"]:
            continue
        out.append({"id": f["id"], "title": f["title"], "date": f["date"], "type": "festival", "festival": True,
                    "giftCategories": f["gift"], "hostName": "Family"})
    return out


def list_events(uid, include_past=False):
    stored = {e["id"]: e for e in get_store().list(uid, "EVENT")}
    events = []
    for f in _festival_events(get_profile(uid)):
        events.append(stored.pop(f["id"], None) or f)
    events.extend(stored.values())
    cutoff = (today() - dt.timedelta(days=1)).isoformat()
    if not include_past:
        events = [e for e in events if e.get("date", "") >= cutoff]
    return sorted(events, key=lambda e: e.get("date", ""))


def get_event(uid, eid):
    e = get_store().get(uid, "EVENT", eid)
    if e:
        return e
    for f in _festival_events(get_profile(uid)):
        if f["id"] == eid:
            return f
    raise NotFound("Event not found")


def save_event(uid, data):
    data = data or {}
    title = (data.get("title") or "").strip()
    date = (data.get("date") or "").strip()
    if not title or not date:
        raise BadRequest("Event needs a name and a date")
    try:
        dt.date.fromisoformat(date)
    except ValueError as exc:
        raise BadRequest("Date must look like 2027-01-15") from exc
    eid = data.get("id") or new_id()
    event = get_store().get(uid, "EVENT", eid) or {"id": eid, "createdAt": now()}
    host_name = data.get("hostName") or event.get("hostName") or ""
    host_person = data.get("hostPersonId") or event.get("hostPersonId") or ""
    if not host_person and host_name and data.get("type") != "festival":
        host_person = find_or_create_person(uid, host_name, data.get("hostRelation", ""))["id"]
    hh = data.get("hostHouseholdId") or event.get("hostHouseholdId") or ""
    if host_person and not hh:
        p = get_store().get(uid, "PERSON", host_person)
        hh = (p or {}).get("householdId", "")
    event.update({
        "title": title[:80], "date": date,
        "type": data.get("type") if data.get("type") in EVENT_TYPES else event.get("type", "other"),
        "hostName": host_name[:60], "hostPersonId": host_person, "hostHouseholdId": hh,
        "notes": (data.get("notes") or event.get("notes") or "")[:300],
        "updatedAt": now(),
    })
    for k in ("festival", "giftCategories"):
        if k in data:
            event[k] = data[k]
    return get_store().put(uid, "EVENT", eid, event)


def delete_event(uid, eid):
    get_store().delete(uid, "EVENT", eid)
    return {"ok": True}


def event_questions(uid, eid):
    event = get_event(uid, eid)
    host = event.get("hostName") or "unke"
    households = [{"value": h["id"], "label": h["name"]} for h in list_households(uid)]
    qs = [
        {"id": "attendingHouseholds", "type": "multi",
         "question": "Wahan kaun kaun aayega? Unke diye gifts hum chupa denge.",
         "options": households, "emptyHint": "Pehle Ghar > Family mein rishtedaar add karo."},
        {"id": "closeness", "type": "single", "question": f"{host} se rishta kitna close hai?",
         "options": [{"value": "close", "label": "Bahut close"}, {"value": "family", "label": "Family"},
                     {"value": "friend", "label": "Dost"}, {"value": "colleague", "label": "Office wale"}]},
        {"id": "hostSize", "type": "single", "question": "Unke ghar mein kitne log rehte hain? Nuclear ya joint?",
         "options": [{"value": "1-2", "label": "1-2 (nuclear)"}, {"value": "3-4", "label": "3-4"}, {"value": "5+", "label": "5+ (joint family)"}]},
    ]
    if event.get("festival") or event.get("type") == "festival":
        qs.append({"id": "celebrate", "type": "single", "question": f"Aap {event.get('title')} manate ho?",
                   "options": [{"value": True, "label": "Haan, bilkul"}, {"value": False, "label": "Nahi"}]})
    qs.append({"id": "budgetMax", "type": "single", "question": "Budget kitna rakhein?",
               "options": [{"value": 1000, "label": "₹1,000 tak"}, {"value": 2500, "label": "₹2,500 tak"},
                           {"value": 5000, "label": "₹5,000 tak"}, {"value": None, "label": "Koi limit nahi"}]})
    return {"event": event, "questions": qs, "answers": event.get("answers") or {}}


def suggest_for_event(uid, eid, answers):
    event = get_event(uid, eid)
    answers = answers or {}
    event["answers"] = answers
    if event.get("festival") and not get_store().get(uid, "EVENT", eid):
        event["createdAt"] = now()
    get_store().put(uid, "EVENT", eid, event)
    result = rules.suggest_for_event(event, answers, get_store().list(uid, "GIFT"), list_people(uid))
    for p in result["picks"]:
        p["photoUrl"] = get_blobs().view_url(p.get("photoKey")) if p.get("photoKey") else None
    return result


def give_gift(uid, eid, gid):
    event = get_event(uid, eid)
    gift = get_gift(uid, gid)
    gift["status"] = "given"
    gift["givenTo"] = {"eventId": eid, "eventTitle": event.get("title"), "householdId": event.get("hostHouseholdId", ""),
                       "hostName": event.get("hostName", ""), "date": event.get("date")}
    gift["updatedAt"] = now()
    get_store().put(uid, "GIFT", gid, gift)
    event.setdefault("givenGiftIds", [])
    if gid not in event["givenGiftIds"]:
        event["givenGiftIds"].append(gid)
    get_store().put(uid, "EVENT", eid, event)
    return {"gift": _view(gift), "event": event}


# ------------------------------------------------------------------ summary

def dashboard(uid, email=""):
    gifts = list_gifts(uid)
    counts = {s: 0 for s in ("unsorted", "keep", "regift", "sell", "donate", "given", "sold", "donated")}
    value = 0
    for g in gifts:
        counts[g.get("status", "unsorted")] = counts.get(g.get("status", "unsorted"), 0) + 1
        value += g["priceMid"] * int(g.get("quantity") or 1)
    events = list_events(uid)[:3]
    return {
        "profile": get_profile(uid),
        "email": email,
        "counts": counts,
        "total": len(gifts),
        "estimatedValue": value,
        "events": events,
        "recent": gifts[:6],
        "rooms": len(list_rooms(uid)),
        "people": len(list_people(uid)),
    }


def transcribe(uid, key, lang="hi-IN"):
    if not owns(uid, key):
        raise BadRequest("Recording not found")
    return voice.transcribe(key, lang)
