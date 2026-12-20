"""What each API call does. Every function takes the signed-in user's id."""
import datetime as dt
import re
import uuid

from . import ai, catalog, places, quotes, rules, voice
from .blobs import get_blobs, new_key, owns
from .store import get_store
from .translit import roman, tidy_name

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
    name = tidy_name(name)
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
    name = tidy_name(name or "")
    wanted = name.strip().lower()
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


PIECE_TYPES = {"dinner_set", "glass_set", "cookware_set", "cutlery_set", "tumbler_set", "water_bottle_set", "towel_set"}


def useful_question(q, item):
    """Ask only what changes the decision: litres for cookers, pieces for sets, sealed or not, clothes size."""
    field, t, cat = q.get("field"), rules.norm_type(item.get("itemType")), item.get("category")
    if field == "capacityLitres":
        return t == "pressure_cooker" and not item.get("capacityLitres")
    if field == "pieces":
        return t in PIECE_TYPES and not item.get("pieces")
    if field == "condition":
        return cat not in ("sweets_food", "cash_voucher", "jewellery")
    if field == "size":  # sarees and dupattas have no size
        return cat == "clothing" and not item.get("size") and t not in ("saree", "dupatta", "shawl", "stole")
    if field in ("giver", "giverName"):
        return True
    return False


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
    result["questions"] = [q for q in result["questions"] if useful_question(q, first)]
    if any(q.get("field") == "condition" for q in result["questions"]):
        first["condition"] = ""  # Didi is asking, so don't pretend to know
    result["reaction"] = quotes.reaction(first, existing_same=same, pile_count=len(gifts), seed=f"{uid}{len(gifts)}{first['itemType']}")
    return result


def describe_gift(uid, text, photo_keys=None):
    """Voice-first add: 'Yeh Prestige ka 5 litre cooker hai, Bua ji ne diya'."""
    text = (text or "").strip()
    if not text and not photo_keys:
        raise BadRequest("Gift ke baare mein kuch bolo")
    from concurrent.futures import ThreadPoolExecutor

    people = list_people(uid)
    with ThreadPoolExecutor(max_workers=2) as pool:  # the two AI calls run side by side
        said_job = pool.submit(ai.get_tasks().parse_dictation, text, people) if text else None
        result = analyze_gift(uid, photo_keys or [], text)
        said = said_job.result() if said_job else {}
    giver = {"name": tidy_name(said.get("giverName", "")), "relation": roman(said.get("relation", "")), "personId": said.get("personId", "")}
    rel, closeness = rules.guess_relation(giver["name"])
    giver["relation"] = giver["relation"] or rel
    giver["closeness"] = closeness or "family"
    first = result["items"][0] if result["items"] else {}
    said_type = rules.norm_type(said.get("itemType") or said.get("itemName") or "")
    if first and said_type in rules._known_types() and rules.norm_type(first.get("itemType")) != said_type:
        first["itemType"] = said_type  # they said what it is; the photo may show something else
        if said.get("itemName"):
            first["name"] = said["itemName"][:1].upper() + said["itemName"][1:]
        guide = catalog.PRICE_GUIDE.get(said_type)
        if guide and first.get("priceSource") != "ai_estimate":
            first["priceMin"], first["priceMax"] = guide
    spoken = ai.mock_item_from_note(text) or {}
    if first and spoken.get("itemType") == rules.norm_type(first.get("itemType")):
        for k in ("capacityLitres", "pieces"):
            if spoken.get(k) and not first.get(k):
                first[k] = spoken[k]
        result["questions"] = [q for q in result["questions"] if not (q.get("field") in ("capacityLitres", "pieces") and first.get(q["field"]))]
    spoken_brand = ai.brand_in_text(text)
    if first and spoken_brand and spoken_brand.lower() != (first.get("brand") or "").lower():
        old_brand = first.get("brand") or ""
        name = first.get("name") or ""
        name = re.sub(re.escape(old_brand), spoken_brand, name, flags=re.I) if old_brand and old_brand.lower() in name.lower() \
            else f"{spoken_brand} {name[:1].lower() + name[1:]}"
        first.update(brand=spoken_brand, name=name)
        first["priceMin"], first["priceMax"] = ai.price_for(first.get("itemType"), spoken_brand, first.get("priceMin"), first.get("priceMax"))
    # Clear words like "sealed", "pack", "khula" beat the model's guess.
    condition = (voice.extract_answer("condition", text) if text else None) or said.get("condition")
    if condition and first:
        first["condition"] = condition
    # Don't ask what was already said.
    known = {"condition": bool(condition), "capacityLitres": bool(first.get("capacityLitres")), "pieces": bool(first.get("pieces")),
             "brand": bool(first.get("brand")), "colour": bool(first.get("colour")), "giver": bool(giver["name"] or giver["personId"])}
    result["questions"] = [q for q in result["questions"] if not known.get(q.get("field"))]
    if not giver["name"] and not giver["personId"]:
        result["questions"] = [{"field": "giver", "question": "Yeh gift kisne diya?"}] + result["questions"]
    result["giver"] = giver
    result["heard"] = text
    return result


def answer_question(uid, field, question, text):
    """Turn a spoken or typed answer into a field value: rules first, AI if needed."""
    value = voice.extract_answer(field, text)
    unsure_name = field in ("giver", "giverName") and value and (not str(value).isascii() or len(str(value).split()) > 3)
    if (value is None or unsure_name) and ai.get_tasks().__class__.__name__ == "BedrockTasks" and text:
        try:
            raw = ai.get_tasks().ask_json(
                ai.GIFT_SYSTEM,
                f'Question to the couple: "{question}"\nTheir answer: "{text}"\nField: {field}\n'
                'Return JSON {"value": ...}: a number for capacityLitres/pieces/quantity/priceMin/priceMax, '
                'one of sealed/new/used for condition, the giver\'s short name in English letters for giver (e.g. Mehta ji), '
                'otherwise short text. Use null if unclear.',
            )
            value = raw.get("value")
        except Exception:
            value = None
    if field in ("giver", "giverName") and isinstance(value, str):
        value = tidy_name(value)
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
    if data.get("giverName"):
        data["giverName"] = tidy_name(data["giverName"])
    if not giver and data.get("giverName"):
        rel, closeness = rules.guess_relation(data["giverName"])
        giver = find_or_create_person(uid, data["giverName"], data.get("giverRelation") or rel,
                                      data.get("giverCloseness") or closeness or "family")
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
        saved.append(gift)
    ids = [g["id"] for g in saved]
    resort = sort_pile(uid, new_ids=ids)
    fresh = [_view(get_store().get(uid, "GIFT", i)) for i in ids]
    return {"gifts": fresh, "giver": giver, "changes": resort["changes"],
            "home": [h for h in resort["home"] if h.get("giftId") in ids]}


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


ACTION_LABEL = {"keep": "Rakho", "regift": "Aage do", "sell": "Becho", "donate": "Daan", "unsorted": "Sort baaki"}


def _home_id(item):
    import hashlib

    return hashlib.sha1(f"{item['key']}|{item['name']}|{item.get('room')}".encode()).hexdigest()[:10]


def home_items(uid):
    saved = get_store().get(uid, "PLAN", "home") or {}
    done = set(saved.get("done") or [])
    return [dict(i, done=i["id"] in done) for i in saved.get("items") or []]


def home_item_done(uid, hid, done=True):
    saved = get_store().get(uid, "PLAN", "home") or {"items": [], "done": []}
    marks = set(saved.get("done") or [])
    (marks.add if done else marks.discard)(hid)
    saved["done"] = sorted(marks)
    get_store().put(uid, "PLAN", "home", saved)
    return {"ok": True}


def sort_pile(uid, new_ids=()):
    """Re-decide the whole pile. Returns counts, what changed and why, and old things at home to clear out."""
    store = get_store()
    gifts = store.list(uid, "GIFT")
    before = {g["id"]: g.get("status", "unsorted") for g in gifts}
    result = rules.plan(gifts, get_profile(uid), list_rooms(uid), list_people(uid))
    decisions = result["decisions"]
    counts = {"keep": 0, "regift": 0, "sell": 0, "donate": 0}
    changed, changes = [], []
    for g in gifts:
        d = decisions.get(g["id"])
        if not d:
            if g.get("status") in counts:
                counts[g["status"]] += 1
            continue
        old = g.get("decision") or {}
        same = old.get("action") == d["action"] and old.get("reasons") == d["reasons"] and old.get("notes") == d["notes"] \
            and old.get("summary") == d.get("summary") \
            and g.get("status") == d["action"]
        if not same:  # only write what changed: the pile is re-sorted on every new gift
            d["decidedAt"] = now()
            g["decision"] = d
            g["status"] = d["action"]
            g["updatedAt"] = now()
            store.put(uid, "GIFT", g["id"], g)
        counts[d["action"]] += 1
        changed.append({"id": g["id"], "name": g.get("name"), "action": d["action"]})
        if g["id"] not in new_ids and before.get(g["id"]) not in ("unsorted", d["action"]):
            changes.append({"id": g["id"], "name": g.get("name"), "from": ACTION_LABEL.get(before[g["id"]], before[g["id"]]),
                            "to": ACTION_LABEL[d["action"]], "action": d["action"],
                            "why": " ".join(r["text"] for r in d["reasons"] if r["code"] != "cooker_size")[:240]})
    saved = store.get(uid, "PLAN", "home") or {"done": []}
    items = []
    for item in result["home"]:
        item = dict(item, id=_home_id(item))
        items.append(item)
    store.put(uid, "PLAN", "home", {"items": items, "done": [i for i in saved.get("done") or [] if i in {x["id"] for x in items}]})
    return {"counts": counts, "changed": changed, "changes": changes, "home": home_items(uid),
            "message": quotes.sort_done(seed=uid + str(len(changed)))}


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
    return ai.merge_said_items(ai.get_tasks().analyze_room(images, description, name or "room"), description)


def _apply_room_answers(uid, room_name, analysis, answers):
    """Make the 3 answers count: they update what the home needs, what it has, and free space."""
    qa = [(q.get("question", ""), (answers or {}).get(str(i), "")) for i, q in enumerate(analysis.get("questions") or [])]
    qa = [(q, a) for q, a in qa if a and a.strip()]
    if not qa:
        return {"needs": [], "have": [], "space": None}
    simple = ai.room_answers_rules(qa)
    try:
        found = ai.get_tasks().room_answers(room_name, qa)
    except Exception:
        found = simple
    # Both readings count: the AI for free-form answers, the rules for plain "nahi, microwave nahi hai".
    found = {"needs": sorted(set(found["needs"]) | set(simple["needs"])),
             "have": found["have"] + [h for h in simple["have"] if h["itemType"] not in {x["itemType"] for x in found["have"]}],
             "space": found["space"] or simple["space"]}
    have_types = {h["itemType"] for h in found["have"]}
    found["needs"] = [n for n in found["needs"] if n not in have_types]
    if found["needs"]:
        profile = get_profile(uid)
        profile["needs"] = sorted(set(profile.get("needs") or []) | set(found["needs"]))
        get_store().put(uid, "PROFILE", "me", profile)
    return found


def save_room(uid, data):
    data = data or {}
    if not data.get("analysis"):
        raise BadRequest("Scan the room first")
    for key in data.get("photoKeys") or []:
        if not owns(uid, key):
            raise BadRequest("Photo not found")
    rid = data.get("id") or new_id()
    room = get_store().get(uid, "ROOM", rid) or {"id": rid, "createdAt": now()}
    analysis = dict(data["analysis"])
    answers = dict(data.get("answers") or {})
    learned = _apply_room_answers(uid, data.get("name") or "room", analysis, answers)
    seen = {i.get("itemType") for i in analysis.get("itemsSeen") or []}
    analysis["itemsSeen"] = list(analysis.get("itemsSeen") or []) + [i for i in learned["have"] if i.get("itemType") not in seen]
    if not answers.get("space"):
        answers["space"] = learned["space"] or analysis.get("spaceSaid") or answers.get("space")
    room.update({
        "name": (data.get("name") or "Room")[:40],
        "photoKeys": (data.get("photoKeys") or [])[:3],
        "description": (data.get("description") or "")[:1000],
        "analysis": analysis,
        "answers": answers,
        "area": analysis.get("area"),
        "learned": learned,
        "updatedAt": now(),
    })
    get_store().put(uid, "ROOM", rid, room)
    resort = sort_pile(uid) if get_store().list(uid, "GIFT") else None
    return {**room, "resort": resort}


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
    host_name = tidy_name(data.get("hostName") or event.get("hostName") or "")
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
        "home": [h for h in home_items(uid) if not h["done"]],
    }


def transcribe(uid, key=None, lang="hi-IN", audio_b64=None, fmt="wav"):
    """Speech to text from an inline recording (preferred: one round trip) or an uploaded S3 key."""
    import base64
    import binascii

    if audio_b64:
        try:
            audio = base64.b64decode(audio_b64, validate=False)
        except (binascii.Error, ValueError) as exc:
            raise BadRequest("Recording could not be read") from exc
        if len(audio) > 4 * 1024 * 1024:
            raise BadRequest("Recording too long. Keep it under 30 seconds.")
        if fmt not in ("wav", "mp3", "webm", "ogg", "m4a", "flac"):
            raise BadRequest("Unsupported audio format")
        return voice.transcribe(None, lang, audio=audio, fmt=fmt)
    if not owns(uid, key):
        raise BadRequest("Recording not found")
    return voice.transcribe(key, lang)
