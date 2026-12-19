"""Funny Hinglish one-liners. Words wrapped in **double stars** are shown with
emphasis by the app. All lines are original to this project.
"""
import random

from . import catalog
from .rules import norm_type

LOGIN = [
    "Shhhh... **Masi** ko pata nahi chalna chahiye unki **mixie** ka kya hua!",
    "Yahan sab **top secret** hai. **Bua ji** bhi nahi dekh sakti.",
    "Gift ka hisaab, **dil se**. Rishtedaron ka hisaab, **chupke se**.",
]

LOADING = [
    "Didi gift ko **ghoor ke** dekh rahi hain...",
    "**Price tag** dhoondh rahe hain...",
    "**Masi** se chupke check kar rahe hain...",
    "Dabba khol ke **soongh** rahe hain...",
]

SORT_DONE = [
    "Pile **sorted**! Almirah ne raahat ki saans li.",
    "Ho gaya **hisaab**! Ab ghar mein chalne ki jagah bhi hai.",
    "**Done!** Rishtedaar khush, almirah khush, aap khush.",
]

BY_TYPE = {
    "mixer_grinder": ["**Mixie** aayi hai! Ab chutney ka **business** khol hi lo.", "Ek aur **mixie**? Ghar mein mixie ki **baarat** aa gayi!"],
    "pressure_cooker": ["Yeh **pressure cooker** seeti bajake bol raha hai: **mujhe rakh lo!**", "Naya **cooker**! Ab dal **teen seeti** mein pakki."],
    "dinner_set": ["**Dinner set**? Ab toh poore **mohalle** ko khana khila sakte ho.", "Itne **plates**! Sasural wale khush ho jayenge."],
    "saree": ["Saree aayi hai! **Almirah** ne extra jagah ki **application** di hai.", "Yeh **saree** toh agli shaadi mein **dhamaal** karegi."],
    "kurti": ["Ek aur **kurti**! Fashion week bas aane hi wala hai."],
    "silver_coin": ["**Silver coin** mila! Isko locker mein, **Masi ki nazar** se door."],
    "wall_clock": ["**Wall clock** aaya hai. Ab **time pe uthna** padega, sorry!"],
    "photo_frame": ["**Photo frame**! Deewar kam pad jayegi, photo nahi."],
    "hair_dryer": ["**Hair dryer**! Ab baal bhi **ameer** dikhenge."],
    "bedsheet": ["**Bedsheet** aayi hai. Neend bhi ab **premium** aayegi."],
    "electric_kettle": ["**Kettle**! Ab chai **do minute** mein ready."],
    "microwave": ["**Microwave**! Ab khana garam karne ka koi **bahaana nahi**."],
    "casserole_set": ["**Casserole set**! Rotiyan ab **VIP** treatment lengi."],
}

BY_CATEGORY = {
    "cash_voucher": ["**Envelope** mila? Isko sort karne ki zaroorat nahi, seedha **bank**!"],
    "jewellery": ["**Jewellery**! Isko dekh ke toh **Masi** bhi jal jayengi."],
    "sweets_food": ["**Mithai**! Isko sort nahi, **share** karna padega. Jaldi."],
    "electronics": ["**Gadget** aaya hai! Ghar ab thoda **smart** ho gaya."],
    "decor": ["**Showpiece**! Ghar ab bilkul **museum** lagega."],
    "clothing": ["**Kapde** aaye hain! Almirah ab **saans roke** baitha hai."],
    "toys": ["**Khilona**? Kuch toh **plan** hai rishtedaron ka!"],
}

DUPLICATE = [
    "Ek aur **{item}**? Lagta hai sabne **ek hi dukaan** se shopping ki.",
    "**{item} number {n}**! Rishtedaar ek doosre se baat **nahi** karte kya?",
    "Dekho humare couple ko, **{item}** bhi sambhal nahi rahe!",
]

LUXURY = [
    "Arey, **{brand}** ka {item}! Kisi ne toh **dil khol ke** diya hai.",
    "**{brand}**?! Yeh rishtedaar toh **VIP list** mein jayega.",
]

PILE_BIG = [
    "Woww, **itne saare gifts**... lucky you!",
    "Dekho humare couple ko, **gifts** bhi sambhal nahi rahe!",
    "Gift number **{count}**! Ghar hai ya **godown**?",
]

GENERIC = [
    "Arey waah, **{item}**! Ghar mein ek aur **khushi** aayi.",
    "**{item}** aaya hai! Ab dekhte hain rakhna hai ya **aage dena** hai.",
]


def _pick(lines, rng):
    return lines[rng.randrange(len(lines))]


def reaction(item, existing_same=0, pile_count=0, seed=None):
    """One funny line for a freshly analysed gift."""
    rng = random.Random(seed)
    name = (item.get("name") or "gift").strip()
    short = name.split("(")[0].strip()
    brand = (item.get("brand") or "").strip()
    t = norm_type(item.get("itemType") or name)
    if brand and brand.lower() in catalog.LUXURY_BRANDS:
        return _pick(LUXURY, rng).format(brand=brand, item=short.lower())
    if existing_same >= 1:
        return _pick(DUPLICATE, rng).format(item=short, n=existing_same + 1)
    if pile_count >= 10 and rng.random() < 0.5:
        return _pick(PILE_BIG, rng).format(count=pile_count + 1)
    if t in BY_TYPE:
        return _pick(BY_TYPE[t], rng)
    if item.get("category") in BY_CATEGORY:
        return _pick(BY_CATEGORY[item["category"]], rng)
    return _pick(GENERIC, rng).format(item=short)


def login_lines():
    return list(LOGIN)


def sort_done(seed=None):
    return _pick(SORT_DONE, random.Random(seed))
