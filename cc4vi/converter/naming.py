"""Category and shop name of a garment, from its tags and its file name.

The tag numbers are those of The Sims 4 catalogue (S4_03B33DDF…xml of TS4CASTools, cmarNYC).
"""
import re

TOPS, PANTS, COATS, DRESSES, SKIRTS, SHOES, OTHER = CATEGORIES = (
    "tops", "pants", "coats", "dresses", "skirts", "shoes", "other")  # stored in the library; shown as `category.<id>`
TAGS = {
    TOPS: (155, 156, 296, 297, 360, 395, 941, 943), PANTS: (152, 154, 381, 382, 945), COATS: (295, 942, 947),
    DRESSES: (375, 376), SKIRTS: (153,), SHOES: tuple(range(384, 394)), OTHER: (374, 377, 948, 949, 951, 952)}
# Many creators start from an underwear item of the game and leave its tag on nearly every variant.
UNDERWEAR = {944, 946, 950, 1040, 1235}
WORDS = (
    (DRESSES, "dress gown sundress minidress maxidress"), (SKIRTS, "skirt miniskirt"),
    (COATS, "jacket coat blazer cardigan parka bomber windbreaker"),
    (PANTS, "jeans pants trousers shorts leggings joggers sweatpants cargos slacks"),
    (SHOES, "shoes boots sneakers heels sandals loafers slippers flats trainers"),
    (OTHER, "jumpsuit overalls romper bodysuit suit socks tights stockings"),
    (TOPS, "t-shirt tee shirt top hoodie sweater sweatshirt blouse tank polo vest jersey pullover turtleneck"))
GARMENT_WORDS = {word: category for category, words in WORDS for word in words.split()}
BODY = {5: DRESSES, 6: TOPS, 7: PANTS, 8: SHOES}
NOT_CLOTHES_SLOTS = {2, 0x24, 0x2A}  # hair, and socks and tights, which have their own handling
FITS = {5: ({DRESSES, COATS, OTHER}), 6: {TOPS, COATS}, 7: {PANTS, SKIRTS}, 8: {SHOES}}
NOUN = {TOPS: "Top", PANTS: "Pants", COATS: "Jacket", DRESSES: "Dress", SKIRTS: "Skirt", SHOES: "Shoes",
        OTHER: "Outfit"}
# "yfTop", "fBottom", "ymBody"...: age, gender and body part. And leftovers that do not describe the garment.
CODE = re.compile(r"(?:[a-z]{0,2}[mfu])?(?:Top|Bottom|Body|FullBody|Shoes|Acc|Hair|Hat)s?", re.ASCII)
JUNK = re.compile(r"v?\d+(?:\.\d+)*|v\d\w*|final|fixed|updated?|merged|mesh|recolou?r|bgc|hq|cc|ts4|sims?4?|"
                  r"new|copy|swatch(?:es)?|male|female|[ymf]{1,2}|by", re.I)
SMALL = {"and", "of", "with", "the", "in", "on", "a"}


def words(text):
    text = re.sub(r"\bt[\s_-]?shirts?\b", "T-Shirt", re.sub(r"_", " ", text), flags=re.I)
    text = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", text)
    return [w for w in re.split(r"[^\w'&-]+", text) if w.strip("-'&")]


def category(body_type, tags, title):
    """The creator's tag first, then the name and, failing both, the body part."""
    allowed = FITS.get(body_type)
    if not allowed:
        return OTHER
    votes = [c for c, numbers in TAGS.items() if c in allowed and tags & set(numbers)]
    for word in reversed([w.lower() for w in words(title)]):
        named = GARMENT_WORDS.get(word) or GARMENT_WORDS.get(word + "s")
        if named in allowed and (named in votes or not votes):
            return named
    if votes:
        return votes[0]
    return OTHER if tags & UNDERWEAR else BODY[body_type]


def worn_on_top(body_type, part_name, title):
    """Some creators put a jacket in the slot of a hat or an accessory, to wear it over another top. Those are read as
    tops: the internal name still says it is one, and the file name says jacket or coat.
    """
    if body_type in FITS or body_type in NOT_CLOTHES_SLOTS or not re.search(r"(?:^|_)[a-z]{0,2}[mfu]?Top(?:_|$)",
                                                                            part_name):
        return body_type
    named = [GARMENT_WORDS.get(w.lower()) or GARMENT_WORDS.get(w.lower() + "s") for w in words(title)]
    named = [c for c in named if c]
    return 6 if named and named[-1] == COATS else body_type


def creator(part_name, stem):
    """Who made the garment, or an empty string if unknown."""
    found = re.match(r"\[([^\]]+)\]", stem)
    if found:
        return found[1].strip()
    # Sims 4 Studio puts the creator before the internal name: "Creator_yfTop_...".
    found = re.match(r"(.+?)_[a-z]{1,2}[mfu]?(?:Top|Bottom|Body|Shoes|Acc|Socks|Tights)", part_name)
    if not found:
        return ""
    name = found[1].strip()
    return stem[:len(name)] if stem.lower().startswith(name.lower()) else name


def commercial(stem, author, kind):
    """English name without creator, codes or versions."""
    text = re.sub(r"\[[^\]]*\]|\([^)]*\)", " ", stem)
    if author and text.strip().lower().startswith(author.lower()):
        text = text.strip()[len(author):]
    text = " ".join(w for w in re.split(r"[\s_]+", text) if not CODE.fullmatch(w) or w.lower() in GARMENT_WORDS
                    and w.islower())
    kept = [w for w in words(text) if not JUNK.fullmatch(w)]
    if kept and kept[0].lower() in GARMENT_WORDS and len(kept) > 1 and kept[-1].lower() not in GARMENT_WORDS:
        kept.append(kept.pop(0))  # "Dress Passenger" -> "Passenger Dress"
    if not any(w.lower() in GARMENT_WORDS or w.lower() + "s" in GARMENT_WORDS for w in kept):
        kept.append(NOUN[kind])
    return " ".join(w.lower() if i and w.lower() in SMALL else w if any(c.isupper() for c in w[1:]) and
                    not w.isupper() else w.capitalize() for i, w in enumerate(kept))


def unique(name, taken):
    number, candidate = 2, name
    while candidate.lower() in taken:
        candidate, number = f"{name} {number}", number + 1
    return candidate
