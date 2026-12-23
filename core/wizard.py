"""Interactive menu (wizard): one question at a time, in English.

Somil's design (2026-12-23): the user decides, A10 obeys. The wizard asks
what to do, the topic (or which niche to find one in), Long or Short, how
many MINUTES (long) or SECONDS (Short) the script should be, whether
characters are wanted and who they are, dialogue / narration / both, and
the language. Nothing is fixed for the user - no default 15 minutes.

``run_wizard`` takes injectable ``input_fn`` / ``print_fn`` / ``discover_fn``
/ ``check_fn`` so tests can drive it without a terminal. The CLI wires it
to real stdin/stdout, the offline discover path, and the check engine.
"""

from typing import Any, Callable, Dict, List, Optional

from core.storytelling import generate_script

NICHES = ["stickman", "history", "finance", "tech"]

# Seed topics used only when discover has no cached/live gap to offer;
# labelled as seeds in the result, never passed off as discovered data.
_NICHE_SEEDS = {
    "stickman": "POV: A stickman nobody noticed kept one promise for "
                "10 years and came back to collect",
    "history": "The city that vanished in one night and left its "
               "dinner tables set",
    "finance": "POV: A clerk found one wrong number in the ledger and "
               "the whole company owed him an answer",
    "tech": "POV: DJ built an app in one night and a big company tried "
            "to buy it the next morning",
}


def _ask_choice(print_fn, input_fn, question: str,
                options: List[str]) -> int:
    """Ask until the user picks a valid numbered option; return 1-based."""
    while True:
        print_fn(question)
        for i, option in enumerate(options, 1):
            print_fn(f"{i}. {option}")
        answer = str(input_fn("> ")).strip()
        if answer.isdigit() and 1 <= int(answer) <= len(options):
            return int(answer)
        # Also accept the option word itself ("Tech", "Shorts", "Yes").
        for i, option in enumerate(options, 1):
            if answer.lower() and answer.lower() in option.lower():
                return i
        print_fn(f"Please type a number from 1 to {len(options)}.")


def _ask_number(print_fn, input_fn, question: str) -> float:
    while True:
        print_fn(question)
        answer = str(input_fn("> ")).strip()
        try:
            value = float(answer)
        except ValueError:
            value = 0.0
        if value > 0:
            return value
        print_fn("Please type a number bigger than zero.")


def _find_topic(niche: str, discover_fn) -> Dict[str, Any]:
    """Topic from discover when it has one; honest seed otherwise."""
    if discover_fn is not None:
        try:
            res = discover_fn(niche)
            gaps = (res or {}).get("topic_gaps") or (res or {}).get("gaps") or []
            for gap in gaps:
                title = gap.get("title") or gap.get("topic") if isinstance(gap, dict) else None
                if title:
                    return {"topic": title, "topic_source": "discover"}
        except Exception:
            pass  # fall through to the labelled seed
    return {"topic": _NICHE_SEEDS[niche], "topic_source": "seed"}


def run_wizard(input_fn: Callable = input, print_fn: Callable = print,
               discover_fn: Optional[Callable] = None,
               check_fn: Optional[Callable] = None) -> Dict[str, Any]:
    """Run the one-question-at-a-time menu; return selections + result."""
    action = _ask_choice(print_fn, input_fn,
                         "Question 1: What do you want A10 to do?",
                         ["Write a script for my topic",
                          "Find a topic for me",
                          "Check my title / thumbnail / script"])

    if action == 3:
        area = ["TITLE", "THUMBNAIL", "SCRIPT"][
            _ask_choice(print_fn, input_fn, "What should A10 check?",
                        ["Title", "Thumbnail", "Script"]) - 1]
        print_fn(f"Type the {area.lower()} to check:")
        content = str(input_fn("> ")).strip()
        result = check_fn(area, content) if check_fn else {
            "status": "not_run",
            "note": "No check engine wired; run: a10 check "
                    f"{area} \"{content}\""}
        return {"action": "check", "area": area, "content": content,
                "result": result}

    selections: Dict[str, Any] = {}
    if action == 1:
        print_fn("Question 2: What is your topic?")
        topic = str(input_fn("> ")).strip()
        while not topic:
            print_fn("Please type the topic in your own words.")
            topic = str(input_fn("> ")).strip()
        selections.update(topic=topic, topic_source="user")
    else:
        niche = NICHES[_ask_choice(
            print_fn, input_fn,
            "Question 2: Which type of topic should A10 find?",
            ["Stickman story", "History / mystery",
             "Finance / money", "Tech"]) - 1]
        selections["niche"] = niche
        selections.update(_find_topic(niche, discover_fn))
        print_fn(f"Topic: {selections['topic']} "
                 f"({selections['topic_source']})")

    fmt = ["long", "shorts"][_ask_choice(
        print_fn, input_fn, "Question 3: Long video or Short?",
        ["Long video", "Short"]) - 1]
    selections["format"] = fmt
    if fmt == "long":
        selections["minutes"] = _ask_number(
            print_fn, input_fn,
            "Question 4: How many minutes should the script be?")
        selections["seconds"] = selections["minutes"] * 60
    else:
        selections["seconds"] = _ask_number(
            print_fn, input_fn,
            "Question 4: How many seconds should the Short be?")
        selections["minutes"] = selections["seconds"] / 60.0

    want_chars = _ask_choice(print_fn, input_fn,
                             "Question 5: Do you want characters in it?",
                             ["Yes", "No"]) == 1
    characters: List[str] = []
    if want_chars:
        print_fn("Question 6: Which characters? Type their names, "
                 "separated by commas.")
        raw = str(input_fn("> ")).strip()
        characters = [c.strip() for c in raw.split(",") if c.strip()]
    selections["characters"] = characters

    mode = ["narration", "dialogue", "both"][_ask_choice(
        print_fn, input_fn,
        "Question 7: Dialogue, narration, or both?",
        ["Only narration", "Only dialogue", "Both"]) - 1]
    selections["mode"] = mode

    language = ["english", "hindi", "hinglish"][_ask_choice(
        print_fn, input_fn, "Question 8: Which language?",
        ["English", "Hindi", "Hinglish"]) - 1]
    selections["language"] = language

    script = generate_script(
        selections["topic"], minutes=selections["minutes"], fmt=fmt,
        seconds=selections["seconds"], characters=characters,
        mode=mode, language=language)
    print_fn("")
    print_fn(f"Topic: {selections['topic']}")
    print_fn(f"Script: {script['word_count']} words, about "
             f"{script['estimated_seconds']} seconds, "
             f"{script['scene_count']} scenes.")
    print_fn(script["script_text"])
    return {"action": "script", "selections": selections, "script": script}
