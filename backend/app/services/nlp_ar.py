"""Rule-based Arabic comment analysis (sentiment + topics).

This is a transparent baseline, not a trained model: a small sentiment lexicon with negation handling,
plus keyword groups for recurring topics. It is stored as model `arabic-rule-based 1.0`, so a trained
model can replace it later without touching the database or the reports.
"""
import re
from collections import Counter

_MARKS = re.compile(r"[\u064B-\u0652\u0640]")   # tashkeel + tatweel


def normalize(text: str) -> str:
    t = _MARKS.sub("", text.lower())
    t = re.sub("[أإآ]", "ا", t)
    for a, b in (("ى", "ي"), ("ة", "ه"), ("ؤ", "و"), ("ئ", "ي"), ("ء", "")):
        t = t.replace(a, b)
    t = re.sub(r"[^\w\s]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def _n(words):
    return [normalize(w) for w in words]


POSITIVE = _n(["ممتاز", "رائع", "روعة", "جميل", "مفيد", "ممتع", "جيد", "كويس", "حلو", "مميز", "متميز", "متعاون",
               "محترم", "مشجع", "واضح", "مهتم", "شكرا", "جزاه الله", "ما شاء الله", "افضل", "احسن", "سهل", "مرن",
               "مبسط", "قيم", "استفدت", "استفاده", "تمام", "ناجح", "جيدة", "حلوة"])
NEGATIVE = _n(["سيء", "سيئ", "ضعيف", "صعب", "مشكلة", "مشاكل", "ضغط", "ممل", "معقد", "قليل", "نقص", "تاخير", "متاخر",
               "فوضى", "طويل", "كبير", "كتير", "صعوبة", "مضغوط", "غامض", "تعب", "بطيء", "زحمة", "سيئة", "ضغوط", "تعبان"])
NEGATORS = set(_n(["لا", "ليس", "مش", "ما", "غير", "بدون", "عدم", "مكانش", "ماكانش", "مفيش", "ولا", "فلا"]))
SELF_NEGATIVE = set(_n(["غير", "عدم"]))     # a complaint on their own: "عدم توفير ..."

NONE_RE = re.compile(r"^(لا|ولا|مفيش|مافيش|ما فيش|nothing|none|no)"
                     r"( (يوجد|توجد|شي|حاجه|اقتراحات|اقتراح|ملاحظات|ملاحظه|مشاكل|مشكله|عندي|لدي|يوجد لدي))*$")

TOPICS = {
    "المحاضرات المسجلة والأونلاين": ["اونلاين", "اون لاين", "online", "تسجيل", "مسجل", "فيديو", "يوتيوب", "زوم", "منصه"],
    "الجانب العملي والتطبيق": ["عملي", "تطبيق", "لاب", "معمل", "تاسك", "مشروع", "ورشه", "تدريب"],
    "البرامج والأدوات": ["برنامج", "برامج", "سوفت", "ادوات", "اداه", "ترخيص", "تراخيص"],
    "الامتحانات والتقييم": ["امتحان", "اختبار", "كويز", "درجات", "درجه", "تصحيح", "تقييم", "نماذج"],
    "الشرح وأسلوب التدريس": ["شرح", "اسلوب", "يوصل", "توصيل", "توضيح"],
    "أعضاء هيئة التدريس والمعيدون": ["دكتور", "دكتوره", "معيد", "هيئه التدريس", "استاذ", "بشمهندس", "تعامل", "=د", "=م", "=مهندس"],
    "محتوى المقرر والمنهج": ["محتوي", "منهج", "مراجع", "ملخص", "سلايد", "كتاب", "ماده"],
    "التنظيم والمواعيد": ["جدول", "ميعاد", "مواعيد", "قاعه", "حضور", "غياب", "توقيت"],
    "الضغط وحجم المنهج": ["ضغط", "كبير", "كتير", "طويل", "صعب", "مكثف", "زحمه"],
}
TOPICS = {label: [normalize(k) if not k.startswith("=") else "=" + normalize(k[1:]) for k in kws]
          for label, kws in TOPICS.items()}


def question_kind(question_text: str) -> str:
    q = normalize(question_text)
    if "اقتراح" in q:
        return "suggestion"
    if "لم يعجبك" in q or "ما يعجبك" in q:
        return "disliked"
    if "عجبك" in q or "يعجبك" in q:
        return "liked"
    return "other"


def is_none_comment(text: str) -> bool:
    return bool(NONE_RE.match(normalize(text)))


PHRASES = {  # fixed expressions that must not be read word by word
    normalize("ما شاء الله"): "ممتاز", normalize("جزاه الله"): "شكرا", normalize("جزاها الله"): "شكرا",
    normalize("الحمد لله"): "ممتاز", normalize("بشكل كبير"): " ",   # "a lot" is praise, not "big" as a complaint
}
_PREFIXES = ("وبال", "وال", "بال", "كال", "فال", "لل", "ال", "و", "ب", "ل", "ف")


def _clean(norm_text: str) -> str:
    for phrase, repl in PHRASES.items():
        norm_text = norm_text.replace(phrase, repl)
    return norm_text


def _forms(tok: str):
    yield tok
    for p in _PREFIXES:
        if tok.startswith(p) and len(tok) - len(p) >= 3:
            yield tok[len(p):]


def _hit(tok: str, lexicon) -> bool:
    """token equals a lexicon word, optionally with a clitic prefix (و/ب/ال...) or a longer ending."""
    return any(f == w or (len(w) >= 4 and f.startswith(w)) for f in _forms(tok) for w in lexicon)


def sentiment(text: str, kind: str):
    """-> (label, confidence)"""
    if is_none_comment(text):
        return "neutral", 0.9
    if kind == "suggestion":
        return "neutral", 0.7
    tokens = _clean(normalize(text)).split()
    score, since_negator = 0, None
    for tok in tokens:
        polarity = 1 if _hit(tok, POSITIVE) else -1 if _hit(tok, NEGATIVE) else 0
        if tok in NEGATORS:
            since_negator = 0
            score -= 1 if tok in SELF_NEGATIVE else 0
            continue
        if polarity:
            if since_negator is not None and since_negator <= 3:
                polarity = -polarity
            score += polarity
        if since_negator is not None:
            since_negator += 1
    if score > 0:
        return "positive", round(min(0.9, 0.6 + 0.1 * score), 2)
    if score < 0:
        return "negative", round(min(0.9, 0.6 - 0.1 * score), 2)
    prior = {"liked": "positive", "disliked": "negative"}.get(kind, "neutral")
    return prior, 0.55


def topics(text: str):
    """-> [(label, confidence)] best first"""
    if is_none_comment(text):
        return []
    norm = _clean(normalize(text))
    toks = set(norm.split())
    found = []
    for label, kws in TOPICS.items():
        hits = sum(1 for k in kws if (k[1:] in toks if k.startswith("=") else k in norm))
        if hits:
            found.append((label, round(min(0.95, 0.5 + 0.15 * hits), 2)))
    return sorted(found, key=lambda x: -x[1])


def summarize_themes(comments: list[dict]) -> list[dict]:
    """comments: [{topics:[{label}], sentiment, is_none}] -> top themes with counts"""
    counts, mix = Counter(), {}
    for c in comments:
        if c["is_none"]:
            continue
        for t in c["topics"]:
            counts[t["label"]] += 1
            mix.setdefault(t["label"], Counter())[c["sentiment"]] += 1
    return [{"label": label, "count": n, "positive": mix[label]["positive"],
             "negative": mix[label]["negative"], "neutral": mix[label]["neutral"]}
            for label, n in counts.most_common(6)]


_LEAD_NUM = re.compile(r"^\s*(?:(?:\d{1,2}|[\u0661-\u0669]{1,2})\s*[-\u2013\u2014.)\]]+|[-\u2022*\u25CF]+)\s*")
_INLINE_NUM = re.compile(r"(?:^|\s)(\d{1,2})\s*[-\u2013\u2014.)]\s*(?=\S)")


def split_items(text: str) -> list[str]:
    """One answer box often holds several comments ("1- ... 2- ... 3- ...", or one per line)."""
    text = text.strip()
    lines = [l.strip() for l in re.split(r"[\r\n]+", text) if l.strip()]
    if len(lines) > 1:
        items = [_LEAD_NUM.sub("", l).strip() for l in lines]
    else:
        marks = list(_INLINE_NUM.finditer(text))
        numbers = [int(m.group(1)) for m in marks]
        if len(marks) >= 2 and numbers == list(range(1, len(marks) + 1)):   # 1,2,3... only: "من 2 - 3" is not a list
            cuts = [m.start() for m in marks] + [len(text)]
            items = [_LEAD_NUM.sub("", text[a:b]).strip() for a, b in zip(cuts, cuts[1:])]
        else:
            items = [_LEAD_NUM.sub("", text).strip()]
    return [i for i in items if i]
