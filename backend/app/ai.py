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


def _item_type(d):
    """The kind of thing. Models sometimes put the category ('cookware') here; the name then decides."""
    from .rules import _known_types

    by_type, by_name = norm_type(d.get("itemType") or ""), norm_type(d.get("name") or "")
    known = _known_types()
    if by_type in known:
        return by_type
    if by_name in known:
        return by_name
    if by_type and by_type not in catalog.CATEGORIES and by_type not in ("item", "other", "gift"):
        return by_type
    return by_name or by_type or "item"


def clean_item(d):
    d = d or {}
    item_type = _item_type(d)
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
                "condition": it.get("condition") if it.get("condition") in ("good", "old", "worn") else "good",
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
"itemType":"the kind of thing in snake_case, never the category, e.g. pressure_cooker, mixer_grinder, dinner_set, glass_set, saree, kurti, bedsheet, wall_clock, table_lamp, photo_frame, silver_coin, hair_dryer, electric_kettle, iron, microwave, bluetooth_speaker, casserole_set, showpiece, sweets_box",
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

Rules: one entry per distinct item (a combo pack is one item with pieces). If the price is not visible, give a typical Indian range for that kind of item.
Ask at most 2 questions, and only these: litres for a pressure cooker (field capacityLitres), pieces for a dinner or glass set (field pieces), sealed or opened (field condition), size for clothes (field size). Never ask litres for anything else.
Never ask about anything the note already says. The note is spoken and may be in Devanagari: it wins over the photo for brand, size and capacity.
Write every value in English letters, never Devanagari."""

DICTATION_PROMPT = """The couple said this (Hindi, English or Hinglish; may be in Devanagari): "{text}"
Relatives already in the app (for spelling only): {people}

Return JSON: {{"itemName":"short English name, e.g. Prestige pressure cooker 5 L","itemType":"snake_case kind of thing, e.g. pressure_cooker, or empty","giverName":"the giver's name or relation exactly as said, same words and script, without words like dost/friend/office ke/padosi, e.g. बुआ जी, Sharma uncle, कुणाल, भैया (do not translate भैया to Brother)","relation":"e.g. bua, mausi, friend, colleague, neighbour, or empty",
"quantity":1,"condition":"sealed/new/used or empty","notes":""}}
condition: sealed = box never opened (sealed, pack, packed); new = opened but unused (khula, unused); used = used before.
If nobody is named as the giver, giverName is empty."""

ROOM_SYSTEM = "You look at photos of an Indian home to help a newly married couple decide which wedding gifts to keep. Reply with JSON only, no markdown."

ROOM_PROMPT = """These photos show the couple's {room}. They described it: "{description}"
Everything they describe counts as seen, even if it is not in the photo. Mark condition old or worn when they say purana, ghis gaya, kaam nahi karta, old.
Hindi may be in Devanagari; write every value in English letters.

Return JSON exactly like:
{{"area":"one of kitchen, wardrobe, living, bedroom, store, bathroom",
"summary":"1-2 friendly Hinglish sentences about the space",
"storage":[{{"spot":"e.g. top shelf, lower cabinet","free":"none, some or plenty"}}],
"itemsSeen":[{{"itemType":"snake_case","name":"","category":"one of {categories}","colour":"","count":1,"condition":"good, old or worn"}}],
"wallColours":["plain colour names"],
"colourIdeas":["2-3 short Hinglish ideas to make the room look nicer with colour or decor"],
"questions":["exactly 3 short Hinglish questions whose answers help decide which gifts to keep, e.g. about free space or what they still lack"]}}

List only items that matter for wedding gifts: appliances, cookware, dinner sets, clothes (type + colour), linen, decor."""

ROOM_ANSWERS_PROMPT = """The couple answered questions about their {room}.
{qa}

Return JSON: {{"needs":["snake_case item types they say they do NOT have but would use"],
"have":[{{"itemType":"snake_case","name":"","category":"one of {categories}","colour":"","count":1,"condition":"good, old or worn"}}],
"space":"none, some or plenty if they said how much free space there is, else null"}}
Only include what the answers clearly say."""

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
        known = json.dumps([p.get("name") for p in people][:40], ensure_ascii=False)
        raw = self.ask_json(GIFT_SYSTEM, DICTATION_PROMPT.format(text=text, people=known))
        return clean_dictation(raw, people)

    def analyze_room(self, images, description, room_name):
        raw = self.ask_json(ROOM_SYSTEM, ROOM_PROMPT.format(room=room_name or "room", description=description or "-",
                                                             categories=", ".join(catalog.CATEGORIES)), images)
        return clean_room(raw, room_name)

    def room_answers(self, room_name, qa):
        text = "\n".join(f"Q: {q}\nA: {a}" for q, a in qa if a)
        if not text:
            return {"needs": [], "have": [], "space": None}
        raw = self.ask_json(ROOM_SYSTEM, ROOM_ANSWERS_PROMPT.format(room=room_name or "room", qa=text,
                                                                      categories=", ".join(catalog.CATEGORIES)))
        return clean_room_answers(raw)

    def write_listing(self, gift):
        item = {k: gift.get(k) for k in ("name", "brand", "colour", "size", "capacityLitres", "pieces", "condition", "priceMin", "priceMax")}
        raw = self.ask_json(GIFT_SYSTEM, LISTING_PROMPT.format(item=json.dumps(item, ensure_ascii=False)))
        return clean_listing(raw, gift)


def name_key(name):
    """'Bua ji', 'buaji', 'बुआ जी' -> 'bua'. Used to match a spoken name to someone already in the family list."""
    from .translit import roman

    t = re.sub(r"[^a-z ]+", "", roman(name or "").lower())
    t = re.sub(r"\b(ji|jee)\b", "", t).replace(" ", "")
    return t[:-2] if len(t) > 4 and t.endswith("ji") else t


def match_person(name, people):
    """Only an exact match (after spelling clean-up) counts: 'Rohan' is never 'Kunal' just because both are friends."""
    key = name_key(name)
    if not key:
        return ""
    for p in people:
        if name_key(p.get("name")) == key:
            return p["id"]
    return ""


def clean_dictation(raw, people):
    from .translit import tidy_name

    raw = raw or {}
    giver = tidy_name(str(raw.get("giverName") or ""))
    giver = re.sub(r"^((office|best|close|school|college)\s+)?(dost|friend|colleague|padosi|neighbour|neighbor)\s+(?=\S)", "", giver, flags=re.I)
    raw["giverName"] = giver
    pid = match_person(giver, people)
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


def clean_room_answers(raw):
    raw = raw or {}
    have = clean_room({"itemsSeen": raw.get("have") or []})["itemsSeen"]
    space = raw.get("space") if raw.get("space") in ("none", "some", "plenty") else None
    needs = [norm_type(n) for n in raw.get("needs") or [] if isinstance(n, str)][:10]
    return {"needs": needs, "have": have, "space": space}


ANSWER_WORDS = [
    (("microwave", "माइक्रोवेव"), "microwave", "kitchen_appliance"),
    (("otg", "oven"), "otg", "kitchen_appliance"),
    (("mixer", "mixie", "मिक्सी"), "mixer_grinder", "kitchen_appliance"),
    (("cooker", "कुकर"), "pressure_cooker", "cookware"),
    (("dinner", "plates", "बर्तन"), "dinner_set", "dinnerware"),
    (("kettle",), "electric_kettle", "kitchen_appliance"),
    (("iron", "press"), "iron", "electronics"),
    (("bedsheet", "chaadar", "चादर"), "bedsheet", "home_linen"),
    (("clock", "ghadi", "घड़ी"), "wall_clock", "decor"),
    (("kurti", "कुर्ती"), "kurti", "clothing"),
    (("saree", "sari", "साड़ी"), "saree", "clothing"),
]
NO_WORDS = ("nahi", "nahin", "nai", " no", "no ", "नहीं", "nope", "not")
YES_WORDS = ("haan", "han", "yes", "hai", "हाँ", "हां", "है")


def room_answers_rules(qa):
    """No-AI reading of yes/no answers about things and space."""
    needs, have, space = [], [], None
    for q, a in qa:
        ql, al = f" {q.lower()} ", f" {(a or '').lower()} "
        if not a:
            continue
        negative = any(w in al for w in NO_WORDS)
        positive = not negative and any(w in al for w in YES_WORDS)
        in_answer = [x for x in ANSWER_WORDS if any(w in al for w in x[0])]
        for words, item_type, category in in_answer or ANSWER_WORDS:
            if any(w in ql or w in al for w in words):
                if negative:
                    needs.append(item_type)
                elif positive:
                    have.append({"itemType": item_type, "name": item_type.replace("_", " "), "category": category, "count": 1, "condition": "good"})
        if any(w in ql for w in ("jagah", "space", "shelf", "khaali", "जगह")):
            if any(w in al for w in ("kaafi", "bahut", "plenty", "lots", "khaali")):
                space = "plenty"
            elif negative:
                space = "none"
            elif positive:
                space = "some"
    return {"needs": needs, "have": clean_room({"itemsSeen": have})["itemsSeen"], "space": space}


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


# Local mock only: read the spoken note with simple rules, so the app is usable without AWS.
MOCK_TYPES = [
    (("casserole", "hot pot", "कैसरोल"), "casserole_set", "cookware", "Casserole set"),
    (("pressure cooker", "cooker", "कुकर"), "pressure_cooker", "cookware", "Pressure cooker"),
    (("mixer", "mixie", "मिक्सर", "मिक्सी"), "mixer_grinder", "kitchen_appliance", "Mixer grinder"),
    (("dinner set", "dinner", "crockery", "डिनर"), "dinner_set", "dinnerware", "Dinner set"),
    (("microwave", "माइक्रोवेव"), "microwave", "kitchen_appliance", "Microwave"),
    (("kettle", "केतली"), "electric_kettle", "kitchen_appliance", "Electric kettle"),
    (("hair dryer", "dryer", "ड्रायर"), "hair_dryer", "personal_care", "Hair dryer"),
    (("iron", "प्रेस", "आयरन"), "iron", "electronics", "Steam iron"),
    (("speaker", "स्पीकर"), "bluetooth_speaker", "electronics", "Bluetooth speaker"),
    (("wall clock", "clock", "घड़ी", "ghadi"), "wall_clock", "decor", "Wall clock"),
    (("lamp", "लैंप"), "table_lamp", "decor", "Table lamp"),
    (("bedsheet", "chaadar", "चादर"), "bedsheet", "home_linen", "Double bedsheet"),
    (("saree", "sari", "साड़ी", "साडी"), "saree", "clothing", "Saree"),
    (("kurti", "कुर्ती"), "kurti", "clothing", "Kurti"),
    (("glass", "ग्लास"), "glass_set", "dinnerware", "Glass set"),
    (("silver", "chandi", "चाँदी", "चांदी", "सिक्का", "coin"), "silver_coin", "jewellery", "Silver coin"),
    (("kaju", "katli", "mithai", "sweets", "काजू", "मिठाई", "लड्डू"), "sweets_box", "sweets_food", "Kaju katli box"),
    (("dry fruit", "मेवा"), "dry_fruits", "sweets_food", "Dry fruits box"),
]
MOCK_BRANDS = ["La Opala", "Bombay Dyeing", "Prestige", "Hawkins", "Pigeon", "Bajaj", "Philips", "Cello", "Milton", "Ajanta",
               "LG", "Samsung", "JBL", "Dyson", "Borosil", "Morphy Richards", "Havells", "Kent", "Sony", "Bose",
               "Tanishq", "Butterfly", "Wonderchef", "Vega", "Syska", "Boat", "Croma", "Godrej", "Whirlpool", "Panasonic"]
BRAND_SOUNDS = {"शैलो": "Cello", "सेलो": "Cello", "shallo": "Cello", "प्रेस्टीज": "Prestige", "हॉकिन्स": "Hawkins",
                "पिजन": "Pigeon", "बजाज": "Bajaj", "फिलिप्स": "Philips", "मिल्टन": "Milton", "डायसन": "Dyson", "बोरोसिल": "Borosil"}


def brand_in_text(text):
    """A brand the couple said out loud ('Milton ka casserole'), which beats what a photo seems to show."""
    t = (text or "").lower()
    for b in sorted(MOCK_BRANDS, key=len, reverse=True):
        if re.search(rf"(?<![a-z]){re.escape(b.lower())}(?![a-z])", t):
            return b
    return next((b for k, b in BRAND_SOUNDS.items() if k in t), "")


def price_for(item_type, brand, lo=None, hi=None):
    """Typical price range, lifted for premium and luxury brands."""
    guide = catalog.PRICE_GUIDE.get(norm_type(item_type))
    lo, hi = (guide if guide else (lo or 800, hi or 2500))
    b = (brand or "").lower()
    if b in catalog.LUXURY_BRANDS:
        return int(lo * 8), int(hi * 10)
    if b in catalog.PREMIUM_BRANDS:
        return int(lo * 1.3), int(hi * 1.3)
    return int(lo), int(hi)
MOCK_COLOURS = {"red": "red", "लाल": "red", "blue": "blue", "नीली": "blue", "नीला": "blue", "green": "green", "हरी": "green",
                "pink": "pink", "गुलाबी": "pink", "white": "white", "सफ़ेद": "white", "black": "black", "काला": "black", "gold": "gold"}


def mock_item_from_note(note):
    from .voice import extract_answer, _number

    text = (note or "").lower()
    found = next(((t, c, n) for words, t, c, n in MOCK_TYPES if any(w in text for w in words)), None)
    if not found:
        return None
    item_type, category, name = found
    brand = next((b for b in MOCK_BRANDS if b.lower() in text), "")
    colour = next((v for k, v in MOCK_COLOURS.items() if k in text), "")
    cap = None
    for m in re.finditer(r"([\w\u0900-\u097F.]+)\s*(?:litre|liter|लीटर|ltr|l\b)", text):
        cap = cap or _number(m.group(1))
    pieces = None
    for m in re.finditer(r"([\w\u0900-\u097F]+)\s*(?:pieces|piece|pcs|jar|jars|glass|ग्लास|पीस|जार)", text):
        pieces = pieces or _number(m.group(1))
    guide = catalog.PRICE_GUIDE.get(item_type, (800, 2500))
    lo, hi = guide
    if brand.lower() in catalog.LUXURY_BRANDS:
        lo, hi = lo * 8, hi * 10
    elif brand.lower() in catalog.PREMIUM_BRANDS:
        lo, hi = int(lo * 1.3), int(hi * 1.3)
    if pieces and item_type == "dinner_set":
        lo, hi = int(lo * pieces / 30), int(hi * pieces / 30)
    label = " ".join(x for x in [colour.title() if category == "clothing" else "", brand, name.lower() if brand else name,
                                 f"{cap:g} L" if cap else "", f"{int(pieces)} pieces" if pieces and item_type != "glass_set" else ""] if x)
    return {"name": label[:1].upper() + label[1:], "itemType": item_type, "category": category, "brand": brand, "colour": colour,
            "capacityLitres": cap, "pieces": int(pieces) if pieces else None, "condition": extract_answer("condition", note) or "",
            "priceMin": lo, "priceMax": hi, "confidence": 0.7}


OLD_WORDS = r"purana|purani|purane|पुराना|पुरानी|पुराने|\bold\b|ghis|घिस|kharab|ख़राब|खराब|kaam nahi|नहीं चलता|tuta|टूटा"


def items_from_description(description):
    """What the couple said is in the room: 'do laal saree', 'ek purana 3 litre cooker jo ghis gaya'."""
    from .voice import _number

    said = []
    for part in re.split(r"\s+(?:और|aur|and)\s+|[,।.;]", description or ""):
        found = mock_item_from_note(part.replace("साड़ियाँ", "साड़ी").replace("कुर्तियाँ", "कुर्ती").replace("sarees", "saree"))
        if not found:
            continue
        words = part.strip().split()
        count = next((n for n in (_number(w) for w in words[:3]) if n and n < 50), None)
        if found.get("capacityLitres") and count == found["capacityLitres"]:
            count = None
        old = re.search(OLD_WORDS, part.lower())
        said.append({"itemType": found["itemType"], "name": found["name"], "category": found["category"],
                     "colour": found["colour"], "count": int(count or 1), "condition": "worn" if old else "good"})
    return said


def space_from_text(text):
    """'jagah bahut kam hai' -> none, 'upar ki shelf khaali hai' -> some, 'kaafi jagah hai' -> plenty."""
    t = (text or "").lower()
    if re.search(r"jagah\s*(nahi|nahin|bilkul nahi|bahut kam|kam)|जगह\s*(नहीं|बहुत कम|कम)|no space|full hai|bhar gay|भर गय|भरी", t):
        return "none"
    if re.search(r"kaafi jagah|kafi jagah|bahut jagah|काफ़ी जगह|काफी जगह|बहुत जगह|lots of space|plenty", t):
        return "plenty"
    if re.search(r"khaali|khali|खाली|empty|jagah hai|जगह है", t):
        return "some"
    return None


def merge_said_items(analysis, description):
    """Make the spoken description count even when the photo or the model missed it."""
    seen = analysis.setdefault("itemsSeen", [])
    for s in items_from_description(description):
        match = next((i for i in seen if norm_type(i.get("itemType")) == s["itemType"]
                      and (not s["colour"] or not i.get("colour") or i["colour"].lower() == s["colour"])), None)
        if match:
            if s["condition"] != "good":
                match["condition"] = s["condition"]
            match["count"] = max(int(match.get("count") or 1), s["count"])
            match["colour"] = match.get("colour") or s["colour"]
        else:
            seen.append(s)
    said_space = space_from_text(description)
    if said_space:
        analysis["spaceSaid"] = said_space
    return analysis


class MockTasks:
    """Predictable answers so the whole app works with no AWS account."""

    def analyze_gift(self, images, note=""):
        from_note = mock_item_from_note(note)
        if from_note:
            item = clean_item(from_note)
            if not from_note["condition"]:
                item["condition"] = ""
            questions = []
            if not from_note["condition"] and item["category"] not in ("sweets_food", "jewellery"):
                questions.append({"field": "condition", "question": "Dabba khula hai ya abhi bhi sealed hai?"})
            if item["itemType"] == "pressure_cooker" and not item["capacityLitres"]:
                questions.append({"field": "capacityLitres", "question": "Yeh cooker kitne litre ka hai?"})
            return {"items": [item], "questions": questions}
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
            segment = re.split(r"[,।.!?]", m.group(1))[-1].strip()
            words = segment.split() if 0 < len(segment.split()) <= 4 else m.group(1).split()
            suffix = ("ji", "जी", "uncle", "aunty", "anti", "bhaiya", "didi", "भैया", "दीदी")
            giver = " ".join(words[-2:]) if len(words) >= 2 and words[-1].lower() in suffix else (words[-1] if words else "")
            before = " ".join(words[:-2] if giver.count(" ") else words[:-1])
            item = re.sub(r"^(yeh|ye|this|यह|ये)\s+", "", before, flags=re.I).strip()
        else:
            m = re.search(r"given by\s+(?:my\s+)?(?:(?:office|best|close)\s+)?(?:friend|colleague|dost|neighbour)?\s*([A-Za-z]+(?:\s+(?:ji|uncle|aunty))?)", t, re.I) or re.search(r"(?:from|by)\s+(?:my\s+)?(?:(?:office|best|close)\s+)?(?:friend|colleague|dost|neighbour)?\s*([A-Za-z]+(?:\s+(?:ji|uncle|aunty))?)", t, re.I)
            if m:
                giver = m.group(1).strip()
        from .translit import roman

        giver = roman(giver)
        giver = re.sub(r"^(dost|friend|padosi|office)\s+(?=\S)", "", giver, flags=re.I)
        giver = re.sub(r"^.*\b(wali|wale|vali|vale|vala|wala|ke|ki)\s+(?=\S)", "", giver, flags=re.I)
        return clean_dictation({"itemName": item, "giverName": giver.strip(" .,!"), "quantity": 1}, people)

    def analyze_room(self, images, description, room_name):
        area = _area_from_name(room_name + " " + (description or ""))
        presets = {
            "kitchen": {
                "summary": "Kitchen chhota par neat hai. Upar wali shelf khaali hai, neeche ki cabinet full.",
                "storage": [{"spot": "top shelf", "free": "plenty"}, {"spot": "lower cabinet", "free": "none"}],
                "itemsSeen": [{"itemType": "pressure_cooker", "name": "Purana cooker 3 L", "category": "cookware", "count": 1, "condition": "worn"},
                              {"itemType": "mixer_grinder", "name": "Purana mixer grinder", "category": "kitchen_appliance", "count": 1, "condition": "old"}],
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

    def room_answers(self, room_name, qa):
        return room_answers_rules(qa)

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
