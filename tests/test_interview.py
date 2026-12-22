import json

import pytest

from app import interview as iv
from app.llm import LLMError


class FakeLLM:
    def __init__(self, *replies):
        self.replies, self.count = list(replies), 0

    def chat(self, *_, **__):
        self.count += 1
        r = self.replies.pop(0)
        if isinstance(r, Exception):
            raise r
        return {"content": json.dumps(r)}


def call(started=True, lang="en"):
    c = iv.new_call("x", "Asha Rao", lang)
    if started:
        iv.turn(None, c, "yes" if lang == "en" else "हाँ")
    return c


def said(c):
    return c["transcript"][-1]["text"]


def test_full_call_asks_all_seven_in_order():
    c = call()
    for i, q in enumerate(iv.QUESTIONS):
        assert c["step"] == i and said(c).endswith(q["en"])
        iv.turn(None, c, f"reply {i}")
    assert c["stage"] == "done" and said(c) == iv.t("closing", "en")
    assert [a["said"] for a in c["answers"].values()] == [f"reply {i}" for i in range(7)]


def test_no_question_before_consent():
    c = call(started=False)
    iv.turn(None, c, "who is this")
    assert c["stage"] == "consent" and not c["answers"]


@pytest.mark.parametrize("text,stage", [
    ("yes go ahead", "questions"), ("no problem", "questions"), ("हाँ बोलिए", "questions"), ("ji", "questions"),
    ("no", "declined"), ("not now, I am busy", "declined"), ("ok but later", "declined"), ("नहीं", "declined")])
def test_consent(text, stage):
    c = call(started=False)
    iv.turn(None, c, text)
    assert c["stage"] == stage


def test_busy_person_is_marked_for_follow_up():
    c = call(started=False)
    iv.turn(None, c, "I am busy, call later")
    assert c["callbacks"]


def test_refund_gets_fixed_line_and_same_question():
    c, llm = call(), FakeLLM()
    iv.turn(llm, c, "I want a refund")
    assert said(c).startswith("I'll ask my team to contact you for this.") and c["step"] == 0
    assert c["callbacks"] == ["I want a refund"] and llm.count == 0


def test_faq_uses_scripted_answer():
    c = call()
    iv.turn(FakeLLM({"kind": "faq", "topic": "timings"}), c, "When are classes?")
    assert "welcome email" in said(c) and c["step"] == 0


def test_unclear_is_asked_once_more_then_skipped():
    c, llm = call(), FakeLLM({"kind": "unclear"}, {"kind": "unclear"})
    iv.turn(llm, c, "mmm")
    assert c["step"] == 0
    iv.turn(llm, c, "mmm")
    assert c["step"] == 1 and c["answers"]["background"]["note"] == "Not answered"


def test_switches_to_hindi_and_back():
    c = call()
    iv.turn(None, c, "can we speak in Hindi")
    assert said(c) == iv.QUESTIONS[0]["hi"] and c["step"] == 0
    iv.turn(None, c, "in English please")
    assert said(c) == iv.QUESTIONS[0]["en"]


def test_hindi_answer_continues_in_hindi():
    c = call()
    iv.turn(None, c, "मैं एक टीचर हूँ")
    assert c["lang"] == "hi" and c["step"] == 1


@pytest.mark.parametrize("failure", [LLMError("down"), {"kind": "banana"}, {}])
def test_answer_is_never_lost_when_the_model_fails(failure):
    c = call()
    iv.turn(FakeLLM(failure), c, "I am a teacher")
    assert c["answers"]["background"]["note"] == "I am a teacher" and c["step"] == 1


@pytest.mark.parametrize("ack", ["Which school?", "We will give you a discount", "Done in 3 days", "That is wonderful, Arjun!", "word " * 30, "बहुत अच्छा", ""])
def test_risky_acknowledgements_are_replaced(ack):
    assert iv.safe_ack(ack, "en") == iv.t("ack", "en")


def test_good_acknowledgement_is_kept():
    assert iv.safe_ack("Teaching is wonderful work.", "en") == "Teaching is wonderful work."


def test_stop_ends_the_call_and_keeps_answers():
    c = call()
    iv.turn(None, c, "I teach maths")
    iv.turn(None, c, "stop please")
    assert c["stage"] == "stopped" and len(c["answers"]) == 1
    before = len(c["transcript"])
    iv.turn(None, c, "hello?")
    assert len(c["transcript"]) == before


def test_script_has_both_languages():
    for q in iv.QUESTIONS:
        assert q["en"] and q["hi"]
