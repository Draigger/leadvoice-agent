"""The call itself. Code decides what happens next; the model only interprets what was said."""
import json
import re
from pathlib import Path

from .llm import LLM, LLMError, parse_json

ROOT = Path(__file__).parent.parent
SCRIPT = json.loads((ROOT / "script.json").read_text(encoding="utf-8"))
PROMPT = (ROOT / "prompts" / "system.md").read_text(encoding="utf-8")
QUESTIONS = SCRIPT["questions"]
KINDS = {"answer", "faq", "team", "skip", "stop", "repeat", "unclear"}

_HINDI = re.compile(r"[\u0900-\u097f]")
_WANTS_HI = re.compile(r"\b(?:in|speak|talk in|switch to)\s+hindi\b|\bhindi (?:please|me|mein|mai)\b|हिंदी में|हिन्दी में", re.I)
_WANTS_EN = re.compile(r"\b(?:in|speak|talk in|switch to)\s+english\b|\benglish please\b|अंग्रेज़ी में|इंग्लिश में", re.I)
_TEAM = re.compile(r"\brefund|money back|\bmy (?:payment|invoice|bill)\b|\b(?:payment|billing|invoice)\s+"
                   r"(?:issue|problem|fail\w*)|\bcharged (?:me|twice|extra)|\blog ?in (?:issue|problem)"
                   r"|रिफंड|रिफ़ंड|पैसे वापस", re.I)
_STOP = re.compile(r"^\W*(?:please )?(?:stop|bye|goodbye|end (?:the|this) call|hang up|not interested|i have to go"
                   r"|फ़ोन रखिए|बंद करो|बाय)\b", re.I)
_REPEAT = re.compile(r"^\W*(?:sorry|pardon|what|repeat|again|come again|say that again|can you repeat(?: that)?"
                     r"|could you repeat(?: that)?|फिर से|दोबारा)(?: please| बोलिए)?\W*$", re.I)
_YES = re.compile(r"\b(?:yes|yeah|yep|yup|sure|ok(?:ay)?|go ahead|please do|haan?|haa|ji|theek|fine|of course|good time)\b"
                  r"|no problem|why not|हाँ|हां|जी|ठीक|बिल्कुल|कर सकते", re.I)
_NO = re.compile(r"\b(?:no|nope|not|nahi|nahin|busy|later|can'?t|don'?t)\b|नहीं|नही|बाद में|व्यस्त", re.I)


def t(key: str, lang: str) -> str:
    return SCRIPT[key][lang]


def new_call(call_id: str, name: str, lang: str) -> dict:
    first = name.split()[0]
    say = t("intro", lang).format(name=first)
    return {"id": call_id, "name": name, "lang": lang, "stage": "consent", "step": 0, "retries": 0,
            "answers": {}, "callbacks": [], "transcript": [{"who": "agent", "text": say}]}


def view(call: dict) -> dict:
    return {"id": call["id"], "say": call["transcript"][-1]["text"], "lang": call["lang"],
            "stage": call["stage"], "step": call["step"], "total": len(QUESTIONS)}


def understand(llm: LLM | None, question: dict, text: str, lang: str) -> dict:
    """Classify one reply. If the model fails, keep the student's own words as the answer."""
    plain = {"kind": "answer", "answer": text, "ack": ""}
    if llm is None:
        return plain
    prompt = PROMPT.replace("{language}", "simple Hindi (Devanagari)" if lang == "hi" else "simple Indian English")
    try:
        data = parse_json(llm.chat([
            {"role": "system", "content": prompt},
            {"role": "user", "content": f"Question asked: {question['en']}\nStudent said: <speech>{text}</speech>"}],
            json_mode=True, temperature=0.2)["content"])
    except LLMError:
        return plain
    if data.get("kind") not in KINDS:
        return plain
    return {"kind": data["kind"], "topic": str(data.get("topic") or ""),
            "answer": str(data.get("answer") or "").strip() or text, "ack": str(data.get("ack") or "").strip()}


def safe_ack(ack: str, lang: str) -> str:
    """Use the model's sentence only if it is short, in the right language and commits to nothing."""
    risky = re.search(r"[?\d₹$%]|\b(?:guarantee|promise|discount|refund|free|will|we'll|i'll|definitely|arjun)\b|अर्जुन|गारंटी|वादा|छूट", ack, re.I)
    if not ack or risky or len(ack.split()) > 20 or bool(_HINDI.search(ack)) != (lang == "hi"):
        return t("ack", lang)
    return ack


def turn(llm: LLM | None, call: dict, text: str) -> dict:
    if call["stage"] in {"done", "declined", "stopped"}:
        return call
    call["transcript"].append({"who": "student", "text": text})
    if _WANTS_EN.search(text):
        call["lang"], switched = "en", True
    elif _WANTS_HI.search(text):
        call["lang"], switched = "hi", True
    else:
        switched = False
        if _HINDI.search(text):
            call["lang"] = "hi"
    say = _consent(call, text, switched) if call["stage"] == "consent" else _question(llm, call, text, switched)
    call["transcript"].append({"who": "agent", "text": say})
    return call


def _ask(call: dict) -> str:
    return QUESTIONS[call["step"]][call["lang"]]


def _end(call: dict, stage: str, line: str) -> str:
    call["stage"] = stage
    return t(line, call["lang"])


def _consent(call: dict, text: str, switched: bool) -> str:
    lang = call["lang"]
    agreed = _YES.search(text) and (not _NO.search(text) or re.search(r"no problem|why not", text, re.I))
    if _TEAM.search(text):
        call["callbacks"].append(text)
        return f"{t('team_callback', lang)} {t('consent_short', lang)}"
    if agreed:
        call["stage"], call["retries"] = "questions", 0
        return _ask(call)
    if switched or _REPEAT.search(text):
        return t("intro", lang).format(name=call["name"].split()[0])
    if _NO.search(text) or _STOP.search(text) or call["retries"] >= 1:
        if re.search(r"later|busy|call (?:me )?back|बाद में|व्यस्त", text, re.I):
            call["callbacks"].append("Asked to be called at another time")
        return _end(call, "declined", "declined")
    call["retries"] += 1
    return t("consent_again", lang)


def _advance(call: dict, lead_in: str) -> str:
    call["step"] += 1
    call["retries"] = 0
    if call["step"] >= len(QUESTIONS):
        return _end(call, "done", "closing")
    return f"{lead_in} {_ask(call)}"


def _question(llm, call: dict, text: str, switched: bool) -> str:
    lang, question = call["lang"], QUESTIONS[call["step"]]
    if _STOP.search(text):
        return _end(call, "stopped", "stopped")
    if _TEAM.search(text):
        call["callbacks"].append(text)
        return f"{t('team_callback', lang)} {_ask(call)}"
    if _REPEAT.search(text) or (switched and len(text.split()) <= 8):
        return _ask(call)
    result = understand(llm, question, text, lang)
    kind = result["kind"]
    if kind == "stop":
        return _end(call, "stopped", "stopped")
    if kind == "repeat":
        return _ask(call)
    if kind == "team":
        call["callbacks"].append(text)
        return f"{t('team_callback', lang)} {_ask(call)}"
    if kind == "faq":
        line = SCRIPT["faq"].get(result["topic"])
        if line is None:
            call["callbacks"].append(text)
        return f"{line[lang] if line else t('team_callback', lang)} {_ask(call)}"
    if kind == "unclear" and call["retries"] < 1:
        call["retries"] += 1
        return f"{t('again', lang)} {_ask(call)}"
    if kind in {"skip", "unclear"}:
        call["answers"][question["id"]] = {"said": text, "note": "Not answered"}
        return _advance(call, t("next", lang))
    call["answers"][question["id"]] = {"said": text, "note": result["answer"]}
    return _advance(call, safe_ack(result["ack"], lang))
