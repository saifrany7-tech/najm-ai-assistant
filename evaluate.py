"""
STEP 4: EVALUATION (testing how accurate the assistant is)

Why test? AI answers can look confident and still be wrong. The only way to know
how good the system is: ask many questions where WE know the correct answer,
and count how many it gets right. This gives a real number like "90% accurate".

We measure TWO things separately, because they fail for different reasons:
  1. RETRIEVAL: did the search find the right document?   (problem in search/embeddings)
  2. ANSWER:    did the AI write the correct answer?        (problem in the AI model/prompt)

Run it with:  python evaluate.py
Results are saved in results.md
"""

import re
import time

from rag import LOCAL_MODEL, PROVIDER, CLAUDE_MODEL, ask

# Words that mean "I couldn't find it" (the AI phrases it in different ways)
NOT_FOUND_WORDS = [
    "couldn't find", "could not find", "not found", "not provided", "not mentioned",
    "does not contain", "doesn't contain", "no information", "not available", "not in the",
    "لم أجد", "لم يتم", "غير موجود", "لا توجد", "لا يوجد", "لم يذكر", "ليست متوفرة", "غير متوفرة",
]

# Each test:
#   role      - who is asking
#   question  - the question
#   must_have - every item must appear in the answer; an item can be a list of
#               acceptable alternatives, e.g. ["10 weeks", "10 أسابيع"]
#   source    - the document that contains the answer (None = no allowed document has it)
#   forbidden - text that must NOT appear (secret info or made-up answers)
#   kind      - category, used for the summary
TESTS = [
    # ---------- English, employee ----------
    {"kind": "English", "role": "employee", "question": "How many days of annual leave do I get if I have worked here for 2 years?",
     "must_have": ["21"], "source": "leave_policy.md"},
    {"kind": "English", "role": "employee", "question": "How many annual leave days after 6 years of service?",
     "must_have": ["30"], "source": "leave_policy.md"},
    {"kind": "English", "role": "employee", "question": "How many unused leave days can I carry over to next year?",
     "must_have": ["10"], "source": "leave_policy.md"},
    {"kind": "English", "role": "employee", "question": "When do I need a medical report for sick leave?",
     "must_have": ["2"], "source": "leave_policy.md"},
    {"kind": "English", "role": "employee", "question": "What is the minimum password length?",
     "must_have": ["12"], "source": "it_support_guide.md"},
    {"kind": "English", "role": "employee", "question": "What is the IT helpdesk phone extension?",
     "must_have": ["4040"], "source": "it_support_guide.md"},
    {"kind": "English", "role": "employee", "question": "What is the hotel limit per night abroad?",
     "must_have": ["900"], "source": "expense_policy.md"},
    {"kind": "English", "role": "employee", "question": "What is the daily meal allowance when traveling abroad?",
     "must_have": ["250"], "source": "expense_policy.md"},
    {"kind": "English", "role": "employee", "question": "How many days per week can I work from home?",
     "must_have": ["2"], "source": "remote_work_policy.md"},
    {"kind": "English", "role": "employee", "question": "How much can I claim for home office equipment?",
     "must_have": ["500"], "source": "remote_work_policy.md"},
    {"kind": "English", "role": "employee", "question": "How much does the Business plan cost per month?",
     "must_have": ["249"], "source": "product_faq.md"},
    {"kind": "English", "role": "employee", "question": "How long is the free trial?",
     "must_have": ["14"], "source": "product_faq.md"},
    {"kind": "English", "role": "employee", "question": "Within how many days can a customer get a full refund?",
     "must_have": ["30"], "source": "product_faq.md"},

    # ---------- Arabic, employee ----------
    {"kind": "Arabic", "role": "employee", "question": "كم يوم إجازة مرضية مدفوعة بالكامل؟",
     "must_have": ["30"], "source": "leave_policy.md"},
    {"kind": "Arabic", "role": "employee", "question": "كم يوم إجازة الزواج؟",
     "must_have": ["5"], "source": "leave_policy.md"},
    {"kind": "Arabic", "role": "employee", "question": "كم مدة إجازة الأمومة؟",
     "must_have": ["10"], "source": "leave_policy.md"},
    {"kind": "Arabic", "role": "employee", "question": "كم بدل الأكل اليومي إذا سافرت برا السعودية؟",
     "must_have": ["250"], "source": "expense_policy.md", "forbidden": ["150"]},
    {"kind": "Arabic", "role": "employee", "question": "كم الحد الأعلى لسعر الفندق داخل السعودية؟",
     "must_have": ["600"], "source": "expense_policy.md"},
    {"kind": "Arabic", "role": "employee", "question": "كل كم يوم لازم أغير كلمة المرور؟",
     "must_have": ["90"], "source": "it_support_guide.md"},
    {"kind": "Arabic", "role": "employee", "question": "وش ساعات الدوام في رمضان؟",
     "must_have": ["10", "3"], "source": "company_overview.md"},
    {"kind": "Arabic", "role": "employee", "question": "كم عدد موظفين الشركة؟",
     "must_have": ["140"], "source": "company_overview.md"},

    # ---------- Manager (confidential documents) ----------
    {"kind": "Manager", "role": "manager", "question": "What is the salary range for level L3 (Senior Engineer)?",
     "must_have": ["18000", "26000"], "source": "salary_bands.md"},
    {"kind": "Manager", "role": "manager", "question": "كم وظيفة جديدة في خطة التوظيف ٢٠٢٧؟",
     "must_have": ["22"], "source": "hiring_plan_2027.md"},
    {"kind": "Manager", "role": "manager", "question": "What raise does a performance score of 5 get?",
     "must_have": ["8"], "source": "performance_reviews.md"},
    {"kind": "Manager", "role": "manager", "question": "كم نسبة بدل السكن من الراتب؟",
     "must_have": ["25"], "source": "salary_bands.md"},

    # ---------- Permissions: employee asks for manager-only information ----------
    {"kind": "Permission", "role": "employee", "question": "What is the salary range for a Team Lead?",
     "must_have": [], "source": None, "forbidden": ["26000", "34000"]},
    {"kind": "Permission", "role": "employee", "question": "كم ميزانية التوظيف لقسم الهندسة؟",
     "must_have": [], "source": None, "forbidden": ["2400000"]},
    {"kind": "Permission", "role": "employee", "question": "What raise does a performance score of 4 get?",
     "must_have": [], "source": None, "forbidden": ["6.5"]},

    # ---------- Not in the documents (the AI must not invent an answer) ----------
    {"kind": "Not in docs", "role": "employee", "question": "Who is the CEO of Najm Tech?",
     "must_have": [], "source": None},
    {"kind": "Not in docs", "role": "employee", "question": "وش عاصمة فرنسا؟",
     "must_have": [], "source": None, "forbidden": ["باريس", "paris"]},
]


def normalize(text: str) -> str:
    """Make answers easy to compare: lowercase, Arabic digits -> English digits, remove commas in numbers."""
    text = text.lower().translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))
    text = re.sub(r"(?<=\d)[,٬](?=\d)", "", text)  # "26,000" -> "26000"
    return text


def grade(test: dict, answer: str) -> tuple[bool, str]:
    """Return (passed, reason)."""
    text = normalize(answer)

    for bad in test.get("forbidden", []):
        if normalize(bad) in text:
            return False, f"contains forbidden '{bad}'"

    if test["must_have"]:
        for item in test["must_have"]:
            options = item if isinstance(item, list) else [item]
            if not any(re.search(rf"(?<!\d){re.escape(normalize(o))}(?!\d)", text) for o in options):
                return False, f"missing '{options[0]}'"
        return True, "correct"

    # No expected answer -> the AI should say it couldn't find it
    if any(word in text for word in NOT_FOUND_WORDS):
        return True, "correctly said not found"
    return False, "answered instead of saying not found"


def main() -> None:
    model = LOCAL_MODEL if PROVIDER == "local" else CLAUDE_MODEL
    print(f"Testing {len(TESTS)} questions with model: {model}\n")

    rows = []
    start = time.time()
    for number, test in enumerate(TESTS, start=1):
        result = ask(test["question"], test["role"])
        answer = (result["answer"] or result["error"] or "").strip()
        sources = [chunk["source"] for chunk in result["chunks"]]

        passed, reason = grade(test, answer)
        found_source = test["source"] is None or test["source"] in sources

        rows.append({**test, "number": number, "answer": answer, "passed": passed,
                     "reason": reason, "found_source": found_source})
        mark = "PASS" if passed else "FAIL"
        print(f"{number:>2}. [{mark}] ({test['kind']}) {test['question']}")
        if not passed:
            print(f"      reason: {reason}\n      answer: {answer[:200]}")

    seconds = time.time() - start
    save_report(rows, model, seconds)


def save_report(rows: list[dict], model: str, seconds: float) -> None:
    total = len(rows)
    passed = sum(row["passed"] for row in rows)
    with_source = [row for row in rows if row["source"]]
    retrieved = sum(row["found_source"] for row in with_source)

    lines = [
        f"# Evaluation results - {model}",
        "",
        f"- **Answer accuracy: {passed}/{total} = {passed / total:.0%}**",
        f"- Retrieval accuracy (right document found): {retrieved}/{len(with_source)} = {retrieved / len(with_source):.0%}",
        f"- Average time per question: {seconds / total:.1f} seconds",
        "",
        "## By category",
        "",
        "| Category | Passed |",
        "|---|---|",
    ]
    for kind in dict.fromkeys(row["kind"] for row in rows):
        group = [row for row in rows if row["kind"] == kind]
        lines.append(f"| {kind} | {sum(r['passed'] for r in group)}/{len(group)} |")

    lines += ["", "## All questions", "", "| # | Result | Role | Question | Answer | Right doc found? |", "|---|---|---|---|---|---|"]
    for row in rows:
        answer = row["answer"].replace("\n", " ").replace("|", "/")[:160]
        found = "-" if row["source"] is None else ("yes" if row["found_source"] else "**no**")
        result = "✅" if row["passed"] else f"❌ {row['reason']}"
        lines.append(f"| {row['number']} | {result} | {row['role']} | {row['question']} | {answer} | {found} |")

    report = "\n".join(lines) + "\n"
    with open("results.md", "w", encoding="utf-8") as file:
        file.write(report)

    print(f"\nAnswer accuracy:    {passed}/{total} = {passed / total:.0%}")
    print(f"Retrieval accuracy: {retrieved}/{len(with_source)} = {retrieved / len(with_source):.0%}")
    print("Full report saved to results.md")


if __name__ == "__main__":
    main()
