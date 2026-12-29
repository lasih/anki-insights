"""Build the Australian English advanced and combined lists. See the source notice."""

import re
from collections import Counter
from pathlib import Path

from lemminflect import getAllLemmas
from wordfreq import top_n_list, word_frequency

from anki_insights.frequency.quality import VARIANTS
from anki_insights.languages.english import english_lemmas_many

SOURCES = Path(__file__).resolve().parents[1] / "data/english/sources"
DICTIONARY = Path("/usr/share/dict/american-english")
TOTAL = 10_000

# Combine spelling variants before ranking. Keep distinct uses such as
# "metre" vs "meter" and "licence" vs "license" in the foundation.
SPELLINGS = {
    **VARIANTS["en-AU"],
    "advisor": "adviser",
    "afterward": "afterwards",
    "airplane": "aeroplane",
    "aluminum": "aluminium",
    "analog": "analogue",
    "anesthesia": "anaesthesia",
    "arbor": "arbour",
    "armor": "armour",
    "armored": "armour",
    "artifact": "artefact",
    "ass": "arse",
    "ax": "axe",
    "backward": "backwards",
    "behavioral": "behavioural",
    "bookstore": "bookshop",
    "caliber": "calibre",
    "catalog": "catalogue",
    "chili": "chilli",
    "counselor": "counsellor",
    "cozy": "cosy",
    "dialog": "dialogue",
    "diaper": "nappy",
    "diarrhea": "diarrhoea",
    "donut": "doughnut",
    "downward": "downwards",
    "encyclopedia": "encyclopaedia",
    "endeavor": "endeavour",
    "enrollment": "enrolment",
    "estrogen": "oestrogen",
    "favorable": "favourable",
    "fiber": "fibre",
    "flashlight": "torch",
    "flavored": "flavour",
    "fulfillment": "fulfilment",
    "honorable": "honourable",
    "installment": "instalment",
    "judgment": "judgement",
    "laborer": "labourer",
    "leukemia": "leukaemia",
    "maneuver": "manoeuvre",
    "marvelous": "marvellous",
    "math": "mathematics",
    "misdemeanor": "misdemeanour",
    "mold": "mould",
    "mustache": "moustache",
    "noticeably": "noticeable",
    "odor": "odour",
    "onward": "onwards",
    "pajamas": "pyjamas",
    "paralyze": "paralyse",
    "parlor": "parlour",
    "pediatric": "paediatric",
    "plow": "plough",
    "programme": "program",
    "protestor": "protester",
    "roommate": "flatmate",
    "savior": "saviour",
    "sidewalk": "footpath",
    "sizable": "sizeable",
    "skeptical": "sceptical",
    "skepticism": "scepticism",
    "skillful": "skilful",
    "specialty": "speciality",
    "sulfur": "sulphur",
    "wifi": "wi-fi",
    "toward": "towards",
    "tumor": "tumour",
    "unfavorable": "unfavourable",
    "upward": "upwards",
    "vapor": "vapour",
    "visibly": "visible",
    "watercolor": "watercolour",
    "whiskey": "whisky",
    "willful": "wilful",
    "windshield": "windscreen",
    "yogurt": "yoghurt",
}


def words(text):
    return set(text.split())


# Preserve independent senses when reducing ambiguous forms and -ly derivatives.
INDEPENDENT = words("""
crew opera dive gel stamina cola graffiti gamer daily weekly monthly yearly
hourly quarterly timely deadly costly chilly oily resent
""")

# Include useful headwords missing from the US dictionary's lower-case entries.
EXTRA = words("""
european asian canadian italian irish scottish greek mexican african christmas
muslim christian jewish islam catholic buddhist hindu portuguese arab arabic
korean dutch latin easter vietnamese thai turkish swedish
lockdown fundraiser sustainability wellness downside ebook
""")

# Everyday and Australian vocabulary underrepresented in the general corpus.
PRIORITY = words("""
aussie bloke bushfire carer flatmate footpath footy fortnight koala magpie nappy
outback postcode prawn superannuation tradie ute windscreen suburb barbecue motorway
tram trolley adverb apostrophe babysitter barista cafe detergent escalator grandad
heatwave housemate letterbox optometrist physiotherapist punctuation raincoat reboot
receptionist seatbelt sunscreen typo unsubscribe voicemail apricot canteen celery
compost crunchy cucumber garlic ginger kettle kiosk lunchtime milkshake parsley
smoothie spaghetti spinach avocado yoghurt watermelon campsite chilly cot doorbell
driveway duvet housework itchy laundry lawn mower reusable scooter snorkel sunburn
toothbrush toothpaste charger dishwasher emoji lifeguard pillow plaster shampoo
sprain wardrobe zebra armchair blackboard bookshelf clothesline cutlery doona
doormat drizzle dumpling dustpan eczema emu eraser fingernail highlighter kookaburra
lentil mince painkiller paracetamol pillowcase possum pram saucepan screwdriver
sourdough stapler stationery termite toolbox toothache unwell verandah whiteboard
wombat workmate stakeholder touchscreen goggles tongs telecommunications sunglasses
pyjamas pliers tweezers savings wi-fi full-time part-time long-term short-term
well-known self-employed self-esteem check-in t-shirt anaesthetic antihistamine
antiseptic inhaler crutch physiotherapy beanie deodorant disinfectant hairdryer
handrail thermometer lunchbox beetroot capsicum zucchini cauliflower asparagus
coriander porridge pantry wok cashless contactless expiry instalment overdraft
payslip surcharge overcharge idiom consonant fluency proofread itinerary refuel
speedometer spanner aircon loo handyman fortnightly shopkeeper banknote unread soggy
""")

# Reviewed exclusions include names, fragments, initialisms, redundant forms
# and spellings which would give a misleading learning target.
OMIT = words("""
aft aha alt amp avg boo cad cal cam chi cis col cox cum deb dis doc doe don dos duh
dun eds ems esp est eta fag foo fro gal gee gen gov hah her hes him hoc hrs huh iii
inc ind ins int jag jay ken lam lbs lea lee lib mar mas max med meg meh mil min mod
mos mph nay non nos ops par pas pol ref rep rev rpm sec sic sim sis sol sos sox sub
sup tat tel tho thy tit tom tor ugh var vii vol wed wen xii xiv xvi xxx ye yea yep
yrs yup

amazon amir barney beck billy bobby bonnie bowman brad calif chad chandler china
clement cooper dale davenport derrick dirk drake eddy felicity ford freeman glen
google griffin hank harry hart heath heather hector hogan holly homer japan jasper
jimmy john johns josh maria martin mason matt mecca mickey miller morocco myrtle
nick noel oriole oxford peter phoebe piper potter randy reeve rick robin roger
rogers sally sawyer shanghai sierra smith sonny superman terry thanksgiving tony
troy trump tucker turner twain twitter wale warren welch wellington wheeler woody
wright yahoo

accordingly admin aesthetics allegedly anon ante anymore approx asshole automobile
barker basics blvd bollocks boob breakup brow buckeye buildup bullpen candy cannot
cant carver ceramics chem clad clothe comm completely condo congratulations corp
correlated crow daddy dealings decease decidedly demographics dept dick disable
dolly downtown dues duly dumbo dumpster dunno dyke earnings edinburgh elevator ethic
euros eventual exceedingly faggot fiesta freshman fucker fucking fully geez gimme
goddamn gonna gotcha gotta govt grind haired halftime hath headquarter herein
highness horny info intel inter ironical jackass kickoff kinda knowingly lade legged
linebacker lineup lite longtime mailbox mama mike milf momma mommy mono monsieur
moron motherfucker multi nigga nigger nonstop northeast northwest outing overlie
paddy pantie papa parenting paycheck people pertain playoff porno prof purposely
quarterback railroad realtor redhead redskins reportedly restroom retard riches
runoff semi shah shalt shitty shootout slayer sneaker sometime sophisticate
sophomore sorority southeast southwest stoke striped sturgeon subway surroundings
tattooed tattoos texting thee them thieve thou thru trash truly unto upstate
vacation varsity viii viva whilst wholly wiki wont writings xiii yourselves zipper

outgo impend madras ting bruin goggle tong telecommunication bower dyer collier
chamberlain fife stein vale thatcher khan baroness padre madame squire mead
anchorage mesa canton midland providence nova madden morrow tribune franc dell beau
hale marquis doggy pinky phony beet oatmeal caregiver rancher congressman collegiate
condominium realty felony lineman midget midterm antitrust appellate northeastern
northwestern southeastern southwestern aforementioned hereby oriental spartan quasi
pseudo esteem
""")


def australian(word):
    if word in SPELLINGS:
        return SPELLINGS[word]
    if word in {"seize", "size", "prize", "maize", "oversize"}:
        return word
    return re.sub(r"iz(e[drs]?|ation[a-z]*|able|ing)$", r"is\1", word)


def base_form(word, dictionary):
    forms = getAllLemmas(word)
    for pos in ("VERB", "NOUN", "ADJ", "ADV"):
        for base in forms.get(pos, ()):
            if base != word and base in dictionary:
                return base
    if word.endswith("ly") and len(word) > 4:
        # quietly, happily, comfortably, automatically
        for base in (word[:-2], word[:-3] + "y", word[:-1] + "e", word[:-4]):
            if base in dictionary and "ADJ" in getAllLemmas(base):
                return base
    return word


def ranked_words(foundation):
    dictionary = (
        set(DICTIONARY.read_text(encoding="utf-8").splitlines()) | EXTRA | foundation
    )
    scores = Counter()
    fixed = foundation | INDEPENDENT | SPELLINGS.keys()
    for word in top_n_list("en", 60_000):
        if not re.fullmatch("[a-z]{3,}|ox", word) or word not in dictionary:
            continue
        # A plural like "thoughts" can take two steps to reach "think".
        base = word
        seen = set()
        while base not in seen and base not in fixed:
            seen.add(base)
            base = base_form(base, dictionary)
        headword = australian(base)
        if headword in foundation or headword in OMIT:
            continue
        scores[headword] += word_frequency(word, "en")
    return sorted(scores, key=lambda w: (-scores[w], w))


def advanced_words(foundation):
    candidates = sorted(PRIORITY - foundation) + [
        w for w in ranked_words(foundation) if w not in PRIORITY
    ]
    advanced = set()
    # Reject targets that the actual source reader would split or collapse.
    for word, matches in zip(candidates, english_lemmas_many(candidates, source=True)):
        if matches != {word}:
            if word in PRIORITY:
                raise ValueError(f"Reviewed headword {word!r} maps to {matches}")
            continue
        advanced.add(word)
        if len(advanced) + len(foundation) == TOTAL:
            return sorted(advanced)
    raise ValueError("Too few distinct English targets")


if __name__ == "__main__":
    foundation = set(
        (SOURCES / "frequent_words.txt").read_text(encoding="utf-8").splitlines()
    )
    advanced = advanced_words(foundation)
    (SOURCES / "advanced_words.txt").write_text(
        "\n".join(advanced) + "\n", encoding="utf-8"
    )
    (SOURCES / "australian_10000.txt").write_text(
        "\n".join(sorted(foundation.union(advanced))) + "\n", encoding="utf-8"
    )
