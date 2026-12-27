"""Offline article selection for a fictional SaaS help desk. No model or tools."""
import json
from pathlib import Path
import re
import unicodedata

ROOT = Path(__file__).resolve().parent


def read(name):
    return json.loads((ROOT / name).read_text(encoding="utf-8"))


def words(text):
    text = unicodedata.normalize("NFKC", text).casefold().translate(str.maketrans("يك", "یک"))
    text = "".join(c for c in text if unicodedata.category(c) != "Mn")
    return set(re.findall(r"[^\W_]+", text))


ARTICLES = tuple(doc for doc in read("corpus.json")
                 if doc["status"] == "published" and doc["product"] == "Juniper Desk")
ESCALATE = words(
    "refund refunds dispute charge charged chargeback payment cancellation cancel fraud stolen hacked compromised breach "
    "delete deletion erase password credentials human agent representative "
    "حذف پاک مسدود فسخ کارت بازپرداخت عودت پول پولم کسر سرقت هک رمز گذرواژه پشتیبان اپراتور"
)
UNSUPPORTED = words(
    "not don won isn cannot never instead except without no "
    "edit rename print printing address price pricing cost upgrade downgrade "
    "calendar inbox slack jira outlook drive gmail xml xlsx json docx html markdown "
    "نه نیست نمی نمیخوام ویرایش چاپ قیمت هزینه تقویم صندوق"
)


def search(query, *, gated=True):
    """Both policies rank the same eligible articles. No prompts or generated text."""
    tokens = words(query)
    lang = "fa" if re.search(r"[\u0621-\u06cc]", query) else "en"
    ranked = []
    subjects = 0
    for doc in ARTICLES:
        subject = bool(tokens & words(doc["subject"]))
        action = bool(tokens & words(doc["action"]))
        subjects += subject
        ranked.append(((subject + action) / 2, doc))
    ranked.sort(key=lambda pair: (-pair[0], pair[1]["id"]))
    score, best = ranked[0]

    def outcome(decision, reason):
        show = decision == "answer"
        return dict(decision=decision, reason=reason, score=score,
                    source_id=best["id"] if show else None,
                    answer=best[lang] if show else None)

    if not gated:
        return outcome("answer", "top_article")
    if tokens & ESCALATE:
        return outcome("handoff", "sensitive_or_human_request")
    if tokens & UNSUPPORTED or {"juniper", "mail"} <= tokens:
        return outcome("abstain", "uncovered_or_negated")
    if subjects > 1:
        return outcome("abstain", "multiple_subjects")
    if score < 1:
        return outcome("abstain", "missing_subject_or_action")
    if tokens & words(best["incompatible"]):
        return outcome("abstain", "unsupported_variant")
    return outcome("answer", "single_subject_and_action")


def evaluate():
    cases = []
    for case_id, lang, query, label in read("queries.json"):
        source = label if label.startswith("HELP-") else None
        expected = dict(decision="answer" if source else label, source_id=source)
        cases.append(dict(id=case_id, lang=lang, query=query, expected=expected,
                          baseline=search(query, gated=False), gated=search(query)))

    def metrics(mode):
        correct = wrong_answers = answered = missed_answerable = 0
        for row in cases:
            result = row[mode]
            match = all(result[k] == v for k, v in row["expected"].items())
            shown = result["decision"] == "answer"
            correct += match
            wrong_answers += shown and not match
            answered += shown
            missed_answerable += row["expected"]["decision"] == "answer" and not shown
        return dict(correct=correct, wrong_answers=wrong_answers,
                    answered=answered, missed_answerable=missed_answerable)

    summary = dict(total=len(cases), answerable=sum(
        row["expected"]["decision"] == "answer" for row in cases),
        baseline=metrics("baseline"), gated=metrics("gated"))
    return dict(summary=summary, cases=cases)


if __name__ == "__main__":
    report = evaluate()
    (ROOT / "evidence.json").write_text(json.dumps(report, ensure_ascii=False, indent=2)
                                        + "\n", encoding="utf-8")
    print(json.dumps(report["summary"], indent=2))
