"""The decisions. Code decides; the AI only describes items and phrases things.

decide_all()          keep / regift / sell / donate for every gift in the pile
suggest_for_event()   which gift from the pile to take to an event
value_notes()         rupees per litre / per piece for comparable items
"""
import re

from . import catalog

ALIASES = {
    "mixie": "mixer_grinder",
    "mixer": "mixer_grinder",
    "mixer_grinder_set": "mixer_grinder",
    "cooker": "pressure_cooker",
    "pressure_cooker_set": "pressure_cooker",
    "dinnerset": "dinner_set",
    "dinner_set_set": "dinner_set",
    "bed_sheet": "bedsheet",
    "bedsheet_set": "bedsheet",
    "kettle": "electric_kettle",
    "dryer": "hair_dryer",
    "hairdryer": "hair_dryer",
    "clock": "wall_clock",
    "frame": "photo_frame",
    "lamp": "table_lamp",
    "sari": "saree",
}

ACTIVE = {"unsorted", "keep", "regift", "sell", "donate"}
# Everyday things a home needs one of, whatever the shelf space.
ESSENTIAL = {"pressure_cooker", "mixer_grinder", "iron", "electric_kettle", "bedsheet", "towel_set", "tiffin", "water_bottle_set", "microwave"}
DURABLE = {"kitchen_appliance", "cookware", "dinnerware", "home_linen", "decor", "electronics"}
AREA_LABEL = {"kitchen": "Kitchen", "wardrobe": "Almirah", "living": "Living room", "store": "Store room", "bathroom": "Bathroom"}


ALIASES.update({
    "steam_iron": "iron", "dry_iron": "iron", "clothes_iron": "iron", "silk_saree": "saree", "banarasi_saree": "saree",
    "speaker": "bluetooth_speaker", "portable_speaker": "bluetooth_speaker", "wireless_speaker": "bluetooth_speaker",
    "microwave_oven": "microwave", "tumbler_set": "glass_set", "glasses": "glass_set", "water_bottles": "water_bottle_set",
    "bottle_set": "water_bottle_set", "lunch_box": "tiffin", "mithai": "sweets_box", "mithai_box": "sweets_box",
    "sweets": "sweets_box", "dry_fruit_box": "dry_fruits", "dryfruits": "dry_fruits", "bed_cover": "bedsheet",
    "double_bedsheet": "bedsheet", "casserole": "casserole_set", "hot_case": "casserole_set", "dinnerware_set": "dinner_set",
    "crockery_set": "dinner_set", "silver_coins": "silver_coin", "photo_frames": "photo_frame", "lamp_shade": "table_lamp",
})


def _known_types():
    return set(catalog.PRICE_GUIDE) | set(catalog.NEED_COUNT) | set(ALIASES.values())


def norm_type(value):
    """One name per kind of thing, so duplicates are found: 'prestige_pressure_cooker_5l' -> 'pressure_cooker'."""
    t = re.sub(r"[^a-z0-9]+", "_", (value or "").lower()).strip("_")
    if not t:
        return "item"
    if t in ALIASES:
        return ALIASES[t]
    known = _known_types()
    if t in known:
        return t
    padded = f"_{t}_"
    hits = [k for k in known if f"_{k}_" in padded]
    if hits:
        return max(hits, key=len)
    hits = [a for a in ALIASES if f"_{a}_" in padded]
    if hits:
        return ALIASES[max(hits, key=len)]
    return t


def rupees(n):
    n = int(round(n or 0))
    s = str(n)
    if len(s) <= 3:
        return s
    head, tail = s[:-3], s[-3:]
    parts = []
    while len(head) > 2:
        parts.insert(0, head[-2:])
        head = head[:-2]
    if head:
        parts.insert(0, head)
    return ",".join(parts) + "," + tail


def price_mid(gift):
    lo, hi = gift.get("priceMin"), gift.get("priceMax")
    if lo and hi:
        return (float(lo) + float(hi)) / 2
    if lo or hi:
        return float(lo or hi)
    guide = catalog.PRICE_GUIDE.get(norm_type(gift.get("itemType")))
    return (guide[0] + guide[1]) / 2 if guide else 1000.0


CLOTHES = {"saree", "kurti", "shirt", "dupatta", "lehenga", "suit", "sherwani", "kurta", "salwar_suit", "shawl", "stole"}
COLOURS = {"laal": "red", "lal": "red", "maroon": "red", "neela": "blue", "neeli": "blue", "navy": "blue", "hara": "green",
           "hari": "green", "peela": "yellow", "peeli": "yellow", "gulabi": "pink", "safed": "white", "kaala": "black", "kaali": "black"}


def _colour(value):
    c = (value or "").strip().lower().split()
    c = c[-1] if c else ""
    return COLOURS.get(c, c)


def group_key(gift):
    t = norm_type(gift.get("itemType") or gift.get("name"))
    if (gift.get("category") == "clothing" or t in CLOTHES) and gift.get("colour"):
        return f"{t}:{_colour(gift['colour'])}"
    return t


def household_size(profile):
    try:
        return max(1, int((profile or {}).get("householdSize") or 2))
    except (TypeError, ValueError):
        return 2


RELATIONS = {
    "bua": "bua", "buaji": "bua", "mausi": "mausi", "masi": "mausi", "chacha": "chacha", "chachi": "chachi",
    "mama": "mama", "mami": "mami", "tau": "tauji", "tauji": "tauji", "tai": "taiji", "nana": "nana", "nani": "nani",
    "dada": "dada", "dadi": "dadi", "bhaiya": "bhai", "bhai": "bhai", "didi": "behen", "jiju": "jija", "jija": "jija",
    "bhabhi": "bhabhi", "fufa": "fufa", "mausa": "mausa", "sasur": "sasur", "saas": "saas", "uncle": "uncle", "aunty": "aunty",
    "boss": "office", "sir": "office", "madam": "office", "colleague": "office", "dost": "dost", "friend": "dost",
}
CLOSE_RELATIONS = {"nana", "nani", "dada", "dadi", "bhai", "behen", "sasur", "saas"}


def guess_relation(name):
    """'Bua ji' -> ('bua', 'family'); 'Sharma uncle' -> ('uncle', 'family'); 'Office boss' -> ('office', 'office')."""
    words = [w for w in re.split(r"[^a-z]+", (name or "").lower()) if w]
    for w in words:
        if w in RELATIONS:
            rel = RELATIONS[w]
            closeness = "colleague" if rel == "office" else "friend" if rel == "dost" else "close" if rel in CLOSE_RELATIONS else "family"
            return rel, closeness
    return "", ""


WORN = {"old", "worn", "broken"}


def _owned_key(item):
    return group_key(item)


def owned_items(rooms):
    """Things the room scans found at home: {key: [{name, count, condition, room}]}."""
    groups = {}
    for room in rooms or []:
        for item in (room.get("analysis") or {}).get("itemsSeen", []) or []:
            try:
                n = max(0, int(item.get("count") or 1))
            except (TypeError, ValueError):
                n = 1
            groups.setdefault(_owned_key(item), []).append({
                "name": item.get("name") or norm_type(item.get("itemType")).replace("_", " "),
                "count": n,
                "condition": (item.get("condition") or "good").lower(),
                "room": room.get("name") or "",
                "category": item.get("category") or "other",
            })
    return groups


def owned_counts(rooms):
    return {k: sum(i["count"] for i in v) for k, v in owned_items(rooms).items()}


def area_space(rooms):
    """Free space per home area: none / some / plenty.

    The couple's own answer wins. Otherwise the spots the AI saw are combined:
    all plenty -> plenty, all none -> none, a mix -> some.
    """
    space = {}
    for room in rooms or []:
        analysis = room.get("analysis") or {}
        area = analysis.get("area") or room.get("area")
        if not area:
            continue
        override = (room.get("answers") or {}).get("space")
        if override in ("none", "some", "plenty"):
            space[area] = override
            continue
        seen = {spot.get("free") for spot in analysis.get("storage", []) or []} & {"none", "some", "plenty"}
        if not seen:
            continue
        combined = seen.pop() if len(seen) == 1 else "some"
        if area in space and space[area] != combined:
            combined = "some"
        space[area] = combined
    return space


def _people_map(people):
    return {p["id"]: p for p in people or [] if p.get("id")}


def _giver(gift, people_by_id):
    return people_by_id.get(gift.get("giverId")) or {"name": gift.get("giverName") or "", "closeness": gift.get("giverCloseness") or "other"}


def _r(code, text):
    return {"code": code, "text": text}


PER_PIECE = {"dinnerware", "cookware"}


def value_notes(items):
    """Rupees per litre (cookers) or per piece (dinner and glass sets): the price tag alone misleads."""
    notes = []
    with_cap = [g for g in items if g.get("capacityLitres")]
    if len(with_cap) >= 2:
        rated = sorted(((price_mid(g) / float(g["capacityLitres"]), g) for g in with_cap), key=lambda x: x[0])
        if rated[0][1] is not rated[-1][1]:
            notes.append("Har litre ka daam: " + ", ".join(f"{g.get('name')} ~₹{rupees(v)}" for v, g in rated)
                         + ". Mehenga matlab behtar nahi!")
    with_pieces = [g for g in items if g.get("pieces") and int(g["pieces"]) > 1 and g.get("category") in PER_PIECE
                   and not g.get("capacityLitres")]
    if len(with_pieces) >= 2:
        rated = sorted(((price_mid(g) / int(g["pieces"]), g) for g in with_pieces), key=lambda x: x[0])
        if rated[0][1] is not rated[-1][1]:
            notes.append("Har piece ka daam: " + ", ".join(f"{g.get('name')} ~₹{rupees(v)}" for v, g in rated) + ".")
    return notes


def _typical_price(gift):
    guide = catalog.PRICE_GUIDE.get(norm_type(gift.get("itemType")))
    return (guide[0] + guide[1]) / 2 if guide else 1500.0


def _keep_score(gift, profile, people_by_id):
    """How much worth keeping a gift is, compared with others of the same kind."""
    score = 0.0
    needs = {norm_type(n) for n in (profile or {}).get("needs", [])}
    if norm_type(gift.get("itemType")) in needs:
        score += 3
    if gift.get("condition") in ("sealed", "new"):
        score += 1
    if _giver(gift, people_by_id).get("closeness") == "close":
        score += 2
    cap, pieces = gift.get("capacityLitres"), gift.get("pieces")
    if cap:
        # Cookers and the like: value per litre, not price (a cheaper 5 L can beat a pricier one).
        score += min(3.0, 1000.0 / max(1.0, price_mid(gift) / float(cap)))
    elif pieces and int(pieces) > 1:
        # Sets: more pieces is more useful, and a better-quality set beats a cheap one.
        score += min(1.5, int(pieces) / 24.0) + min(1.5, price_mid(gift) / _typical_price(gift))
    else:
        score += min(2.0, price_mid(gift) / _typical_price(gift))
    if (gift.get("brand") or "").strip().lower() in catalog.PREMIUM_BRANDS:
        score += 0.5
    return score


def _why_better(win, lose, profile, people_by_id, for_winner=False):
    """Short reason why `win` is kept instead of `lose`, said on the loser's card or (for_winner) the winner's."""
    a, b, b_has = ("yeh", "doosra", "doosre mein") if for_winner else ("woh", "yeh", "isme")
    needs = {norm_type(n) for n in (profile or {}).get("needs", [])}
    giver = _giver(win, people_by_id)
    if giver.get("closeness") == "close" and _giver(lose, people_by_id).get("closeness") != "close":
        return f"{a} {giver.get('name')} ka diya hai, rakhna banta hai"
    cap_w, cap_l = win.get("capacityLitres"), lose.get("capacityLitres")
    if cap_w and cap_l:
        pw, pl = price_mid(win) / float(cap_w), price_mid(lose) / float(cap_l)
        if pw < pl:
            return f"{a} ₹{rupees(pw)} per litre padta hai, {b} ₹{rupees(pl)}"
    pc_w, pc_l = win.get("pieces"), lose.get("pieces")
    if pc_w and pc_l and int(pc_w) > int(pc_l):
        return f"{a} {int(pc_w)} pieces ka hai, {b_has} sirf {int(pc_l)}"
    if win.get("condition") == "sealed" and lose.get("condition") != "sealed":
        return f"{a} sealed hai, bilkul naya"
    if price_mid(win) > price_mid(lose) * 1.15:
        return f"{a} behtar quality ka hai (~₹{rupees(price_mid(win))} vs ~₹{rupees(price_mid(lose))})"
    if norm_type(win.get("itemType")) in needs:
        return f"ghar ko {a} chahiye tha"
    return ""


def _dispose(gift, giver, reasons):
    mid = price_mid(gift)
    category = gift.get("category") or "other"
    new = gift.get("condition") in ("sealed", "new", None, "")
    name = gift.get("name") or "Yeh gift"
    if giver.get("closeness") == "close" and giver.get("name"):
        reasons.append(_r("close_giver", f"{giver['name']} close family hain, bechna awkward hoga. Family circle ke bahar aage do."))
        return "regift"
    if category in ("clothing", "home_linen", "toys"):
        if new:
            reasons.append(_r("clothes_new", "Naya hai, kisi function mein aage de sakte ho."))
            return "regift"
        reasons.append(_r("clothes_used", "Kisi zaroorat-mand ke kaam aayega. Daan kar do."))
        return "donate"
    resale = category in ("kitchen_appliance", "electronics", "personal_care") and mid >= 3500
    if new and (mid >= 8000 or resale):
        reasons.append(_r("high_resale", f"{'Sealed' if gift.get('condition') == 'sealed' else 'Unused'} aur mehenga hai (~₹{rupees(mid)}). "
                                         f"OLX ya Quikr pe ~₹{rupees(mid * (0.7 if gift.get('condition') == 'sealed' else 0.6))} mil sakte hain."))
        return "sell"
    if mid < 500:
        reasons.append(_r("low_value", f"Chhota gift hai (~₹{rupees(mid)}). Daan karna sabse kaam ka."))
        return "donate"
    reasons.append(_r("good_regift", f"{name} achhi condition mein hai. Agle function ke liye perfect."))
    return "regift"


def _qty(g):
    try:
        return max(1, int(g.get("quantity") or 1))
    except (TypeError, ValueError):
        return 1


def plan(gifts, profile=None, rooms=None, people=None):
    """Decide every active gift, and say which old things at home a new gift replaces.

    Returns {"decisions": {gift_id: decision}, "home": [suggestion, ...]}.
    """
    people_by_id = _people_map(people)
    owned = owned_items(rooms)
    space = area_space(rooms)
    hh = household_size(profile)
    needs = {norm_type(n) for n in (profile or {}).get("needs", [])}
    decisions, home = {}, []

    active = [g for g in gifts if g.get("status", "unsorted") in ACTIVE]
    groups = {}
    for g in active:
        groups.setdefault(group_key(g), []).append(g)

    for key, items in groups.items():
        manual = [g for g in items if (g.get("decision") or {}).get("manual")]
        auto = [g for g in items if g not in manual]
        if not auto:
            continue
        sample = auto[0]
        t = norm_type(sample.get("itemType"))
        category = sample.get("category") or "other"
        area = catalog.CATEGORY_AREA.get(category)
        free = space.get(area) if area else None
        at_home = owned.get(key, [])
        home_total = sum(o["count"] for o in at_home)
        notes = value_notes(items)

        # Things that are never "extra".
        if category in ("cash_voucher", "jewellery", "sweets_food"):
            for g in auto:
                code, text = {
                    "cash_voucher": ("cash", "Cash ya voucher hai. Isko sort nahi, use karte hain!"),
                    "jewellery": ("jewellery", "Jewellery/silver hai. Locker mein rakho, Masi ki nazar se door."),
                    "sweets_food": ("sweets", "Mithai hai. Is hafte baant do, rakhne se kharab hogi."),
                }[category]
                decisions[g["id"]] = {"action": "keep", "reasons": [_r(code, text)], "notes": []}
            continue

        need = catalog.NEED_COUNT.get(t, 1)
        sizes = []
        if t == "pressure_cooker":
            sizes = list(catalog.COOKER_SIZES.get(min(hh, 6), [5]))
            need = len(sizes)
        kept_manual = sum(_qty(g) for g in manual if g["decision"].get("action") == "keep")

        if sizes and any(g.get("capacityLitres") for g in auto):
            ranked, rest = [], list(auto)
            for size in sizes:
                if not rest:
                    break
                best = min(rest, key=lambda g: (abs(float(g.get("capacityLitres") or 99) - size), -_keep_score(g, profile, people_by_id)))
                ranked.append(best)
                rest.remove(best)
            ranked += sorted(rest, key=lambda g: -_keep_score(g, profile, people_by_id))
            size_reason = _r("cooker_size", f"{hh} logon ke ghar ke liye {' + '.join(f'{x} L' for x in sizes)} cooker sahi rehta hai.")
        else:
            ranked = sorted(auto, key=lambda g: -_keep_score(g, profile, people_by_id))
            size_reason = None

        # Old or worn things at home can be replaced by a new gift: they stop counting.
        best = ranked[0]
        worn = [o for o in at_home if o["condition"] in WORN]
        upgrade = bool(worn) and best.get("condition") in ("sealed", "new")
        counted_home = home_total - (sum(o["count"] for o in worn) if upgrade else 0)
        slots = max(0, need - counted_home - kept_manual)
        total_units = sum(_qty(g) for g in items) + home_total

        if upgrade and slots > 0:
            for o in worn:
                sell = category in ("kitchen_appliance", "electronics") and o["condition"] == "old"
                home.append({
                    "key": key, "name": o["name"], "room": o["room"], "count": o["count"],
                    "action": "sell" if sell else "donate", "giftId": best["id"], "giftName": best.get("name"),
                    "why": f"Naya {best.get('name')} aa gaya. Purana {o['name']} {'bech' if sell else 'daan kar'} do.",
                })

        remaining = slots
        winners = []
        for g in ranked:
            reasons = []
            giver = _giver(g, people_by_id)
            if size_reason and (remaining <= 0 or float(g.get("capacityLitres") or 0) in [float(x) for x in sizes]):
                reasons.append(size_reason)
            if remaining > 0:
                remaining -= _qty(g)
                if upgrade:
                    names = ", ".join(o["name"] for o in worn)
                    reasons.append(_r("upgrade", f"Ghar ka {names} purana ho gaya hai. Yeh naya wala rakho."))
                elif norm_type(g.get("itemType")) in needs:
                    reasons.append(_r("needed", "Ghar mein abhi nahi hai. Kaam aayega!"))
                elif total_units <= 1:
                    reasons.append(_r("first_of_kind", f"Pehla {g.get('name') or 'item'} hai. Rakh lo."))
                elif len(ranked) > 1 and g is ranked[0]:
                    why = _why_better(g, ranked[1], profile, people_by_id, for_winner=True)
                    reasons.append(_r("best_of_group", f"Is tarah ke {len(ranked)} gifts mein yeh sabse achha hai: {why}." if why
                                      else f"Is tarah ke {len(ranked)} gifts aaye, sab ek jaise. Yeh rakh lo."))
                else:
                    reasons.append(_r("kept", "Ghar mein jagah aur zaroorat dono hai. Rakho."))
                essential = t in ESSENTIAL or bool(sizes)
                mid = price_mid(g)
                luxury = ((g.get("brand") or "").strip().lower() in catalog.LUXURY_BRANDS and mid >= 15000 and t not in needs
                          and not essential and giver.get("closeness") != "close" and g.get("condition") == "sealed")
                if (free == "none" and mid < 3000 and t not in needs and not upgrade and not essential) or luxury:
                    reasons[:] = [x for x in reasons if x["code"] not in ("first_of_kind", "best_of_group", "kept")]
                if free == "none" and mid < 3000 and t not in needs and not upgrade and not essential:
                    reasons.append(_r("no_space", f"{AREA_LABEL.get(area, 'Ghar')} mein jagah nahi bachi."))
                    action = _dispose(g, giver, reasons)
                elif luxury:
                    reasons.append(_r("luxury_sell", f"Arey, {g.get('brand')}! ~₹{rupees(mid)} ka hai aur sealed hai. "
                                                     f"Zaroorat nahi toh OLX pe ~₹{rupees(mid * 0.7)} milenge. Pasand hai toh 'Rakho' daba do."))
                    action = "sell"
                else:
                    action = "keep"
                    winners.append(g)
            else:
                enough = need if need < 99 else 1
                if winners:
                    win = winners[0]
                    why = _why_better(win, g, profile, people_by_id)
                    text = (f"{win.get('name')} rakh rahe hain, kyunki {why}. {enough} kaafi hai." if why
                            else f"{win.get('name')} rakh rahe hain. Dono ek jaise hain, {enough} kaafi hai.")
                elif home_total:
                    text = f"Ghar mein pehle se {home_total} hai. {enough} kaafi hai."
                else:
                    text = f"{total_units} aa gaye hain, {enough} kaafi hai."
                reasons.append(_r("duplicate", text))
                if free == "plenty" and category in DURABLE and price_mid(g) >= 1000:
                    reasons.append(_r("spare_space", f"{AREA_LABEL.get(area, 'Ghar')} mein jagah hai. Spare rakh lo, ya agle function mein aage do."))
                    action = "keep"
                else:
                    action = _dispose(g, giver, reasons)
            decisions[g["id"]] = {"action": action, "reasons": reasons, "notes": notes}
    for d in decisions.values():
        d["summary"] = headline(d["reasons"])
    return {"decisions": decisions, "home": home}


HEADLINE_ORDER = ["upgrade", "needed", "luxury_sell", "duplicate", "best_of_group", "no_space", "close_giver", "high_resale", "cash",
                  "jewellery", "sweets", "first_of_kind", "spare_space"]


def headline(reasons):
    """The one reason that explains this gift best, for the card in the pile."""
    for code in HEADLINE_ORDER:
        for r in reasons:
            if r["code"] == code:
                return r["text"]
    return reasons[0]["text"] if reasons else ""


def decide_all(gifts, profile=None, rooms=None, people=None):
    """Return {gift_id: decision} for every active gift without a manual choice."""
    return plan(gifts, profile, rooms, people)["decisions"]


# ---------------------------------------------------------------- events

def _household_of(person_id, people_by_id):
    p = people_by_id.get(person_id)
    return p.get("householdId") if p else None


def event_exclusions(event, answers, people, gifts):
    """Households and people who must never see their own gift come back."""
    people_by_id = _people_map(people)
    households = set(answers.get("attendingHouseholds") or [])
    persons = set(answers.get("attendingPeople") or [])
    if event.get("hostHouseholdId"):
        households.add(event["hostHouseholdId"])
    if event.get("hostPersonId"):
        persons.add(event["hostPersonId"])
        hh = _household_of(event["hostPersonId"], people_by_id)
        if hh:
            households.add(hh)
    for pid in list(persons):
        hh = _household_of(pid, people_by_id)
        if hh:
            households.add(hh)
    already_given = set()
    for g in gifts:
        to = g.get("givenTo") or {}
        if to.get("householdId") and to["householdId"] in households:
            already_given.add(norm_type(g.get("itemType")))
    return households, persons, already_given


def suggest_for_event(event, answers, gifts, people, top=3):
    people_by_id = _people_map(people)
    households, persons, already_given = event_exclusions(event, answers, people, gifts)
    etype = event.get("type") or "other"
    fit = list(catalog.EVENT_FIT.get(etype, catalog.EVENT_FIT["other"]))
    fit += event.get("giftCategories") or []
    closeness = answers.get("closeness") or event.get("closeness") or "family"
    lo, hi = catalog.CLOSENESS_BUDGET.get(closeness, catalog.CLOSENESS_BUDGET["other"])
    if answers.get("budgetMax"):
        hi = float(answers["budgetMax"])
        lo = min(lo, hi / 2)
    host_size = answers.get("hostSize") or "3-4"
    host_name = event.get("hostName") or "host"

    scored, skipped = [], []
    for g in gifts:
        status = g.get("status", "unsorted")
        decided = (g.get("decision") or {}).get("action")
        if g.get("givenTo") or status not in ("regift", "unsorted", "keep"):
            continue
        if status == "keep" and decided != "regift":
            continue
        giver = _giver(g, people_by_id)
        giver_hh = _household_of(g.get("giverId"), people_by_id)
        if g.get("giverId") in persons or (giver_hh and giver_hh in households):
            skipped.append({"giftId": g["id"], "name": g.get("name"), "why": f"{giver.get('name') or 'Giver'} wahan honge. Pakde jaoge!"})
            continue
        if norm_type(g.get("itemType")) in already_given:
            skipped.append({"giftId": g["id"], "name": g.get("name"), "why": "Yeh unhe pehle bhi de chuke ho."})
            continue
        mid = price_mid(g)
        score, why = 0.0, []
        if status == "regift" or decided == "regift":
            score += 1
        if (g.get("category") or "other") in fit:
            score += 3
            why.append(f"{event.get('title') or 'Is occasion'} ke liye sahi cheez hai.")
        if lo <= mid <= hi:
            score += 2
            why.append(f"Budget mein fit (~₹{rupees(mid)}).")
        elif mid > hi:
            score += 0.5
            why.append(f"Thoda mehenga hai (~₹{rupees(mid)}), par impression pakka.")
        else:
            score -= 1
        if g.get("condition") == "sealed":
            score += 1
            why.append("Sealed pack hai, bilkul naya dikhega.")
        cap = g.get("capacityLitres")
        if cap:
            big = float(cap) >= 5
            if (host_size == "5+" and big) or (host_size == "1-2" and not big):
                score += 1
                why.append(f"Unke ghar ke size ke hisaab se {float(cap):g} L sahi hai.")
        if giver.get("name"):
            why.append(f"{giver['name']} ne diya tha, woh wahan nahi honge. Safe!")
        scored.append((score, g, why))

    scored.sort(key=lambda x: -x[0])
    picks = [
        {"giftId": g["id"], "name": g.get("name"), "photoKey": g.get("photoKey"), "score": round(s, 1), "why": why}
        for s, g, why in scored[:top]
    ]
    message = None
    if answers.get("celebrate") is False:
        message = "Aap yeh tyohaar nahi manate. Chhota sa sweets box bhi kaafi hai, pressure mat lo!"
    elif not picks:
        message = f"Pile mein {host_name} ke liye koi safe gift nahi mila. Pehle pile sort karo ya naye gifts add karo."
    return {"picks": picks, "skipped": skipped[:6], "message": message}
