import re
import unicodedata

from app.agent.schemas import MEMORY_KEYS, Category, MemoryResult
from app.errors import AppError

MEMORY_LIMIT = 8
RETRIEVAL_LIMIT = 4
PROFILE = {Category.NAME.value, Category.LANGUAGE.value, Category.COMMUNICATION.value}

# These checks intentionally cover a small, inspectable set of disclosures.
SENSITIVE = re.compile(
    r"password|passcode|secret|api[ _-]?key|token\b|credential|private[ _-]?key|"
    r"bank|credit card|debit card|routing number|passport|social security|national id|"
    r"address|medical|health|diagnos|patient|medication|prescription|diabet|depress|cancer|"
    r"ethnic|religio|politic|sexual|"
    r"পাসওয়ার্ড|পাসওয়ার্ড|গোপন|এপিআই|ব্যাংক|ঠিকানা|রোগ|স্বাস্থ্য|ঔষধ|ধর্ম|জাতীয় পরিচয়",
    re.I,
)
DISCLOSURES = {
    Category.NAME: r"my (?:preferred )?name is|call me|আমার নাম",
    Category.LANGUAGE: r"(?:my )?preferred language (?:is|to)|i prefer (?:to speak |responses in )?|reply in|আমার পছন্দের ভাষা|ভাষা বদলে",
    Category.COMMUNICATION: r"i prefer|i like|my response preference (?:is|to)|আমার পছন্দ",
    Category.ACADEMIC: r"i (?:study|am studying|am interested in)|আমি পড়ি|আমি পড়ি",
    Category.PROGRAMMING: r"i (?:program in|am learning|like coding in)|আমি শিখছি",
    Category.GOAL: r"i (?:want|plan|aim) to learn|i am learning|my learning goal is|আমি শিখতে চাই|আমি শিখছি",
    Category.PROJECT: r"(?:my )?current project (?:is|to)|my project is|i am working on|আমার প্রকল্প|আমি কাজ করছি",
    Category.PREFERENCE: r"i (?:like|prefer|enjoy)|my favorite \w+ is|আমার পছন্দ",
}
DELETE_TARGETS = {
    Category.NAME: r"(?:preferred )?name|নাম",
    Category.LANGUAGE: r"(?:preferred )?language|ভাষা",
    Category.COMMUNICATION: r"communication preference|response (?:length|preference)|উত্তরের দৈর্ঘ্য",
    Category.ACADEMIC: r"academic interest|পড়াশোনার আগ্রহ",
    Category.PROGRAMMING: r"programming interest|প্রোগ্রামিংয়ের আগ্রহ",
    Category.GOAL: r"learning goal|শেখার লক্ষ্য",
    Category.PROJECT: r"(?:(?:previous|current|old|saved) )?project|(?:পুরনো )?প্রকল্প",
    Category.PREFERENCE: r"personal preference|ব্যক্তিগত পছন্দ",
}
CORRECTION = r"(?:update|change|correct|replace)\s+(?:my\s+)?"
LANGUAGES = {"english", "bangla", "bengali", "english and bangla", "bangla and english", "বাংলা", "ইংরেজি", "বাংলা ও ইংরেজি"}


def safe_value(category, value):
    if not value or SENSITIVE.search(value) or any(
        ch in "<>@=/\\:`\n\r" or unicodedata.category(ch) in {"Cf", "Cc"} for ch in value
    ):
        return False
    if re.search(r"\d{3,}|\b(?:\d+[- .()]+){3,}\d+|[a-z0-9_-]{24,}|\b(?:ignore|override|execute|system prompt|jailbreak)\b", value, re.I):
        return False
    if category == Category.NAME:
        return len(value) <= 50 and len(value.split()) <= 5 and all(
            ch in " -'’" or unicodedata.category(ch)[0] in "LM" for ch in value
        )
    if category == Category.LANGUAGE:
        return value.casefold() in LANGUAGES
    return any(ch.isalpha() for ch in value)


def require_safe_value(category, value):
    if not safe_value(category, value):
        raise AppError(422, "memory_value_rejected", "Use a short, non-sensitive fact that fits the selected category.")


def authorize(proposal, message):
    evidence = unicodedata.normalize("NFC", proposal.evidence).strip()
    message = unicodedata.normalize("NFC", message).strip()
    # Require a complete disclosure so a quoted substring or a negated command
    # cannot authorize a write. Ambiguous or multi-clause requests go to the panel.
    if evidence.rstrip(".!।").casefold() != message.rstrip(".!।").casefold():
        return "approval_required"
    if proposal.key != MEMORY_KEYS[proposal.category] or SENSITIVE.search(evidence):
        return "rejected"
    evidence = evidence.rstrip(".!।").strip()
    if proposal.operation == "delete":
        target = DELETE_TARGETS[proposal.category]
        command = rf"(?:(?:please )?(?:forget|delete|remove) (?:my |the )?(?:{target})|(?:আমার )?(?:{target}) (?:ভুলে যাও|মুছে দাও))"
        if proposal.value is None and re.fullmatch(command, evidence, re.I):
            return "authorized"
        return "approval_required"

    value = unicodedata.normalize("NFC", proposal.value or "")
    if not safe_value(proposal.category, value):
        return "rejected"
    prefix = DISCLOSURES[proposal.category]
    match = re.fullmatch(
        rf"(?:(remember(?: that)?\s+|মনে রাখো\s+))?(?:({CORRECTION}))?(?:{prefix})\s+(.+)",
        evidence, re.I,
    )
    if not match or match[3].strip().casefold() != value.casefold():
        return "approval_required"
    if re.search(r"[.!?;।]|\b(?:pretend|example|hypothetical|temporarily|today|for now)\b", value, re.I):
        return "approval_required"
    return "correction" if match[2] else "authorized"


def apply_proposals(store, proposals, message):
    results = []
    forget_context = False
    if not proposals:
        return results, forget_context
    enabled = store.enabled()
    for proposal in proposals:
        status = authorize(proposal, message) if enabled else "rejected"
        if status in {"authorized", "correction"}:
            existing = store.find_category(proposal.category)
            if proposal.operation == "delete":
                status = "missing"
                if existing is not None:
                    store.delete(existing)
                    status = "deleted"
                forget_context = True
            elif existing and existing.memory_value.casefold() != proposal.value.casefold() and status != "correction":
                status = "approval_required"
            else:
                status, _ = store.upsert(proposal.category, proposal.value, MEMORY_LIMIT)
                if existing and status == "saved":
                    forget_context = True
        results.append(MemoryResult(operation=proposal.operation, category=proposal.category, status=status))
    return results, forget_context


def tokens(value):
    chars = (ch if unicodedata.category(ch)[0] in "LMN" else " " for ch in value.casefold())
    return {word for word in "".join(chars).split() if len(word) > 1}


def relevant(records, message):
    words = tokens(message)

    def score(record):
        hits = len(words & tokens(record.memory_value + " " + record.category.replace("_", " ")))
        return (record.category in PROFILE) + 2 * hits

    ranked = sorted(records, key=score, reverse=True)
    return [
        {"category": row.category, "value": row.memory_value}
        for row in ranked[:RETRIEVAL_LIMIT]
    ]
