"""Devanagari names to English letters, so 'बुआ जी' and a typed 'Bua ji' are the same person.

Simple Hindi rules: every consonant carries an 'a' unless a vowel sign or virama follows,
and that 'a' is dropped at the end of a word and in the middle when a vowel comes on both sides
(मेहता -> Mehta, रोहन -> Rohan, विक्रम -> Vikram).
"""
import re

CONS = {
    "क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "n", "च": "ch", "छ": "chh", "ज": "j", "झ": "jh", "ञ": "n",
    "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh", "ण": "n", "त": "t", "थ": "th", "द": "d", "ध": "dh", "न": "n",
    "प": "p", "फ": "ph", "ब": "b", "भ": "bh", "म": "m", "य": "y", "र": "r", "ल": "l", "व": "v", "श": "sh",
    "ष": "sh", "स": "s", "ह": "h", "क़": "q", "ख़": "kh", "ग़": "g", "ज़": "z", "ड़": "r", "ढ़": "rh", "फ़": "f",
}
NUKTA = "\u093c"
WITH_NUKTA = {"क": "q", "ख": "kh", "ग": "g", "ज": "z", "ड": "r", "ढ": "rh", "फ": "f"}
VOWELS_START = {"अ": "a", "आ": "aa", "इ": "i", "ई": "ee", "उ": "u", "ऊ": "oo", "ए": "e", "ऐ": "ai", "ओ": "o", "औ": "au", "ऋ": "ri"}
VOWELS_MID = {"अ": "a", "आ": "a", "इ": "i", "ई": "i", "उ": "u", "ऊ": "u", "ए": "e", "ऐ": "ai", "ओ": "o", "औ": "au", "ऋ": "ri"}
SIGNS = {"ा": "a", "ि": "i", "ी": "i", "ु": "u", "ू": "u", "ृ": "ri", "े": "e", "ै": "ai", "ो": "o", "ौ": "au", "ॅ": "e", "ॉ": "o"}
VIRAMA, ANUSVARA, CHANDRA, VISARGA = "्", "ं", "ँ", "ः"
DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
LOWER = {"ji", "jee", "ke", "ki", "ka", "ne"}


def has_devanagari(text):
    return bool(re.search(r"[\u0900-\u097F]", text or ""))


def _word(w):
    syl = []  # [consonant, vowel]; vowel None = inherent a, "" = none
    i = 0
    while i < len(w):
        c = w[i]
        if c in CONS:
            base = CONS[c]
            if i + 1 < len(w) and w[i + 1] == NUKTA:
                base = WITH_NUKTA.get(c, base)
                i += 1
            nxt = w[i + 1] if i + 1 < len(w) else ""
            if nxt in SIGNS:
                syl.append([base, SIGNS[nxt]])
                i += 2
            elif nxt == VIRAMA:
                syl.append([base, ""])
                i += 2
            else:
                syl.append([base, None])
                i += 1
        elif c in VOWELS_START:
            syl.append(["", VOWELS_MID[c] if syl else VOWELS_START[c]])
            i += 1
        elif c in (ANUSVARA, CHANDRA, VISARGA) and syl:
            v = syl[-1][1]
            syl[-1][1] = ("a" if v is None else v) + ("h" if c == VISARGA else "n")
            i += 1
        else:
            syl.append([c.translate(DIGITS) if c != "।" else ".", ""])
            i += 1
    n = len(syl)
    for k in range(n - 1, -1, -1):  # drop the silent 'a', right to left
        if syl[k][1] is not None or not syl[k][0]:
            continue
        if k == n - 1 and n > 1:
            syl[k][1] = ""
        elif 0 < k < n - 1 and syl[k - 1][1] != "" and syl[k + 1][0] and syl[k + 1][1] not in ("", None):
            syl[k][1] = ""
    return "".join(c + ("a" if v is None else v) for c, v in syl)


COMMON = {
    "वर्मा": "Verma", "सिंह": "Singh", "दीपक": "Deepak", "प्रीति": "Preeti", "नीरज": "Neeraj", "समीर": "Sameer",
    "पूजा": "Pooja", "गीता": "Geeta", "सीमा": "Seema", "रीना": "Reena", "मीना": "Meena", "नीतू": "Neetu",
    "जी": "ji", "मेहता": "Mehta", "महता": "Mehta", "अंकल": "uncle", "आंटी": "aunty", "ऑन्टी": "aunty", "मोसी": "Mausi",
    "मासी": "Mausi", "मौसी": "Mausi", "भाई": "Bhai", "श्री": "Shri", "श्रीमती": "Shrimati", "जैन": "Jain", "खन्ना": "Khanna", "चौधरी": "Chaudhary",
    "राजीव": "Rajeev", "संदीप": "Sandeep", "प्रदीप": "Pradeep", "कुलदीप": "Kuldeep", "दीदी": "Didi", "भाभी": "Bhabhi",
}


def roman(text):
    """'बुआ जी' -> 'Bua ji'. Text without Devanagari comes back unchanged."""
    if not has_devanagari(text):
        return text
    out = []
    for part in re.split(r"(\s+)", text.strip()):
        if not part or part.isspace() or not has_devanagari(part):
            out.append(part)
            continue
        bare = part.strip("।.,!?")
        word = COMMON.get(bare) or _word(part)
        out.append(word if (out and word.lower() in LOWER) else word[:1].upper() + word[1:])
    return re.sub(r"\s*\.\s*$", "", "".join(out)).strip()


SPELLINGS = {"ankal": "uncle", "ankle": "uncle", "aanti": "aunty", "anti": "aunty", "aunti": "aunty", "auntie": "aunty",
             "mosi": "Mausi", "masi": "Mausi", "maasi": "Mausi", "mausee": "Mausi", "buaji": "Bua ji", "tau": "Tau"}
FILLER = r"^.*\b(wali|wale|vali|vale|wala|vala|ke|ki|ka|ne)\s+(?=\S)"


def tidy_name(text):
    """English letters, each word capitalised except 'ji': 'mami' -> 'Mami', 'बुआ जी' -> 'Bua ji',
    'पड़ोस वाली गुप्ता आंटी' -> 'Gupta aunty'."""
    name = re.sub(FILLER, "", roman(text or "").strip(" .,!?।"), flags=re.I)
    words = [SPELLINGS.get(w.lower(), w) for w in name.split()]
    small = LOWER | {"uncle", "aunty", "auntie", "bhaiya", "didi", "bhabhi", "sahab"}
    return " ".join(w.lower() if (i and w.lower() in small) else w[:1].upper() + w[1:] for i, w in enumerate(words))
