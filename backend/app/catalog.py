"""Shared lists: gift categories, typical prices, how many of each a home needs,
festival dates and donation places. Plain data, so it is easy to check and edit.
"""

CATEGORIES = [
    "kitchen_appliance",
    "cookware",
    "dinnerware",
    "clothing",
    "jewellery",
    "decor",
    "electronics",
    "home_linen",
    "personal_care",
    "sweets_food",
    "cash_voucher",
    "toys",
    "other",
]

CATEGORY_LABELS = {
    "kitchen_appliance": "Kitchen appliance",
    "cookware": "Cookware",
    "dinnerware": "Dinner and serving",
    "clothing": "Clothes",
    "jewellery": "Jewellery and silver",
    "decor": "Home decor",
    "electronics": "Electronics",
    "home_linen": "Bedsheets and linen",
    "personal_care": "Personal care",
    "sweets_food": "Sweets and food",
    "cash_voucher": "Cash or voucher",
    "toys": "Toys",
    "other": "Other",
}

# Which part of the home a category lives in (used with the room scan).
CATEGORY_AREA = {
    "kitchen_appliance": "kitchen",
    "cookware": "kitchen",
    "dinnerware": "kitchen",
    "clothing": "wardrobe",
    "home_linen": "wardrobe",
    "jewellery": "wardrobe",
    "personal_care": "bathroom",
    "decor": "living",
    "electronics": "living",
    "toys": "store",
    "sweets_food": "kitchen",
    "cash_voucher": None,
    "other": "store",
}

# Rough typical price ranges in rupees for common wedding gifts.
# Used only when the photo gives no better estimate; always shown as "estimate".
PRICE_GUIDE = {
    "pressure_cooker": (1200, 3500),
    "mixer_grinder": (2500, 6000),
    "dinner_set": (1500, 6000),
    "bedsheet": (800, 3000),
    "saree": (1500, 8000),
    "kurti": (600, 2500),
    "wall_clock": (500, 2000),
    "photo_frame": (300, 1500),
    "silver_coin": (1000, 3000),
    "electric_kettle": (800, 2500),
    "iron": (700, 2500),
    "hair_dryer": (1000, 4000),
    "bluetooth_speaker": (1500, 8000),
    "otg": (3500, 9000),
    "casserole_set": (800, 2500),
    "water_bottle_set": (300, 1200),
    "sandwich_maker": (1000, 3000),
    "microwave": (6000, 15000),
    "induction_cooktop": (2000, 4500),
    "juicer": (2000, 6000),
    "showpiece": (500, 3000),
    "watch": (1500, 10000),
    "perfume": (800, 5000),
    "table_lamp": (800, 3000),
    "cushion_covers": (500, 1500),
    "tiffin": (400, 1500),
    "glass_set": (500, 2000),
    "cookware_set": (1500, 5000),
    "blanket": (1000, 4000),
    "towel_set": (500, 1500),
    "sweets_box": (400, 1500),
    "dry_fruits": (800, 3000),
}

# How many of each item a home usually needs before extra ones are "extra".
NEED_COUNT = {
    "bedsheet": 4,
    "towel_set": 3,
    "glass_set": 2,
    "tiffin": 2,
    "photo_frame": 3,
    "showpiece": 2,
    "cushion_covers": 2,
    "water_bottle_set": 2,
    "blanket": 3,
    "silver_coin": 99,  # always worth keeping
    "sweets_box": 99,
    "dry_fruits": 99,
}

# Pressure cooker sizes that suit a household, in litres.
COOKER_SIZES = {1: [3], 2: [3], 3: [5], 4: [5], 5: [5, 3], 6: [5, 3]}

PREMIUM_BRANDS = [
    "dyson", "apple", "bose", "philips", "le creuset", "borosil", "tanishq", "kalyan",
    "titan", "samsung", "sony", "lg", "prestige", "hawkins", "bajaj", "morphy richards",
    "kent", "jbl", "marshall", "fabindia", "sabyasachi", "nespresso",
]
LUXURY_BRANDS = ["dyson", "apple", "bose", "le creuset", "tanishq", "sabyasachi", "nespresso", "marshall"]

# Event type -> gift categories that suit it.
EVENT_FIT = {
    "griha_pravesh": ["kitchen_appliance", "cookware", "dinnerware", "decor", "home_linen"],
    "wedding": ["dinnerware", "decor", "kitchen_appliance", "home_linen", "jewellery", "electronics"],
    "festival": ["sweets_food", "decor", "dinnerware", "cookware"],
    "birthday": ["personal_care", "decor", "electronics", "clothing", "toys"],
    "baby_shower": ["toys", "clothing", "home_linen"],
    "anniversary": ["decor", "dinnerware", "home_linen", "personal_care"],
    "other": ["decor", "dinnerware", "kitchen_appliance"],
}

# Budget per relationship closeness, in rupees (min, max).
CLOSENESS_BUDGET = {
    "close": (2000, 8000),
    "family": (1000, 4000),
    "friend": (500, 2500),
    "colleague": (300, 1500),
    "other": (300, 2000),
}

CITY_CENTRES = {
    "delhi": (28.6139, 77.2090),
    "mumbai": (19.0760, 72.8777),
    "bengaluru": (12.9716, 77.5946),
    "hyderabad": (17.3850, 78.4867),
    "pune": (18.5204, 73.8567),
}

CITY_LABELS = {
    "delhi": "Delhi",
    "mumbai": "Mumbai",
    "bengaluru": "Bengaluru",
    "hyderabad": "Hyderabad",
    "pune": "Pune",
}

# Festivals from Dec 2026 to Apr 2027 (checked against drikpanchang.com and
# calendarlabs.com in Dec 2026). Eid depends on the moon, so it is approximate.
FESTIVALS = [
    {"id": "christmas-2026", "title": "Christmas", "date": "2026-12-25", "cities": [], "gift": ["sweets_food", "decor"]},
    {"id": "newyear-2027", "title": "New Year", "date": "2027-01-01", "cities": [], "gift": ["decor", "sweets_food"]},
    {"id": "lohri-2027", "title": "Lohri", "date": "2027-01-13", "cities": ["delhi"], "gift": ["sweets_food", "clothing"]},
    {"id": "sankranti-2027", "title": "Makar Sankranti / Pongal", "date": "2027-01-15", "cities": [], "gift": ["sweets_food", "cookware", "clothing"]},
    {"id": "vasant-2027", "title": "Vasant Panchami", "date": "2027-02-11", "cities": [], "gift": ["sweets_food", "clothing"]},
    {"id": "valentine-2027", "title": "Valentine's Day (pehla after shaadi!)", "date": "2027-02-14", "cities": [], "gift": []},
    {"id": "shivratri-2027", "title": "Maha Shivratri", "date": "2027-03-06", "cities": [], "gift": ["sweets_food"]},
    {"id": "eid-2027", "title": "Eid ul-Fitr (approx.)", "date": "2027-03-10", "cities": [], "gift": ["sweets_food", "dinnerware", "clothing"]},
    {"id": "holi-2027", "title": "Holi", "date": "2027-03-22", "cities": [], "gift": ["sweets_food", "clothing"]},
    {"id": "ugadi-2027", "title": "Ugadi / Gudi Padwa", "date": "2027-04-07", "cities": ["hyderabad", "bengaluru", "mumbai", "pune"], "gift": ["cookware", "clothing", "dinnerware"]},
]

# Hand-checked donation options (Dec 2026). Goonj offices and Share At Door Step
# city coverage come from goonj.org/faq and The Better India / Local Samosa
# guides. Always call before going: timings change.
DONATION_PLACES = [
    {
        "id": "goonj-delhi-gcoc",
        "name": "Goonj Centre of Circularity",
        "city": "delhi",
        "address": "Madanpur Khadar, near Sunder Public School, Sarita Vihar, New Delhi",
        "geocode": "Madanpur Khadar, Sarita Vihar, New Delhi",
        "phone": "011-41401216",
        "accepts": ["clothing", "home_linen", "cookware", "dinnerware", "toys", "decor", "other"],
        "link": "https://goonj.org/faq/",
        "note": "Call before dropping. Pack each type separately.",
        "mode": "drop",
    },
    {
        "id": "goonj-dropping-centres",
        "name": "Goonj dropping centres",
        "city": "*",
        "address": "Goonj has offices in Delhi, Mumbai, Bengaluru and Hyderabad, plus collection drives in Pune.",
        "accepts": ["clothing", "home_linen", "cookware", "dinnerware", "toys", "decor", "other"],
        "link": "https://goonj.org/dropping-centres/",
        "note": "Find the centre nearest you on their site and call first.",
        "mode": "drop",
    },
    {
        "id": "sads",
        "name": "Share At Door Step",
        "city": "*",
        "address": "Doorstep pickup in Mumbai, Delhi, Bengaluru, Hyderabad, Pune and more.",
        "accepts": ["clothing", "toys", "home_linen", "kitchen_appliance", "cookware", "dinnerware", "other"],
        "link": "https://shareatdoorstep.com/",
        "note": "Book a pickup slot online. A small convenience fee applies.",
        "mode": "pickup",
    },
]
