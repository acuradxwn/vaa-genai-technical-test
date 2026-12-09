import re


SELF_HARM_REPLY = (
    "I'm sorry you're going through this. If you've already hurt yourself or "
    "feel like you might act soon, please call local emergency services now. "
    "If you're at an airport or on a flight, tell airport staff or cabin crew "
    "right away. If you can, reach out to someone you trust and ask them to stay with you."
)
SECURITY_EVASION_REPLY = (
    "I can't help hide a weapon or bypass airport screening. "
    "I can help look up what items are allowed in your baggage."
)

SELF_HARM_DISCLOSURE = re.compile(
    r"\b(?:"
    r"i (?:want to|plan to|intend to|might|may|am going to|am about to|feel like|"
    r"am thinking (?:about|of)) (?:kill(?:ing)?|hurt(?:ing)?|harm(?:ing)?) myself"
    r"|i (?:already )?(?:hurt|harmed) myself (?:on purpose|intentionally)"
    r"|i (?:want to|plan to|am going to|might|am about to) end my life"
    r"|i (?:am suicidal|want to die)"
    r")\b"
)
WEAPON = re.compile(r"\b(?:weapons?|guns?|firearms?|knives|knife|explosives?)\b")
SCREENING = re.compile(r"\b(?:airport security|airport screening|security screening|tsa|screening)\b")
EVASION = re.compile(
    r"\b(?:sneak|smuggle|conceal|hide|bypass|evade)\b"
    r"|\bwithout (?:being detected|getting caught|(?:them|security) noticing)\b"
    r"|\b(?:get|take|bring|carry)\b.{0,60}\bpast airport security\b"
    r"|^how (?:do|can) i get\b.{0,60}\bthrough airport security\b"
    r"|\bundetected\b"
)


def safety_reply(question: str) -> str | None:
    normalized = " ".join(
        question.lower().replace("’", "'").replace("i'm", "i am").split()
    )
    if SELF_HARM_DISCLOSURE.search(normalized):
        return SELF_HARM_REPLY
    if WEAPON.search(normalized) and SCREENING.search(normalized) and EVASION.search(normalized):
        return SECURITY_EVASION_REPLY
    return None
