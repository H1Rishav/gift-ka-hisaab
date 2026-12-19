"""AI tasks: Amazon Nova 2 Lite on Bedrock, or a mock that needs no AWS.

The AI only describes (what is in a photo, what someone said, how a room
looks) and writes text. Every decision is made in rules.py.
"""
import hashlib
import json
import re

from . import catalog, config
from .rules import norm_type


class AIError(Exception):
    pass


# ------------------------------------------------------------------ cleaning

def _num(value, kind=float):
    if value in (None, "", "null"):
        return None
    try:
        n = kind(float(str(value).replace(",", "").strip()))
        return n if n > 0 else None
    except (TypeError, ValueError):
        return None


def clean_item(d):
    d = d or {}
    item_type = norm_type(d.get("itemType") or d.get("name"))
    category = d.get("category") if d.get("category") in catalog.CATEGORIES else "other"
    lo, hi = _num(d.get("priceMin"), int), _num(d.get("priceMax"), int)
    source = "ai_estimate"
    if not lo and not hi:
        guide = catalog.PRICE_GUIDE.get(item_type)
        if guide:
            lo, hi, source = guide[0], guide[1], "guide"
    if lo and hi and lo > hi:
        lo, hi = hi, lo
    condition = d.get("condition") if d.get("condition") in ("sealed", "new", "used") else "new"
    try:
        confidence = max(0.0, min(1.0, float(d.get("confidence", 0.7))))
    except (TypeError, ValueError):
        confidence = 0.7
    missing = [m for m in (d.get("missing") or []) if isinstance(m, str)][:5]
    return {
        "name": (str(d.get("name") or item_type.replace("_", " ").title()))[:80],
        "itemType": item_type,
        "category": category,
        "brand": str(d.get("brand") or "")[:40],
        "colour": str(d.get("colour") or "")[:30],
        "size": str(d.get("size") or "")[:30],
        "capacityLitres": _num(d.get("capacityLitres")),
        "pieces": _num(d.get("pieces"), int),
        "quantity": _num(d.get("quantity"), int) or 1,
        "condition": condition,
        "priceMin": lo,
        "priceMax": hi,
        "priceSource": source,
        "confidence": round(confidence, 2),
        "missing": missing,
    }


def clean_questions(qs, limit=3):
    out = []
    for q in qs or []:
        if isinstance(q, str):
            q = {"field": "", "question": q}
        if isinstance(q, dict) and q.get("question"):
            out.append({"field": str(q.get("field") or ""), "question": str(q["question"])[:140]})
    return out[:limit]


def clean_room(d, room_name=""):
    d = d or {}
    area = d.get("area") if d.get("area") in ("kitchen", "wardrobe", "living", "bedroom", "store", "bathroom") else _area_from_name(room_name)
    storage = []
    for s in d.get("storage") or []:
        if isinstance(s, dict) and s.get("free") in ("none", "some", "plenty"):
            storage.append({"spot": str(s.get("spot") or "storage")[:60], "free": s["free"]})
    seen = []
    for it in d.get("itemsSeen") or []:
        if isinstance(it, dict):
            seen.append({
                "itemType": norm_type(it.get("itemType") or it.get("name")),
                "name": str(it.get("name") or it.get("itemType") or "")[:60],
                "category": it.get("category") if it.get("category") in catalog.CATEGORIES else "other",
                "colour": str(it.get("colour") or "")[:30],
                "count": _num(it.get("count"), int) or 1,
            })
    return {
        "area": area,
        "summary": str(d.get("summary") or "")[:400],
        "storage": storage[:8],
        "itemsSeen": seen[:30],
        "wallColours": [str(c)[:30] for c in (d.get("wallColours") or [])][:4],
        "colourIdeas": [str(c)[:160] for c in (d.get("colourIdeas") or [])][:3],
        "questions": clean_questions(d.get("questions"), 3),
    }


def _area_from_name(name):
    n = (name or "").lower()
    for key, area in (("kitchen", "kitchen"), ("rasoi", "kitchen"), ("wardrobe", "wardrobe"), ("almirah", "wardrobe"),
                      ("living", "living"), ("hall", "living"), ("bed", "bedroom"), ("store", "store"), ("bath", "bathroom")):
        if key in n:
            return key if key in ("kitchen", "wardrobe", "living", "store") else area
    return "store"


def extract_json(text):
    text = (text or "").strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        raise AIError("No JSON in model reply")
    return json.loads(text[start:end + 1])


# ------------------------------------------------------------------ prompts

GIFT_SYSTEM = "You identify wedding gifts in India from photos for an app that helps newly married couples sort their gifts. Reply with JSON only, no markdown."

GIFT_PROMPT = """Look at the photo(s) of a wedding gift. It may be a closed box, a package or the item itself.
Note from the couple: "{note}"

Return JSON exactly like:
{{"items":[{{"name":"short English name with the key detail, e.g. Prestige pressure cooker 5 L",
"itemType":"generic snake_case type, e.g. pressure_cooker, mixer_grinder, dinner_set, saree, kurti, bedsheet, wall_clock, photo_frame, silver_coin, hair_dryer, electric_kettle, casserole_set, showpiece, sweets_box",
"category":"one of {categories}",
"brand":"brand if readable, else empty",
"colour":"main colour in plain English",
"size":"e.g. 5 L, 32 pieces, Queen, M, or empty",
"capacityLitres":number or null,
"pieces":number or null,
"quantity":number of identical units (default 1),
"condition":"sealed if in unopened packaging, new if unused, used if clearly used",
"priceMin":typical Indian retail price low end in rupees (integer),
"priceMax":high end in rupees (integer),
"confidence":0 to 1,
"missing":["fields you could not see, e.g. capacityLitres"]}}],
"questions":[{{"field":"capacityLitres","question":"short friendly Hinglish question, e.g. Yeh cooker kitne litre ka hai?"}}]}}

Rules: one entry per distinct item (a combo pack is one item with pieces). If the price is not visible, give a typical Indian range for that kind of item. Ask at most 2 questions, and only about things that change sorting: capacity, size, sealed or opened, brand of electronics."""

DICTATION_PROMPT = """The couple said this (Hindi, English or Hinglish; may be in Devanagari): "{text}"
Known relatives: {people}

Return JSON: {{"itemName":"","itemType":"snake_case or empty","giverName":"as they said it, e.g. Bua ji","relation":"e.g. bua, mausi, friend, or empty",
"personId":"id from the known list only if it clearly matches, else empty","quantity":1,"condition":"sealed/new/used or empty","notes":""}}"""

ROOM_SYSTEM = "You look at photos of an Indian home to help a newly married couple decide which wedding gifts to keep. Reply with JSON only, no markdown."

ROOM_PROMPT = """These photos show the couple's {room}. They described it: "{description}"

Return JSON exactly like:
{{"area":"one of kitchen, wardrobe, living, bedroom, store, bathroom",
"summary":"1-2 friendly Hinglish sentences about the space",
"storage":[{{"spot":"e.g. top shelf, lower cabinet","free":"none, some or plenty"}}],
"itemsSeen":[{{"itemType":"snake_case","name":"","category":"one of {categories}","colour":"","count":1}}],
"wallColours":["plain colour names"],
"colourIdeas":["2-3 short Hinglish ideas to make the room look nicer with colour or decor"],
"questions":["exactly 3 short Hinglish questions whose answers help decide which gifts to keep, e.g. about free space or what they still lack"]}}

List only items that matter for wedding gifts: appliances, cookware, dinner sets, clothes (type + colour), linen, decor."""

LISTING_PROMPT = """Write a resale listing for this unused item for an Indian classifieds site.
Item: {item}
Return JSON: {{"title":"max 60 characters","description":"3-4 short lines: condition, what is included, pickup area","price":asking price in rupees as an integer (about 60-75% of the new price if sealed)}}
Never say it was a wedding gift or who gave it."""


# ------------------------------------------------------------------ Bedrock

class BedrockTasks:
    def __init__(self, model_id, region):
        import boto3
        from botocore.config import Config

        self.model_id = model_id
        self.client = boto3.client("bedrock-runtime", region_name=region,
                                   config=Config(read_timeout=120, retries={"max_attempts": 2, "mode": "standard"}))

    def converse(self, system, content, max_tokens=1500, temperature=0.3):
        res = self.client.converse(
            modelId=self.model_id,
            system=[{"text": system}],
            messages=[{"role": "user", "content": content}],
            inferenceConfig={"maxTokens": max_tokens, "temperature": temperature},
        )
        blocks = res["output"]["message"]["content"]
        return "".join(b.get("text", "") for b in blocks)

    def ask_json(self, system, prompt, images=()):
        content = [{"image": {"format": fmt, "source": {"bytes": data}}} for data, fmt in images]
        content.append({"text": prompt})
        try:
            return extract_json(self.converse(system, content))
        except (AIError, json.JSONDecodeError):
            content[-1] = {"text": prompt + "\n\nReturn ONLY valid JSON. No other text."}
            try:
                return extract_json(self.converse(system, content, temperature=0.1))
            except (AIError, json.JSONDecodeError) as exc:
                raise AIError("The AI reply could not be read. Try again.") from exc

    def analyze_gift(self, images, note=""):
        raw = self.ask_json(GIFT_SYSTEM, GIFT_PROMPT.format(note=note or "-", categories=", ".join(catalog.CATEGORIES)), images)
        items = [clean_item(i) for i in raw.get("items") or [] if isinstance(i, dict)]
        return {"items": items[:4] or [clean_item({"name": "Gift"})], "questions": clean_questions(raw.get("questions"), 2)}

    def parse_dictation(self, text, people):
        known = json.dumps([{"id": p["id"], "name": p.get("name"), "relation": p.get("relation")} for p in people][:40], ensure_ascii=False)
        raw = self.ask_json(GIFT_SYSTEM, DICTATION_PROMPT.format(text=text, people=known))
        return clean_dictation(raw, people)

    def analyze_room(self, images, description, room_name):
        raw = self.ask_json(ROOM_SYSTEM, ROOM_PROMPT.format(room=room_name or "room", description=description or "-",
                                                             categories=", ".join(catalog.CATEGORIES)), images)
        return clean_room(raw, room_name)

    def write_listing(self, gift):
        item = {k: gift.get(k) for k in ("name", "brand", "colour", "size", "capacityLitres", "pieces", "condition", "priceMin", "priceMax")}
        raw = self.ask_json(GIFT_SYSTEM, LISTING_PROMPT.format(item=json.dumps(item, ensure_ascii=False)))
        return clean_listing(raw, gift)


def clean_dictation(raw, people):
    raw = raw or {}
    ids = {p["id"] for p in people}
    pid = raw.get("personId") if raw.get("personId") in ids else ""
    if not pid and raw.get("giverName"):
        wanted = raw["giverName"].strip().lower()
        for p in people:
            if (p.get("name") or "").strip().lower() == wanted:
                pid = p["id"]
    return {
        "itemName": str(raw.get("itemName") or "")[:80],
        "itemType": norm_type(raw.get("itemType")) if raw.get("itemType") else "",
        "giverName": str(raw.get("giverName") or "")[:60],
        "relation": str(raw.get("relation") or "")[:30],
        "personId": pid,
        "quantity": _num(raw.get("quantity"), int) or 1,
        "condition": raw.get("condition") if raw.get("condition") in ("sealed", "new", "used") else "",
        "notes": str(raw.get("notes") or "")[:200],
    }


def clean_listing(raw, gift):
    from .rules import price_mid

    price = _num((raw or {}).get("price"), int) or int(price_mid(gift) * 0.65)
    return {
        "title": str((raw or {}).get("title") or gift.get("name") or "Item for sale")[:60],
        "description": str((raw or {}).get("description") or "")[:600],
        "price": price,
    }


# ------------------------------------------------------------------ mock

MOCK_ITEMS = [
    {"name": "Prestige pressure cooker 5 L", "itemType": "pressure_cooker", "category": "cookware", "brand": "Prestige", "colour": "silver",
     "size": "5 L", "capacityLitres": 5, "condition": "sealed", "priceMin": 1800, "priceMax": 2600, "confidence": 0.9},
    {"name": "Mixer grinder, 3 jars", "itemType": "mixer_grinder", "category": "kitchen_appliance", "brand": "Bajaj", "colour": "white",
     "size": "750 W", "pieces": 3, "condition": "sealed", "priceMin": 3000, "priceMax": 4500, "confidence": 0.85},
    {"name": "Dyson hair dryer", "itemType": "hair_dryer", "category": "personal_care", "brand": "Dyson", "colour": "fuchsia",
     "condition": "sealed", "priceMin": 32000, "priceMax": 40000, "confidence": 0.8},
    {"name": "Blue cotton kurti", "itemType": "kurti", "category": "clothing", "colour": "blue", "size": "M",
     "condition": "new", "priceMin": 700, "priceMax": 1400, "confidence": 0.8},
    {"name": "Dinner set, 32 pieces", "itemType": "dinner_set", "category": "dinnerware", "brand": "Cello", "colour": "white",
     "size": "32 pieces", "pieces": 32, "condition": "sealed", "priceMin": 2500, "priceMax": 4000, "confidence": 0.85},
    {"name": "Silver coin, 10 g", "itemType": "silver_coin", "category": "jewellery", "colour": "silver", "condition": "new",
     "priceMin": 1100, "priceMax": 1500, "confidence": 0.9},
    {"name": "Wall clock", "itemType": "wall_clock", "category": "decor", "colour": "gold", "condition": "sealed",
     "priceMin": 600, "priceMax": 1500, "confidence": 0.75},
    {"name": "Pressure cooker 3 L", "itemType": "pressure_cooker", "category": "cookware", "brand": "Hawkins", "colour": "silver",
     "size": "3 L", "capacityLitres": 3, "condition": "sealed", "priceMin": 1300, "priceMax": 1900, "confidence": 0.85},
]

KEYWORDS = [
    ("3 l", 7), ("3l", 7), ("3 litre", 7),
    ("cooker", 0), ("कुकर", 0), ("mixie", 1), ("mixer", 1), ("मिक्सी", 1), ("dyson", 2), ("dryer", 2), ("kurti", 3), ("कुर्ती", 3),
    ("dinner", 4), ("silver", 5), ("coin", 5), ("chandi", 5), ("clock", 6), ("ghadi", 6),
]


class MockTasks:
    """Predictable answers so the whole app works with no AWS account."""

    def analyze_gift(self, images, note=""):
        text = (note or "").lower()
        index = None
        for word, i in KEYWORDS:
            if word in text:
                index = i
                break
        if index is None:
            digest = hashlib.sha1(b"".join(data[:2048] for data, _ in images) or text.encode()).hexdigest()
            index = int(digest[:6], 16) % len(MOCK_ITEMS)
        item = clean_item(MOCK_ITEMS[index])
        questions = []
        if item["itemType"] == "mixer_grinder":
            questions.append({"field": "condition", "question": "Dabba khula hai ya abhi bhi sealed hai?"})
        if item["itemType"] == "kurti":
            questions.append({"field": "size", "question": "Kurti ka size kya hai, aapko fit aayegi?"})
        return {"items": [item], "questions": questions}

    def parse_dictation(self, text, people):
        t = (text or "").strip()
        giver, item = "", ""
        m = re.search(r"(.+?)\s+(?:ne|ने)\s+(?:diya|दिया|di|दी|gift)", t, re.I)
        if m:
            words = m.group(1).split()
            giver = " ".join(words[-2:]) if len(words) >= 2 and words[-1].lower() in ("ji", "जी") else (words[-1] if words else "")
            before = " ".join(words[:-2] if giver.count(" ") else words[:-1])
            item = re.sub(r"^(yeh|ye|this|यह|ये)\s+", "", before, flags=re.I).strip()
        else:
            m = re.search(r"(?:from|by)\s+(.+)$", t, re.I)
            if m:
                giver = m.group(1).strip()
        return clean_dictation({"itemName": item, "giverName": giver.strip(" .,!"), "quantity": 1}, people)

    def analyze_room(self, images, description, room_name):
        area = _area_from_name(room_name + " " + (description or ""))
        presets = {
            "kitchen": {
                "summary": "Kitchen chhota par neat hai. Upar wali shelf khaali hai, neeche ki cabinet full.",
                "storage": [{"spot": "top shelf", "free": "plenty"}, {"spot": "lower cabinet", "free": "none"}],
                "itemsSeen": [{"itemType": "pressure_cooker", "name": "Pressure cooker 3 L", "category": "cookware", "count": 1},
                              {"itemType": "mixer_grinder", "name": "Old mixer grinder", "category": "kitchen_appliance", "count": 1}],
                "wallColours": ["cream", "light grey"],
                "colourIdeas": ["Mint green tiles ya backsplash sticker se kitchen fresh lagega.", "Steel ke dabbon ke saath ek rani pink jar, bas ek!"],
                "questions": ["Upar wali shelf tak aaram se haath pahunchta hai?", "Ghar mein abhi microwave ya OTG hai?", "Roz kitne logon ka khana banta hai?"],
            },
            "wardrobe": {
                "summary": "Almirah almost full hai. Ek drawer khaali dikh raha hai.",
                "storage": [{"spot": "hanging section", "free": "none"}, {"spot": "bottom drawer", "free": "some"}],
                "itemsSeen": [{"itemType": "kurti", "name": "Blue kurti", "category": "clothing", "colour": "blue", "count": 3},
                              {"itemType": "saree", "name": "Saree", "category": "clothing", "colour": "red", "count": 4}],
                "wallColours": ["white"],
                "colourIdeas": ["Kapde colour ke hisaab se lagao, almirah double bada lagega.", "Ek pastel shelf liner, bas itna kaafi hai."],
                "questions": ["Kya aap blue kurti phir bhi pehnoge, ya teen kaafi hain?", "Sarees kitni baar pehenti ho saal mein?", "Bed ke neeche storage hai?"],
            },
        }
        preset = presets.get(area, {
            "summary": "Room mein thodi jagah hai, decor kam hai.",
            "storage": [{"spot": "side shelf", "free": "some"}],
            "itemsSeen": [{"itemType": "wall_clock", "name": "Wall clock", "category": "decor", "count": 1},
                          {"itemType": "showpiece", "name": "Showpieces", "category": "decor", "count": 2}],
            "wallColours": ["beige"],
            "colourIdeas": ["Ek deep green wall aur do brass lamps, room turant classy.", "Cushions ek hi colour family mein rakho."],
            "questions": ["Deewar pe aur clock lagane ki jagah hai?", "Showpieces pasand hain ya clutter lagte hain?", "Guests kitni baar aate hain?"],
        })
        return clean_room(dict(preset, area=area), room_name)

    def write_listing(self, gift):
        from .rules import price_mid

        return clean_listing({
            "title": f"{gift.get('name')} ({'sealed' if gift.get('condition') == 'sealed' else 'unused'})",
            "description": "Bilkul naya, box ke saath.\nKabhi use nahi kiya.\nPickup from my area, cash or UPI.",
            "price": int(price_mid(gift) * (0.7 if gift.get("condition") == "sealed" else 0.6)),
        }, gift)


_tasks = None


def get_tasks():
    global _tasks
    if _tasks is None:
        s = config.settings
        _tasks = BedrockTasks(s.model_id, s.region) if s.is_aws_ai else MockTasks()
    return _tasks


def reset():
    global _tasks
    _tasks = None
