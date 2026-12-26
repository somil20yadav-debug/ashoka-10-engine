"""Topic-driven offline script writer on the device map.

Split out of core/storytelling.py; import through core.storytelling.
"""


import re
from collections import Counter
from typing import Any, Dict, List, Optional, Sequence, Tuple


from core.storytelling_audit import _STOP, audit_script
from core.storytelling_devices import _fmt, plan_storytelling

# ---------------------------------------------------------------------------
# Script writer (v1.5.0): topic-driven offline writer on the device map.
#
# The v1.4.0 writer carried ONE hardcoded arc (boss / cardboard box) and
# poured every topic into it: a tech topic about DJ came back as the boss
# story, with no DJ, no dialogue, and 254 words for a 37-second Short.
# This writer builds the story from the topic itself: the setup/reversal
# clauses, the topic's own key terms, the named characters, the chosen
# mode (dialogue / narration / both), the chosen language, and the exact
# duration the user asked for (minutes for long, seconds for Shorts).
#
# Honest limit: still a deterministic offline writer, not an LLM. It
# guarantees structure (hook, loops, plant paired with payoff, status
# flip, end strong), topic elements in every scene, character names,
# dialogue lines when chosen, and word count within ~15% of the asked
# duration. Voice and pain in a line still benefit from a human/LLM pass.
# Hindi/Hinglish use offline templates in Devanagari / Roman Hindi with
# the topic's own nouns kept as given; that is labelled in writer_note.
# ---------------------------------------------------------------------------
WORDS_PER_MINUTE = 140

_MODES = ("narration", "dialogue", "both")
_LANGUAGES = ("english", "hindi", "hinglish")

# Concrete nouns worth planting early and paying off late, in priority
# order. If the topic has none, its first key term becomes the detail.
_DETAIL_NOUNS = (
    "app", "phone", "key", "letter", "file", "document", "contract",
    "deed", "machine", "company", "house", "building", "car", "shop",
    "ring", "photo", "notebook", "laptop", "code", "song", "video",
    "channel", "account", "ticket", "map", "seed", "sword", "stone",
    "scarf", "box", "door", "name", "debt", "loan", "idea",
)
_ANTAGONISTS = ("boss", "father-in-law", "mother-in-law", "landlord",
                "manager", "teacher", "brother", "sister", "cousin",
                "partner", "rival", "company")


def _clean_clause(text: str) -> str:
    text = re.sub(r"^\s*pov\s*:\s*", "", text.strip(), flags=re.I)
    return text.strip(" .")


def _topic_elements(topic: str,
                    characters: Optional[Sequence[str]]) -> Dict[str, Any]:
    """Pull the story's own elements out of the topic text."""
    raw = (topic or "").strip()
    parts = re.split(r"\s+[—–-]\s+|;\s*", raw, maxsplit=1)
    if len(parts) == 1:  # "X and Y" topics: setup before, turn after
        m = re.split(r",?\s+and\s+(?=(?:a|an|the|he|she|they|it)\s)",
                     raw, maxsplit=1, flags=re.I)
        if len(m) == 2 and len(m[0].split()) >= 3:
            parts = m
    setup = _clean_clause(parts[0]) if parts else raw
    reversal = _clean_clause(parts[1]) if len(parts) > 1 else ""
    verb_stop = {"built", "tried", "finds", "found", "fired", "bought",
                 "called", "mocked", "left", "came", "went", "took",
                 "gave", "made", "became", "started", "wanted", "needed",
                 "told", "said", "kept", "lost", "won", "ran", "sat"}
    terms: List[str] = []
    for w in re.findall(r"[A-Za-z][A-Za-z'-]{2,}", raw):
        lw = w.lower()
        if lw not in _STOP and lw not in verb_stop and lw not in terms \
                and lw != "pov":
            terms.append(lw)
    detail = next((n for n in _DETAIL_NOUNS if n in terms),
                  terms[0] if terms else "promise")
    antagonist = next((a for a in _ANTAGONISTS if a in raw.lower()), "")
    years_m = re.search(r"(\d+)\s*years?", raw.lower())
    names = [str(c).strip() for c in (characters or []) if str(c).strip()]
    if not names:
        # A name opening the topic, e.g. "DJ built..." / "Rafael Costa
        # finds...". Mid-sentence capitals are usually places, not people.
        m = re.match(r"^([A-Z][A-Za-z]{1,}(?:\s[A-Z][a-z]{1,})?)\s+\w+",
                     setup)
        if m and m.group(1).split()[0].lower() not in (
                "the", "your", "you", "a", "an", "pov"):
            names.append(m.group(1))
    hero = names[0] if names else "You"
    return {
        "setup": setup, "reversal": reversal, "terms": terms[:10],
        "detail": detail, "antagonist": antagonist,
        "years": years_m.group(1) if years_m else "",
        "characters": names, "hero": hero,
        "others": names[1:],
    }


def _cap(text: str) -> str:
    return text[:1].upper() + text[1:] if text else text


def _sentence(text: str) -> str:
    text = text.strip()
    return text if text.endswith((".", "!", "?", "।")) else text + "."


# Beat templates per language. {hero} {detail} {term} {setup} {reversal}
# {ant} {stage} {n} are filled from the topic; no story is hardcoded.
_BEATS: Dict[str, Dict[str, List[str]]] = {
    "english": {
        "cold_open": [
            "{hero} stood alone with the {detail}, and nobody believed it would ever matter.",
            "{setup_cap}.",
            "But what nobody knew was that the {detail} would change every hand it touched.",
            "So why did everyone get {hero_obj} so wrong?",
        ],
        "status_shift:low": [
            "That day, {hero} had nothing but the {detail} and a name nobody respected.",
            "People laughed at the {term}, the way people laugh at anything they cannot price yet.",
            "{hero} was powerless, and the {detail} looked smaller every time someone walked past it.",
            "That night the only question left was simple: how long can a person stay invisible?",
        ],
        "plant_payoff:plant": [
            "Almost nobody noticed the {detail} at the start, and that was its protection.",
            "{hero} kept the {detail} close, not as a wound, but as a promise.",
            "Little did they know, the {detail} was the first thing {hero} owned that nobody could take back.",
            "Every plan {hero} made quietly began and ended with the {detail}.",
        ],
        "open_loop": [
            "So how does someone with no name and no backing turn the {detail} into a way out?",
            "The answer did not start with money; it started with the {term} everyone else had ignored.",
            "{hero} wrote down every broken promise, because broken promises are where the opening hides.",
            "But the first real test was already coming, and it would not wait.",
        ],
        "status_shift:flip": [
            "{reversal_cap}.",
            "This time nobody laughed at the {detail}, and nobody dropped their eyes.",
            "{hero} walked in respected, in charge of the very ground that once felt closed.",
            "Power had not made {hero} loud; it had made {hero_obj} exact.",
        ],
        "plant_payoff:payoff": [
            "Then {hero} placed the {detail} where everyone could finally see it.",
            "The same {detail} they had ignored now decided who stayed and who left.",
            "{ant_line}",
            "For one second, {hero} heard that first day again, and chose not to repeat it.",
        ],
        "callback": [
            "The {detail} stayed, but it no longer looked like proof of failure.",
            "It looked like a foundation, the first stone of everything built after.",
            "{hero} did not need revenge anymore; the {detail} had already answered.",
            "Some things you keep to remember who you refuse to become.",
        ],
        "cliffhanger": [
            "That evening, someone asked if the {detail} should finally be thrown away.",
            "{hero} smiled and said no, not yet.",
            "Because one question still followed {hero_obj} home: who had really been tested that day?",
        ],
    },
    "hinglish": {
        "cold_open": [
            "{hero} akela khada tha, haath mein sirf {detail} tha, aur kisi ko yakeen nahi tha.",
            "Us din sab ne {hero} ko galat samjha, aur koi kuch bola bhi nahi.",
            "Par kisi ko nahi pata tha ki yahi {detail} sab kuch badal dega.",
            "Toh sab ne {hero} ko itna galat kyun samjha?",
        ],
        "status_shift:low": [
            "Us waqt {hero} ke paas {detail} ke alawa kuch nahi tha, naam bhi nahi.",
            "Log {term} par haste the, jaise log har us cheez par haste hain jiski keemat nahi samajhte.",
            "{hero} bilkul akela tha, aur {detail} har din aur chhota lagta tha.",
            "Us raat bas ek sawaal bacha tha: insaan kab tak dikhai nahi deta?",
        ],
        "plant_payoff:plant": [
            "Shuruaat mein {detail} par kisi ka dhyaan gaya hi nahi, aur yahi uski hifazat thi.",
            "{hero} ne {detail} ko zakhm ki tarah nahi, waade ki tarah sambhal kar rakha.",
            "Kisi ko nahi pata tha ki {detail} pehli cheez hai jo {hero} se koi chheen nahi sakta.",
            "{hero} ki har yojna chupchaap {detail} se shuru hoti thi.",
        ],
        "open_loop": [
            "Toh bina naam aur bina sahare, {detail} raasta kaise banega?",
            "Jawab paise se shuru nahi hua, jawab {term} se shuru hua jise sab ne chhod diya tha.",
            "{hero} ne har toota waada likh liya, kyunki khula darwaza wahi chhupa hota hai.",
            "Par pehla asal imtihaan aa raha tha, aur woh rukne wala nahi tha.",
        ],
        "status_shift:flip": [
            "Phir woh din aaya jiska kisi ko intezaar nahi tha.",
            "Is baar {detail} par koi nahi hasa, aur kisi ki nazar nahi jhuki.",
            "{hero} izzat ke saath andar aaya, usi jagah jahan kabhi darwaza band lagta tha.",
            "Taakat ne {hero} ko shor nahi diya, taakat ne use sahi waqt diya.",
        ],
        "plant_payoff:payoff": [
            "Tab {hero} ne {detail} sabke saamne rakh diya.",
            "Wahi {detail} jise sab ne nazarandaaz kiya tha, ab faisla kar raha tha.",
            "{ant_line}",
            "Ek pal ke liye {hero} ko woh pehla din phir suna, aur usne use dohraaya nahi.",
        ],
        "callback": [
            "{detail} wahi raha, par ab woh haar ka saboot nahi lagta tha.",
            "Woh neev lagta tha, uske baad bani har cheez ka pehla patthar.",
            "{hero} ko badla nahi chahiye tha, {detail} jawab de chuka tha.",
            "Kuch cheezein isliye rakhi jaati hain taaki yaad rahe, banna kya nahi hai.",
        ],
        "cliffhanger": [
            "Us shaam kisi ne poochha, {detail} ab phenk dein kya?",
            "{hero} muskuraya aur bola, abhi nahi.",
            "Kyunki ek sawaal ab bhi peeche tha: us din asal mein pariksha kiski hui thi?",
        ],
    },
    "hindi": {
        "cold_open": [
            "{hero} अकेला खड़ा था, हाथ में सिर्फ़ {detail} था, और किसी को यकीन नहीं था।",
            "उस दिन सबने {hero} को ग़लत समझा, और कोई कुछ बोला भी नहीं।",
            "पर किसी को नहीं पता था कि यही {detail} सब कुछ बदल देगा।",
            "तो सबने {hero} को इतना ग़लत क्यों समझा?",
        ],
        "status_shift:low": [
            "उस वक़्त {hero} के पास {detail} के अलावा कुछ नहीं था, नाम भी नहीं।",
            "लोग {term} पर हँसते थे, जैसे लोग हर उस चीज़ पर हँसते हैं जिसकी कीमत नहीं समझते।",
            "{hero} बिल्कुल अकेला था, और {detail} हर दिन और छोटा लगता था।",
            "उस रात बस एक सवाल बचा था: इंसान कब तक दिखाई नहीं देता?",
        ],
        "plant_payoff:plant": [
            "शुरुआत में {detail} पर किसी का ध्यान गया ही नहीं, और यही उसकी हिफ़ाज़त थी।",
            "{hero} ने {detail} को ज़ख़्म की तरह नहीं, वादे की तरह सँभालकर रखा।",
            "किसी को नहीं पता था कि {detail} पहली चीज़ है जो {hero} से कोई छीन नहीं सकता।",
            "{hero} की हर योजना चुपचाप {detail} से शुरू होती थी।",
        ],
        "open_loop": [
            "तो बिना नाम और बिना सहारे, {detail} रास्ता कैसे बनेगा?",
            "जवाब पैसे से शुरू नहीं हुआ, जवाब {term} से शुरू हुआ जिसे सबने छोड़ दिया था।",
            "{hero} ने हर टूटा वादा लिख लिया, क्योंकि खुला दरवाज़ा वहीं छुपा होता है।",
            "पर पहला असली इम्तिहान आ रहा था, और वह रुकने वाला नहीं था।",
        ],
        "status_shift:flip": [
            "फिर वह दिन आया जिसका किसी को इंतज़ार नहीं था।",
            "इस बार {detail} पर कोई नहीं हँसा, और किसी की नज़र नहीं झुकी।",
            "{hero} इज़्ज़त के साथ अंदर आया, उसी जगह जहाँ कभी दरवाज़ा बंद लगता था।",
            "ताक़त ने {hero} को शोर नहीं दिया, ताक़त ने उसे सही वक़्त दिया।",
        ],
        "plant_payoff:payoff": [
            "तब {hero} ने {detail} सबके सामने रख दिया।",
            "वही {detail} जिसे सबने नज़रअंदाज़ किया था, अब फ़ैसला कर रहा था।",
            "{ant_line}",
            "एक पल के लिए {hero} को वह पहला दिन फिर सुनाई दिया, और उसने उसे दोहराया नहीं।",
        ],
        "callback": [
            "{detail} वही रहा, पर अब वह हार का सबूत नहीं लगता था।",
            "वह नींव लगता था, उसके बाद बनी हर चीज़ का पहला पत्थर।",
            "{hero} को बदला नहीं चाहिए था, {detail} जवाब दे चुका था।",
            "कुछ चीज़ें इसलिए रखी जाती हैं ताकि याद रहे, बनना क्या नहीं है।",
        ],
        "cliffhanger": [
            "उस शाम किसी ने पूछा, {detail} अब फेंक दें क्या?",
            "{hero} मुस्कुराया और बोला, अभी नहीं।",
            "क्योंकि एक सवाल अब भी पीछे था: उस दिन असल में परीक्षा किसकी हुई थी?",
        ],
    },
}

# Middle angles: each visit rotates the topic term and the stage marker,
# so a long script grows with new beats instead of repeated lines.
_MIDDLE: Dict[str, List[Tuple[str, List[str]]]] = {
    "english": [
        ("red_thread", [
            "{stage}, the {detail} was still there, through every small win nobody clapped for.",
            "{hero} told no one about the {term}, because silence is the only armour a beginner can afford.",
            "First proof, first payment, first month with no borrowing from anyone.",
            "And every night, {hero} looked at the {detail} and remembered that first day.",
        ]),
        ("parallel_storytelling", [
            "Meanwhile, the people who had laughed at the {term} were celebrating too early.",
            "They hired louder voices and cheaper shortcuts, and called it confidence.",
            "The cracks they ignored around the {detail} kept widening in daylight.",
            "They called it bad luck, because proud people never call it a pattern.",
        ]),
        ("foreshadowing", [
            "Years later, people would say the turn began with the {detail}.",
            "At the time, nobody saw it, least of all the ones laughing at {hero}.",
            "{hero} saw only the next step: one repair, one favour, one sleepless night at a time.",
            "What {hero} wanted was proof, but what {hero} needed was a name nobody could dismiss.",
        ]),
        ("visual_metaphor", [
            "Life felt like the {detail} then, light enough for anyone to push aside.",
            "So {hero} filled it slowly, skill by skill, until it was too heavy to move.",
            "A closed door had started this story, so {hero} began building a different entrance.",
            "The {detail} stayed, but it stopped looking like failure and started looking like a foundation.",
        ]),
        ("open_loop", [
            "But building quietly is easy to say, so where did it almost break {hero_obj}?",
            "{stage}, the {term} failed in public, and the laughter came back louder.",
            "{hero} sat beside the {detail} and laughed, because crying would have cost a whole day.",
            "Then the notebook opened again, at the page nobody else would read.",
        ]),
        ("midpoint_reversal", [
            "But then everything changed with one message {hero} was never supposed to receive.",
            "The {term} suddenly mattered to the same people who had priced it at zero.",
            "That is when {hero} understood: being thrown out had also thrown {hero_obj} out of the fire.",
            "The question flipped from survival to terms: who decides the price now?",
        ]),
        ("dramatic_irony", [
            "What they didn't know was that {hero} had been studying the {term} the whole time.",
            "Every mistake they made around the {detail}, {hero} wrote down and priced.",
            "They thought the market was hunting them, but the market had {hero}'s face.",
            "{hero} waited, because revenge served early is just anger, and anger is expensive.",
        ]),
        ("ticking_clock", [
            "Then the clock started: a deadline on the {term}, with no extension coming.",
            "{hero} had to move without showing the whole hand too early.",
            "What could be sold was sold, what could be borrowed was borrowed, all in silence.",
            "On the last day, the {detail} felt heavier than it ever had.",
        ]),
        ("want_vs_need", [
            "All {hero} wanted at first was to prove the laughter wrong.",
            "The {detail} taught a slower lesson: proof expires, but a name compounds.",
            "{stage}, {hero} stopped chasing the room and started building past it.",
            "What {hero} really needed was never applause; it was ground nobody could take.",
        ]),
        ("red_herring", [
            "Everyone thought the {term} was the whole story, and everyone was wrong.",
            "The obvious suspect for every setback was luck, and luck looked guilty enough.",
            "But the real thread was the {detail}, sitting quiet in plain sight.",
            "{hero} let them chase the wrong answer, because it bought time.",
        ]),
        ("false_lead", [
            "It looked like a defeat when the {term} slipped away {stage_lower}.",
            "At first, even {hero} read it as the end of the road.",
            "Then the {detail} opened a side door nobody had bothered to guard.",
            "Sometimes losing the front gate is how you find the building's real entrance.",
        ]),
        ("parallel_storytelling", [
            "Back then, they held the room and {hero} held only the {detail}.",
            "{stage}, the room needed answers and {hero} was the only one carrying them.",
            "The same faces that once looked away now waited for a nod.",
            "They did not know yet how completely the ground had shifted.",
        ]),
        ("open_loop", [
            "So what does {hero} do with a second chance that nobody offered?",
            "The {term} could be sold fast, or built slow into something that lasts.",
            "{hero} chose the slow road, and the {detail} stayed on the desk as a reminder.",
            "But one more test was already walking toward that desk.",
        ]),
        ("visual_metaphor", [
            "The {detail} became a mirror {stage_lower}: small outside, heavier every month.",
            "{hero} stopped explaining the {term} to people committed to misunderstanding it.",
            "A shadow had followed this story from day one, and now it fell the other way.",
            "Weight, carried long enough, turns into posture.",
        ]),
    ],
    "hinglish": [
        ("red_thread", [
            "{stage}, {detail} wahi tha, har chhoti jeet ke saath jiske liye koi taali nahi baji.",
            "{hero} ne {term} ki baat kisi ko nahi batayi, kyunki khamoshi hi shuruaat ka kavach hai.",
            "Pehla saboot, pehli kamaai, pehla mahina bina kisi se udhaar liye.",
            "Aur har raat {hero} {detail} ko dekh kar woh pehla din yaad karta tha.",
        ]),
        ("parallel_storytelling", [
            "Udhar, {term} par hasne wale waqt se pehle jashn mana rahe the.",
            "Unhone unchi awaazein aur saste raaste chune, aur use bharosa kaha.",
            "{detail} ke aas-paas ki daraarein din ki roshni mein badhti rahi.",
            "Unhone use badkismati kaha, kyunki ghamandi log use pattern kabhi nahi kehte.",
        ]),
        ("foreshadowing", [
            "Saalon baad log kahenge ki mod {detail} se shuru hua tha.",
            "Us waqt kisi ko nahi dikha, {hero} par hasne walon ko to bilkul nahi.",
            "{hero} ko sirf agla kadam dikhta tha: ek sudhaar, ek meherbaani, ek jaagi raat.",
            "{hero} ko saboot chahiye tha, par asal zaroorat ek naam ki thi jo koi mita na sake.",
        ]),
        ("visual_metaphor", [
            "Zindagi us waqt {detail} jaisi thi, itni halki ki koi bhi dhakka de de.",
            "Toh {hero} ne use dheere-dheere bhara, hunar par hunar, jab tak woh hilne layak nahi raha.",
            "Band darwaze ne kahani shuru ki thi, toh {hero} ne doosra raasta banana shuru kiya.",
            "{detail} wahi raha, par ab woh haar nahi, neev lagta tha.",
        ]),
        ("open_loop", [
            "Par chupchaap banana kehna aasan hai, toh {hero} toota kahan tha?",
            "{stage}, {term} sabke saamne fail hua, aur hasi aur unchi ho gayi.",
            "{hero} {detail} ke paas baith kar has diya, kyunki rone mein poora din jaata.",
            "Phir wohi copy khuli, us panne par jo koi aur padhta hi nahi tha.",
        ]),
        ("midpoint_reversal", [
            "Phir sab kuch badal gaya ek sandesh se jo {hero} ko milna hi nahi tha.",
            "{term} achanak unhi logon ke kaam ka ho gaya jinhone use zero samjha tha.",
            "Tab {hero} samjha: bahar phenka jaana aag se bahar phenka jaana bhi tha.",
            "Sawaal badal gaya: ab keemat kaun tay karega?",
        ]),
        ("dramatic_irony", [
            "Unhe nahi pata tha ki {hero} poora waqt {term} ko padh raha tha.",
            "{detail} ke aas-paas ki har galti {hero} ne likhi aur uski keemat lagayi.",
            "Unhe laga bazaar unke peeche hai, par bazaar ka chehra {hero} ka tha.",
            "{hero} ruka raha, kyunki jaldi liya badla sirf gussa hota hai, aur gussa mehenga padta hai.",
        ]),
        ("ticking_clock", [
            "Phir ghadi chal padi: {term} par aakhri tareekh, aur mohlat milne wali nahi thi.",
            "{hero} ko poora haath dikhaye bina chalna tha.",
            "Jo bik sakta tha bika, jo udhaar mil sakta tha mila, sab khamoshi mein.",
            "Aakhri din {detail} pehle se zyada bhaari laga.",
        ]),
        ("want_vs_need", [
            "Shuruaat mein {hero} bas hasi ko galat saabit karna chahta tha.",
            "{detail} ne dheema sabak diya: saboot purana padta hai, naam badhta hai.",
            "{stage}, {hero} ne kamre ke peeche bhaagna chhoda aur kamre se aage banana shuru kiya.",
            "Asal zaroorat taali nahi thi, asal zaroorat woh zameen thi jo koi chheen na sake.",
        ]),
        ("red_herring", [
            "Sab ko laga {term} hi poori kahani hai, aur sab galat the.",
            "Har rukawat ka ilzaam kismat par gaya, aur kismat doshi lagti bhi thi.",
            "Par asli dhaga {detail} tha, sabke saamne chupchaap rakha hua.",
            "{hero} ne unhe galat jawab ke peeche bhaagne diya, kyunki usse waqt milta tha.",
        ]),
        ("false_lead", [
            "{stage} {term} haath se gaya toh woh haar jaisa laga.",
            "Pehle {hero} ne bhi use raaste ka ant samjha.",
            "Phir {detail} ne woh side wala darwaza khola jahan koi pehra hi nahi tha.",
            "Kabhi-kabhi saamne ka darwaza khona hi asal raasta dikhata hai.",
        ]),
        ("parallel_storytelling", [
            "Tab kamra unke paas tha aur {hero} ke paas sirf {detail} tha.",
            "{stage}, kamre ko jawab chahiye the aur jawab sirf {hero} ke paas the.",
            "Wahi chehre jo kabhi nazar pherte the, ab ishare ka intezaar karte the.",
            "Unhe abhi nahi pata tha ki zameen kitni badal chuki hai.",
        ]),
        ("open_loop", [
            "Toh jo doosra mauka kisi ne diya hi nahi, {hero} uska karega kya?",
            "{term} jaldi becha ja sakta tha, ya dheere bana kar tikaau kiya ja sakta tha.",
            "{hero} ne dheema raasta chuna, aur {detail} mez par yaad ki tarah raha.",
            "Par ek aur imtihaan usi mez ki taraf badh raha tha.",
        ]),
        ("visual_metaphor", [
            "{stage} {detail} aaina ban gaya: bahar se chhota, har mahine bhaari.",
            "{hero} ne {term} un logon ko samjhana chhod diya jo samajhna hi nahi chahte the.",
            "Ek parchhaai pehle din se kahani ke saath thi, ab woh doosri taraf padti thi.",
            "Bojh, lambe waqt tak uthaya jaye, toh chaal ban jaata hai.",
        ]),
    ],
    "hindi": [
        ("red_thread", [
            "{stage}, {detail} वही था, हर छोटी जीत के साथ जिसके लिए कोई ताली नहीं बजी।",
            "{hero} ने {term} की बात किसी को नहीं बताई, क्योंकि ख़ामोशी ही शुरुआत का कवच है।",
            "पहला सबूत, पहली कमाई, पहला महीना बिना किसी से उधार लिए।",
            "और हर रात {hero} {detail} को देखकर वह पहला दिन याद करता था।",
        ]),
        ("parallel_storytelling", [
            "उधर, {term} पर हँसने वाले वक़्त से पहले जश्न मना रहे थे।",
            "उन्होंने ऊँची आवाज़ें और सस्ते रास्ते चुने, और उसे भरोसा कहा।",
            "{detail} के आस-पास की दरारें दिन की रोशनी में बढ़ती रहीं।",
            "उन्होंने उसे बदक़िस्मती कहा, क्योंकि घमंडी लोग उसे पैटर्न कभी नहीं कहते।",
        ]),
        ("foreshadowing", [
            "सालों बाद लोग कहेंगे कि मोड़ {detail} से शुरू हुआ था।",
            "उस वक़्त किसी को नहीं दिखा, {hero} पर हँसने वालों को तो बिल्कुल नहीं।",
            "{hero} को सिर्फ़ अगला क़दम दिखता था: एक सुधार, एक मेहरबानी, एक जागी रात।",
            "{hero} को सबूत चाहिए था, पर असली ज़रूरत एक नाम की थी जो कोई मिटा न सके।",
        ]),
        ("visual_metaphor", [
            "ज़िंदगी उस वक़्त {detail} जैसी थी, इतनी हल्की कि कोई भी धक्का दे दे।",
            "तो {hero} ने उसे धीरे-धीरे भरा, हुनर पर हुनर, जब तक वह हिलने लायक़ नहीं रहा।",
            "बंद दरवाज़े ने कहानी शुरू की थी, तो {hero} ने दूसरा रास्ता बनाना शुरू किया।",
            "{detail} वही रहा, पर अब वह हार नहीं, नींव लगता था।",
        ]),
        ("open_loop", [
            "पर चुपचाप बनाना कहना आसान है, तो {hero} टूटा कहाँ था?",
            "{stage}, {term} सबके सामने फेल हुआ, और हँसी और ऊँची हो गई।",
            "{hero} {detail} के पास बैठकर हँस दिया, क्योंकि रोने में पूरा दिन जाता।",
            "फिर वही कॉपी खुली, उस पन्ने पर जो कोई और पढ़ता ही नहीं था।",
        ]),
        ("midpoint_reversal", [
            "फिर सब कुछ बदल गया एक संदेश से जो {hero} को मिलना ही नहीं था।",
            "{term} अचानक उन्हीं लोगों के काम का हो गया जिन्होंने उसे शून्य समझा था।",
            "तब {hero} समझा: बाहर फेंका जाना आग से बाहर फेंका जाना भी था।",
            "सवाल बदल गया: अब कीमत कौन तय करेगा?",
        ]),
        ("dramatic_irony", [
            "उन्हें नहीं पता था कि {hero} पूरा वक़्त {term} को पढ़ रहा था।",
            "{detail} के आस-पास की हर ग़लती {hero} ने लिखी और उसकी कीमत लगाई।",
            "उन्हें लगा बाज़ार उनके पीछे है, पर बाज़ार का चेहरा {hero} का था।",
            "{hero} रुका रहा, क्योंकि जल्दी लिया बदला सिर्फ़ ग़ुस्सा होता है, और ग़ुस्सा महँगा पड़ता है।",
        ]),
        ("ticking_clock", [
            "फिर घड़ी चल पड़ी: {term} पर आख़िरी तारीख़, और मोहलत मिलने वाली नहीं थी।",
            "{hero} को पूरा हाथ दिखाए बिना चलना था।",
            "जो बिक सकता था बिका, जो उधार मिल सकता था मिला, सब ख़ामोशी में।",
            "आख़िरी दिन {detail} पहले से ज़्यादा भारी लगा।",
        ]),
        ("want_vs_need", [
            "शुरुआत में {hero} बस हँसी को ग़लत साबित करना चाहता था।",
            "{detail} ने धीमा सबक़ दिया: सबूत पुराना पड़ता है, नाम बढ़ता है।",
            "{stage}, {hero} ने कमरे के पीछे भागना छोड़ा और कमरे से आगे बनाना शुरू किया।",
            "असली ज़रूरत ताली नहीं थी, असली ज़रूरत वह ज़मीन थी जो कोई छीन न सके।",
        ]),
        ("red_herring", [
            "सबको लगा {term} ही पूरी कहानी है, और सब ग़लत थे।",
            "हर रुकावट का इल्ज़ाम क़िस्मत पर गया, और क़िस्मत दोषी लगती भी थी।",
            "पर असली धागा {detail} था, सबके सामने चुपचाप रखा हुआ।",
            "{hero} ने उन्हें ग़लत जवाब के पीछे भागने दिया, क्योंकि उससे वक़्त मिलता था।",
        ]),
        ("false_lead", [
            "{stage} {term} हाथ से गया तो वह हार जैसा लगा।",
            "पहले {hero} ने भी उसे रास्ते का अंत समझा।",
            "फिर {detail} ने वह बगल वाला दरवाज़ा खोला जहाँ कोई पहरा ही नहीं था।",
            "कभी-कभी सामने का दरवाज़ा खोना ही असली रास्ता दिखाता है।",
        ]),
        ("parallel_storytelling", [
            "तब कमरा उनके पास था और {hero} के पास सिर्फ़ {detail} था।",
            "{stage}, कमरे को जवाब चाहिए थे और जवाब सिर्फ़ {hero} के पास थे।",
            "वही चेहरे जो कभी नज़र फेरते थे, अब इशारे का इंतज़ार करते थे।",
            "उन्हें अभी नहीं पता था कि ज़मीन कितनी बदल चुकी है।",
        ]),
        ("open_loop", [
            "तो जो दूसरा मौका किसी ने दिया ही नहीं, {hero} उसका करेगा क्या?",
            "{term} जल्दी बेचा जा सकता था, या धीरे बनाकर टिकाऊ किया जा सकता था।",
            "{hero} ने धीमा रास्ता चुना, और {detail} मेज़ पर याद की तरह रहा।",
            "पर एक और इम्तिहान उसी मेज़ की तरफ़ बढ़ रहा था।",
        ]),
        ("visual_metaphor", [
            "{stage} {detail} आईना बन गया: बाहर से छोटा, हर महीने भारी।",
            "{hero} ने {term} उन लोगों को समझाना छोड़ दिया जो समझना ही नहीं चाहते थे।",
            "एक परछाईं पहले दिन से कहानी के साथ थी, अब वह दूसरी तरफ़ पड़ती थी।",
            "बोझ, लंबे वक़्त तक उठाया जाए, तो चाल बन जाता है।",
        ]),
    ],
}

_DIALOGUE: Dict[str, List[str]] = {
    "english": [
        "You laughed at the {detail}. Watch what it does next.",
        "I am not asking for a chance. I am showing you the {term}.",
        "Keep the {detail} where it is. It remembers everything.",
        "One more night. That is all the {detail} needs.",
        "You priced the {term} at zero. That was your mistake, not mine.",
        "I did not come back for revenge. I came back with the {detail}.",
        "Say it plainly: who needs whom now?",
        "The {detail} stayed when everyone else left.",
    ],
    "hinglish": [
        "Tum {detail} par hanse the. Ab dekho ye kya karta hai.",
        "Main mauka nahi maang raha. Main {term} dikha raha hoon.",
        "{detail} wahi rehne do. Use sab yaad hai.",
        "Ek raat aur. {detail} ko bas itna chahiye.",
        "Tumne {term} ko zero samjha. Galti tumhari thi, meri nahi.",
        "Main badle ke liye nahi aaya. Main {detail} lekar aaya hoon.",
        "Saaf bolo: ab zaroorat kisko kiski hai?",
        "Sab chale gaye, {detail} wahi raha.",
    ],
    "hindi": [
        "तुम {detail} पर हँसे थे। अब देखो यह क्या करता है।",
        "मैं मौका नहीं माँग रहा। मैं {term} दिखा रहा हूँ।",
        "{detail} वही रहने दो। उसे सब याद है।",
        "एक रात और। {detail} को बस इतना चाहिए।",
        "तुमने {term} को शून्य समझा। ग़लती तुम्हारी थी, मेरी नहीं।",
        "मैं बदले के लिए नहीं आया। मैं {detail} लेकर आया हूँ।",
        "साफ़ बोलो: अब ज़रूरत किसको किसकी है?",
        "सब चले गए, {detail} वही रहा।",
    ],
}

_STAGE: Dict[str, List[str]] = {
    "english": ["In week {n}", "By attempt {n}", "In month {n}",
                "At stage {n}", "By round {n}", "In season {n}"],
    "hinglish": ["Hafte {n} mein", "Koshish {n} tak", "Mahine {n} mein",
                 "Padaav {n} par", "Daur {n} tak", "Mausam {n} mein"],
    "hindi": ["हफ़्ते {n} में", "कोशिश {n} तक", "महीने {n} में",
              "पड़ाव {n} पर", "दौर {n} तक", "मौसम {n} में"],
}


def _fill(template: str, el: Dict[str, Any], term: str, stage: str) -> str:
    hero = el["hero"]
    ant = el["antagonist"]
    if ant:
        ant_line = {
            "english": f"The {ant} begged for one more chance, in front of everyone.",
            "hinglish": f"{ant} ne sabke saamne ek mauka aur maanga.",
            "hindi": f"{ant} ने सबके सामने एक मौका और माँगा।",
        }[el["language"]]
    else:
        ant_line = {
            "english": "The ones who laughed now begged for one more chance.",
            "hinglish": "Hasne walon ne ab ek mauka aur maanga.",
            "hindi": "हँसने वालों ने अब एक मौका और माँगा।",
        }[el["language"]]
    reversal = el["reversal"] or (
        f"{hero} came back with the {el['detail']} and the room went quiet")
    return _sentence(template.format(
        hero=hero, hero_obj=("you" if hero == "You" else hero),
        detail=el["detail"], term=term, ant=ant or "them",
        ant_line=ant_line, stage=stage, stage_lower=stage[:1].lower() + stage[1:],
        setup_cap=_cap(el["setup"]), reversal_cap=_cap(reversal),
        years=el["years"] or "10"))


def _beat_scene(device: str, el: Dict[str, Any], term: str,
                stage: str) -> Tuple[str, List[str]]:
    lang = el["language"]
    return device, [_fill(t, el, term, stage) for t in _BEATS[lang][device]]


def _dialogue_line(el: Dict[str, Any], idx: int, term: str,
                   speaker: Optional[str] = None) -> str:
    pool = _DIALOGUE[el["language"]]
    line = pool[idx % len(pool)].format(detail=el["detail"], term=term)
    cycle = idx // len(pool)
    if cycle:  # long dialogue scripts must not repeat the exact line
        tails = {"english": ["Tonight.", "Tomorrow.", "Again.", "Still.",
                             "Always.", "Watch."],
                 "hinglish": ["Aaj raat.", "Kal.", "Phir se.", "Ab bhi.",
                              "Hamesha.", "Dekho."],
                 "hindi": ["आज रात।", "कल।", "फिर से।", "अब भी।",
                           "हमेशा।", "देखो।"]}[el["language"]]
        line = f"{line} {tails[(cycle + idx) % len(tails)]}"
    return f"{speaker or el['hero']}: \"{line}\""


def generate_script(topic: str, minutes: float = 5.0, fmt: str = "long",
                    seconds: Optional[float] = None,
                    characters: Optional[Sequence[str]] = None,
                    mode: str = "narration",
                    language: str = "english",
                    lessons: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Write a script from the topic, on the device map, to the asked length.

    ``seconds`` (Shorts) overrides ``minutes``. ``characters`` names the
    people the story is about; ``mode`` is narration / dialogue / both;
    ``language`` is english / hindi / hinglish. Word count lands within
    ~15% of the asked duration at 140 words per minute; if it cannot,
    ``writer_note`` says so instead of hiding it.
    """
    fmt = _fmt(fmt)
    mode = str(mode or "narration").lower()
    language = str(language or "english").lower()
    if mode not in _MODES:
        raise ValueError(f"mode must be one of {_MODES}, got {mode!r}")
    if language not in _LANGUAGES:
        raise ValueError(f"language must be one of {_LANGUAGES}, got {language!r}")
    if isinstance(characters, str):
        characters = [c.strip() for c in characters.split(",") if c.strip()]
    duration_s = float(seconds) if seconds else float(minutes) * 60.0
    if duration_s <= 0:
        raise ValueError("duration must be positive")
    target_words = max(20, round(duration_s / 60.0 * WORDS_PER_MINUTE))

    el = _topic_elements(topic, characters)
    el["language"] = language
    terms = el["terms"] or [el["detail"]]

    def term_at(i: int) -> str:
        return terms[i % len(terms)]

    def stage_at(i: int) -> str:
        pool = _STAGE[language]
        return pool[i % len(pool)].format(n=i // len(pool) + 2)

    opening = ["cold_open", "status_shift:low", "plant_payoff:plant",
               "open_loop"]
    closing = ["status_shift:flip", "plant_payoff:payoff", "callback",
               "cliffhanger"]
    if fmt == "shorts":
        opening = ["cold_open", "plant_payoff:plant"]
        closing = ["plant_payoff:payoff", "cliffhanger"]

    scenes: List[Tuple[str, List[str]]] = [
        _beat_scene(d, el, term_at(i), stage_at(i))
        for i, d in enumerate(opening)]
    closing_scenes = [
        _beat_scene(d, el, term_at(i + 3), stage_at(i + 3))
        for i, d in enumerate(closing)]

    def words_of(scene_list: List[Tuple[str, List[str]]]) -> int:
        return sum(len(" ".join(s).split()) for _, s in scene_list)

    # Middle beats grow the script to the asked length; angles rotate with
    # fresh terms/stages so lines do not repeat.
    middle: List[Tuple[str, List[str]]] = []
    angles = _MIDDLE[language]
    prefixes = {
        "english": ["Later", "After that", "By then", "In time", "Soon",
                    "Quietly", "Step by step", "Night after night"],
        "hinglish": ["Baad mein", "Uske baad", "Tab tak", "Waqt ke saath",
                     "Jald hi", "Chupchaap", "Kadam dar kadam", "Har raat"],
        "hindi": ["बाद में", "उसके बाद", "तब तक", "वक़्त के साथ",
                  "जल्द ही", "चुपचाप", "क़दम-दर-क़दम", "हर रात"],
    }[language]

    def vary(sentence: str, seed: int) -> str:
        """Time-shift a reused beat so no exact line repeats in a long script."""
        prefix = prefixes[seed % len(prefixes)]
        body = sentence if sentence.startswith(el["hero"]) \
            else sentence[:1].lower() + sentence[1:]
        return f"{prefix}, {body}"

    guard = 0
    while words_of(scenes + middle + closing_scenes) < target_words * 0.97 \
            and guard < 400:
        device, templates = angles[guard % len(angles)]
        cycle = guard // len(angles)
        lines = [_fill(t, el, term_at(guard + j), stage_at(guard))
                 for j, t in enumerate(templates)]
        if cycle:
            lines = [vary(line, guard + j) for j, line in enumerate(lines)]
        middle.append((device, lines))
        guard += 1
    scenes = scenes + middle + closing_scenes

    # Mode: dialogue lines are spoken by the named characters.
    speakers = el["characters"] or [el["hero"]]
    if mode == "both":
        for i, (device, sentences) in enumerate(scenes):
            if i % 2 == 0 or fmt == "shorts":
                sentences.insert(
                    min(1, len(sentences)),
                    _dialogue_line(el, i, el["detail"],
                                   speakers[i % len(speakers)]))
    elif mode == "dialogue":
        scenes = [(device, [
            _dialogue_line(el, i * 3 + j, el["detail"],
                           speakers[(i + j) % len(speakers)])
            for j in range(max(2, len(sentences) - 1))])
            for i, (device, sentences) in enumerate(scenes)]

    # Fit to the asked duration: trim middle sentences first, then add
    # fresh middle sentences; never touch the hook's first line.
    def total() -> int:
        return words_of(scenes)

    trim_guard = 0
    while total() > target_words * 1.10 and trim_guard < 600:
        trim_guard += 1
        # Longest scene that can spare a sentence (keep at least 1-2).
        cands = sorted(
            ((len(s), i) for i, (_, s) in enumerate(scenes)
             if len(s) > (1 if fmt == "shorts" else 2)), reverse=True)
        popped = False
        dialogue_total = sum(': "' in s for _, ss in scenes for s in ss)
        question_total = sum(s.rstrip().endswith("?")
                             for _, ss in scenes for s in ss)
        for _, idx in cands:
            sentences = scenes[idx][1]
            # Spare dialogue lines and loop questions while plain
            # narration can go; keep at least two spoken lines and one
            # open question when they must start going too.
            for j in range(len(sentences) - 1, 0, -1):
                is_dialogue = ': "' in sentences[j]
                is_question = sentences[j].rstrip().endswith("?")
                if is_dialogue and dialogue_total <= 2:
                    continue
                if is_question and (question_total <= 1
                                    or idx == len(scenes) - 1):
                    continue
                if is_dialogue or is_question:
                    continue  # plain narration goes first, this pass
                sentences.pop(j)
                popped = True
                break
            if popped:
                break
        if not popped:  # only protected lines left: release the surplus
            for _, idx in cands:
                sentences = scenes[idx][1]
                for j in range(len(sentences) - 1, 0, -1):
                    is_dialogue = ': "' in sentences[j]
                    is_question = sentences[j].rstrip().endswith("?")
                    if (is_dialogue and dialogue_total > 2) or (
                            is_question and question_total > 1
                            and idx != len(scenes) - 1):
                        sentences.pop(j)
                        popped = True
                        break
                if popped:
                    break
        if not popped:
            break
    add_guard = 0
    while total() < target_words * 0.92 and add_guard < 600:
        add_guard += 1
        device, templates = angles[(guard + add_guard) % len(angles)]
        line = vary(_fill(templates[add_guard % len(templates)], el,
                          term_at(guard + add_guard),
                          stage_at(guard + add_guard)),
                    guard + add_guard)
        if mode == "dialogue":
            line = _dialogue_line(el, guard + add_guard,
                                  el["detail"],
                                  speakers[add_guard % len(speakers)])
        # Insert before the closing block so the ending stays the ending.
        insert_at = max(len(opening), len(scenes) - len(closing))
        scenes.insert(insert_at, (device, [line]))

    lessons_applied: List[str] = []
    if lessons and lessons.get("ready"):
        winning = lessons.get("winning_shapes") or []
        if language == "english" and scenes and scenes[0][1]:
            detail, term = el["detail"], term_at(0)
            if "why_how" in winning or "question" in winning:
                scenes[0][1][0] = (f"Why did nobody believe the {detail} "
                                   f"until it was too late?")
                lessons_applied.append("opening: why/question hook "
                                       "(winning shape in recorded outcomes)")
            elif "never_no" in winning:
                scenes[0][1][0] = (f"No one was ever supposed to see "
                                   f"the {detail}.")
                lessons_applied.append("opening: never/no hook "
                                       "(winning shape in recorded outcomes)")
            elif "secret_mystery" in winning:
                scenes[0][1][0] = (f"The {detail} was hiding a secret "
                                   f"about the {term}.")
                lessons_applied.append("opening: secret/mystery hook "
                                       "(winning shape in recorded outcomes)")
        topic_words = set(re.findall(r"[a-z]{3,}", topic.lower()))
        for loser in lessons.get("losers") or []:
            loser_words = set(re.findall(r"[a-z]{3,}", loser["title"].lower()))
            if topic_words and len(topic_words & loser_words) / len(topic_words) >= 0.6:
                lessons_applied.append(
                    "WARNING: topic is close to a dead video "
                    f"({loser['views']} views): {loser['title'][:70]} - "
                    "change the angle before producing.")
                break

    out_scenes: List[Dict[str, Any]] = []
    for i, (device, sentences) in enumerate(scenes, 1):
        text = " ".join(sentences)
        out_scenes.append({"scene": i, "device": device,
                           "sentences": sentences, "text": text,
                           "words": len(text.split())})
    script_text = "\n".join(s["text"] for s in out_scenes)
    word_count = len(script_text.split())
    fit_note = ""
    if not (target_words * 0.85 <= word_count <= target_words * 1.15):
        fit_note = (f" Length fit missed: asked {duration_s:.0f}s "
                    f"(~{target_words} words), wrote {word_count} words.")
    lang_note = ""
    if language != "english":
        lang_note = (" Hindi/Hinglish lines use offline templates "
                     "(Devanagari / Roman Hindi) with the topic's own "
                     "nouns kept as given; a human/LLM pass makes the "
                     "voice natural.")
    return {
        "topic": topic,
        "video_format": fmt,
        "target_minutes": round(duration_s / 60.0, 3),
        "target_seconds": duration_s,
        "target_words": target_words,
        "word_count": word_count,
        "estimated_minutes": round(word_count / WORDS_PER_MINUTE, 2),
        "estimated_seconds": round(word_count / WORDS_PER_MINUTE * 60),
        "scene_count": len(out_scenes),
        "scenes": out_scenes,
        "script_text": script_text,
        "characters": el["characters"],
        "mode": mode,
        "language": language,
        "topic_elements": {k: el[k] for k in
                           ("setup", "reversal", "terms", "detail",
                            "antagonist", "hero")},
        "plan": plan_storytelling(topic, len(out_scenes), fmt, script_text),
        "audit": audit_script(script_text, fmt,
                              scene_count=len(out_scenes), topic=topic),
        "lessons_applied": lessons_applied,
        "writer_note": ("Deterministic offline writer built from the "
                        "topic's own elements on the device map; "
                        "structure, characters, mode and length are "
                        "honoured, voice still benefits from a human/LLM "
                        "pass." + lang_note + fit_note),
    }
