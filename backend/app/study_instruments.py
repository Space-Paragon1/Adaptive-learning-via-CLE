"""Fixed study instruments: knowledge tests and the System Usability Scale.

Knowledge tests are code-tracing items ("what does this print?") in three
**isomorphic forms**. Item ``k`` tests the same idea in every form, with
different names and numbers, so a pre/post difference reflects learning, not
a change in item difficulty. Pre- and post-test forms are counterbalanced
across participants (A→B or B→A); form C is the delayed retention test.

The items stay fixed for the length of a study: changing them invalidates
comparisons with earlier participants. ``tests/test_study.py`` runs every
snippet with Node and checks that the keyed answer is what it prints.
"""
from __future__ import annotations

from typing import TypedDict

FORMS = ("A", "B", "C")


class Item(TypedDict):
    id: str
    prompt: str
    code: str
    choices: list[str]
    answer: int  # index into choices; never sent to the client


PROMPT = "What does this code print?"


def _item(item_id: str, code: str, choices: list[str], answer: int) -> Item:
    return {"id": item_id, "prompt": PROMPT, "code": code, "choices": choices, "answer": answer}


ASSESSMENT_FORMS: dict[str, list[Item]] = {
    "A": [
        _item("A1", "let t = 0;\nfor (let i = 1; i <= 4; i++) {\n  t += i;\n}\nconsole.log(t);",
              ["4", "10", "9", "15"], 1),
        _item("A2", "function f(n) {\n  if (n > 5) return n - 5;\n  return n * 2;\n}\nconsole.log(f(3) + f(8));",
              ["11", "3", "9", "6"], 2),
        _item("A3", "const a = [3, 7, 1, 9];\nconsole.log(a[a.length - 1] + a[1]);",
              ["12", "16", "10", "NaN"], 1),
        _item("A4", "let n = 20;\nlet steps = 0;\nwhile (n > 1) {\n  n = Math.floor(n / 2);\n  steps++;\n}\n"
                    "console.log(steps);",
              ["4", "5", "10", "3"], 0),
        _item("A5", 'const s = "planet";\nlet out = "";\nfor (let i = s.length - 1; i >= 0; i -= 2) {\n'
                    "  out += s[i];\n}\nconsole.log(out);",
              ["pae", "tenalp", "lnt", "tnl"], 3),
        _item("A6", "const xs = [1, 2, 3, 4, 5, 6];\n"
                    "console.log(xs.filter((x) => x % 2 === 1).reduce((acc, x) => acc + x, 0));",
              ["12", "9", "21", "3"], 1),
        _item("A7", "let c = 0;\nfor (let i = 0; i < 3; i++) {\n  for (let j = 0; j < 4; j++) {\n"
                    "    c++;\n  }\n}\nconsole.log(c);",
              ["7", "12", "4", "3"], 1),
        _item("A8", "const x = 14;\nif (x % 3 === 0) console.log(\"fizz\");\n"
                    "else if (x % 7 === 0) console.log(\"seven\");\n"
                    "else if (x % 2 === 0) console.log(\"even\");\nelse console.log(\"other\");",
              ["fizz", "seven", "even", "other"], 1),
        _item("A9", "let s = 0;\nfor (let i = 1; i <= 6; i++) {\n  if (i % 3 === 0) continue;\n"
                    "  s += i;\n}\nconsole.log(s);",
              ["21", "9", "12", "3"], 2),
        _item("A10", "const p = { a: 2, b: 5 };\np.a += p.b;\nconsole.log(p.a * 2);",
              ["4", "10", "NaN", "14"], 3),
        _item("A11", "function p(b, e) {\n  if (e === 0) return 1;\n  return b * p(b, e - 1);\n}\n"
                     "console.log(p(2, 3));",
              ["8", "6", "5", "16"], 0),
        _item("A12", "const w = [\"red\", \"green\", \"blue\"];\n"
                     "console.log(w.map((x) => x.length).join(\"-\"));",
              ["red-green-blue", "3-5-4", "12", "3,5,4"], 1),
    ],
    "B": [
        _item("B1", "let t = 0;\nfor (let i = 1; i <= 5; i++) {\n  t += i;\n}\nconsole.log(t);",
              ["5", "14", "15", "10"], 2),
        _item("B2", "function g(n) {\n  if (n > 4) return n - 4;\n  return n * 3;\n}\nconsole.log(g(2) + g(9));",
              ["11", "15", "5", "9"], 0),
        _item("B3", "const b = [5, 2, 8, 4];\nconsole.log(b[b.length - 1] + b[1]);",
              ["13", "7", "6", "NaN"], 2),
        _item("B4", "let n = 40;\nlet steps = 0;\nwhile (n > 1) {\n  n = Math.floor(n / 2);\n  steps++;\n}\n"
                    "console.log(steps);",
              ["6", "5", "20", "4"], 1),
        _item("B5", 'const s = "garden";\nlet out = "";\nfor (let i = s.length - 1; i >= 0; i -= 2) {\n'
                    "  out += s[i];\n}\nconsole.log(out);",
              ["nda", "grd", "nedrag", "adn"], 0),
        _item("B6", "const xs = [2, 3, 4, 5, 6, 7];\n"
                    "console.log(xs.filter((x) => x % 2 === 1).reduce((acc, x) => acc + x, 0));",
              ["12", "27", "3", "15"], 3),
        _item("B7", "let c = 0;\nfor (let i = 0; i < 2; i++) {\n  for (let j = 0; j < 5; j++) {\n"
                    "    c++;\n  }\n}\nconsole.log(c);",
              ["10", "7", "5", "2"], 0),
        _item("B8", "const x = 21;\nif (x % 3 === 0) console.log(\"fizz\");\n"
                    "else if (x % 7 === 0) console.log(\"seven\");\n"
                    "else if (x % 2 === 0) console.log(\"even\");\nelse console.log(\"other\");",
              ["seven", "other", "fizz", "even"], 2),
        _item("B9", "let s = 0;\nfor (let i = 1; i <= 7; i++) {\n  if (i % 3 === 0) continue;\n"
                    "  s += i;\n}\nconsole.log(s);",
              ["28", "19", "9", "7"], 1),
        _item("B10", "const p = { a: 3, b: 6 };\np.a += p.b;\nconsole.log(p.a * 2);",
              ["18", "6", "12", "NaN"], 0),
        _item("B11", "function p(b, e) {\n  if (e === 0) return 1;\n  return b * p(b, e - 1);\n}\n"
                     "console.log(p(3, 2));",
              ["6", "5", "27", "9"], 3),
        _item("B12", "const w = [\"cat\", \"horse\", \"owl\"];\n"
                     "console.log(w.map((x) => x.length).join(\"-\"));",
              ["11", "3,5,3", "3-5-3", "cat-horse-owl"], 2),
    ],
    "C": [
        _item("C1", "let t = 0;\nfor (let i = 1; i <= 6; i++) {\n  t += i;\n}\nconsole.log(t);",
              ["21", "6", "15", "20"], 0),
        _item("C2", "function h(n) {\n  if (n > 6) return n - 6;\n  return n * 2;\n}\nconsole.log(h(4) + h(10));",
              ["8", "16", "12", "4"], 2),
        _item("C3", "const c = [6, 1, 4, 2];\nconsole.log(c[c.length - 1] + c[1]);",
              ["10", "3", "7", "NaN"], 1),
        _item("C4", "let n = 12;\nlet steps = 0;\nwhile (n > 1) {\n  n = Math.floor(n / 2);\n  steps++;\n}\n"
                    "console.log(steps);",
              ["4", "6", "2", "3"], 3),
        _item("C5", 'const s = "silver";\nlet out = "";\nfor (let i = s.length - 1; i >= 0; i -= 2) {\n'
                    "  out += s[i];\n}\nconsole.log(out);",
              ["slv", "rvi", "revlis", "ivr"], 1),
        _item("C6", "const xs = [3, 4, 5, 8, 9, 10];\n"
                    "console.log(xs.filter((x) => x % 2 === 1).reduce((acc, x) => acc + x, 0));",
              ["17", "22", "39", "3"], 0),
        _item("C7", "let c = 0;\nfor (let i = 0; i < 3; i++) {\n  for (let j = 0; j < 5; j++) {\n"
                    "    c++;\n  }\n}\nconsole.log(c);",
              ["8", "5", "15", "3"], 2),
        _item("C8", "const x = 28;\nif (x % 3 === 0) console.log(\"fizz\");\n"
                    "else if (x % 7 === 0) console.log(\"seven\");\n"
                    "else if (x % 2 === 0) console.log(\"even\");\nelse console.log(\"other\");",
              ["even", "seven", "fizz", "other"], 1),
        _item("C9", "let s = 0;\nfor (let i = 1; i <= 8; i++) {\n  if (i % 3 === 0) continue;\n"
                    "  s += i;\n}\nconsole.log(s);",
              ["36", "9", "8", "27"], 3),
        _item("C10", "const p = { a: 1, b: 7 };\np.a += p.b;\nconsole.log(p.a * 2);",
              ["NaN", "16", "2", "14"], 1),
        _item("C11", "function p(b, e) {\n  if (e === 0) return 1;\n  return b * p(b, e - 1);\n}\n"
                     "console.log(p(2, 4));",
              ["8", "6", "32", "16"], 3),
        _item("C12", "const w = [\"sun\", \"planet\", \"moon\"];\n"
                     "console.log(w.map((x) => x.length).join(\"-\"));",
              ["3-6-4", "sun-planet-moon", "13", "3,6,4"], 0),
    ],
}

ASSESSMENT_MAX = 12


def public_items(form: str) -> list[dict]:
    """The form's items without their answers."""
    return [{k: v for k, v in item.items() if k != "answer"} for item in ASSESSMENT_FORMS[form]]


def score_assessment(form: str, answers: dict[str, int]) -> int:
    """Number correct. ``answers`` must answer every item of the form (validated by the caller)."""
    return sum(1 for item in ASSESSMENT_FORMS[form] if answers.get(item["id"]) == item["answer"])


# System Usability Scale (Brooke, 1996), standard wording, 1 = strongly
# disagree ... 5 = strongly agree. Odd items are positive, even items negative.
SUS_ITEMS = [
    "I think that I would like to use this system frequently.",
    "I found the system unnecessarily complex.",
    "I thought the system was easy to use.",
    "I think that I would need the support of a technical person to be able to use this system.",
    "I found the various functions in this system were well integrated.",
    "I thought there was too much inconsistency in this system.",
    "I would imagine that most people would learn to use this system very quickly.",
    "I found the system very cumbersome to use.",
    "I felt very confident using the system.",
    "I needed to learn a lot of things before I could get going with this system.",
]


def sus_score(answers: list[int]) -> float:
    """The 0-100 SUS score from ten 1-5 responses."""
    if len(answers) != len(SUS_ITEMS) or any(not 1 <= a <= 5 for a in answers):
        raise ValueError("SUS needs ten answers from 1 to 5")
    raw = sum((a - 1) if i % 2 == 0 else (5 - a) for i, a in enumerate(answers))
    return raw * 2.5


def normalized_change(pre: float, post: float, max_score: float) -> float | None:
    """Normalized change c (Marx & Cummings, 2007), in [-1, 1].

    Gains are scaled by the room left to improve, losses by the room left to
    fall. Undefined (None) when both scores are at the ceiling or the floor.
    """
    if post > pre:
        return (post - pre) / (max_score - pre)
    if post < pre:
        return (post - pre) / pre
    if pre in (0, max_score):
        return None
    return 0.0


# NASA Task Load Index, raw (unweighted) form (Hart & Staveland, 1988; Hart, 2006).
# Each subscale is 0-100 in steps of 5; higher is always worse (more demand,
# worse performance). The raw TLX score is the mean of the six.
TLX_ITEMS = [
    {"id": "mental", "label": "Mental demand", "question": "How mentally demanding was the task?",
     "low": "Very low", "high": "Very high"},
    {"id": "physical", "label": "Physical demand", "question": "How physically demanding was the task?",
     "low": "Very low", "high": "Very high"},
    {"id": "temporal", "label": "Temporal demand", "question": "How hurried or rushed was the pace of the task?",
     "low": "Very low", "high": "Very high"},
    {"id": "performance", "label": "Performance",
     "question": "How successful were you in accomplishing what you were asked to do?",
     "low": "Perfect", "high": "Failure"},
    {"id": "effort", "label": "Effort",
     "question": "How hard did you have to work to accomplish your level of performance?",
     "low": "Very low", "high": "Very high"},
    {"id": "frustration", "label": "Frustration",
     "question": "How insecure, discouraged, irritated, stressed, and annoyed were you?",
     "low": "Very low", "high": "Very high"},
]


def tlx_score(answers: dict[str, int]) -> float:
    """Raw TLX: the mean of the six 0-100 subscales."""
    ids = {item["id"] for item in TLX_ITEMS}
    if set(answers) != ids or any(not (0 <= v <= 100 and v % 5 == 0) for v in answers.values()):
        raise ValueError("TLX needs all six subscales, each 0-100 in steps of 5")
    return round(sum(answers.values()) / len(answers), 2)


# Paas (1992) 9-point mental-effort scale, as the tutor shows it
# (frontend/src/lib/experienceSampling.ts; tests/test_study.py keeps the two in step).
PAAS_QUESTIONS = {  # by what prompted it (frontend/src/components/EffortProbe.tsx)
    "after a solved problem": "On the problem you just solved, how much mental effort did you invest?",
    "every 3 minutes of active work": "In the last few minutes, how much mental effort did you invest?",
    "when the learner opens it": "Right now, how much mental effort are you investing?",
}
PAAS_LABELS = [
    "Very, very low mental effort",
    "Very low mental effort",
    "Low mental effort",
    "Rather low mental effort",
    "Neither low nor high mental effort",
    "Rather high mental effort",
    "High mental effort",
    "Very high mental effort",
    "Very, very high mental effort",
]


def printable(answers: bool = False) -> str:
    """Every instrument as Markdown, for the IRB application and the paper's appendix.

    With ``answers``, each knowledge-test item is followed by its key; without, the file
    is safe to show participants or reviewers.
    """
    out = ["# Study instruments", "",
           "Generated by `python -m app.cli instruments`" + (" --answers" if answers else "")
           + " from `backend/app/study_instruments.py`.", ""]
    out += ["## Knowledge tests", "",
            f"Three isomorphic forms of {ASSESSMENT_MAX} code-tracing items. Pre- and post-test use "
            "A and B (counterbalanced); C is the delayed retention test. Each item asks: "
            f"\"{PROMPT}\"", ""]
    letters = "abcd"
    for form, items in ASSESSMENT_FORMS.items():
        out += [f"### Form {form}", ""]
        for n, item in enumerate(items, 1):
            out += [f"**{n}.** ({item['id']})", "", "```javascript", item["code"], "```", ""]
            out += [f"{letters[i]}) `{c}`  " for i, c in enumerate(item["choices"])]
            if answers:
                out.append(f"*Answer: {letters[item['answer']]}) `{item['choices'][item['answer']]}`*")
            out.append("")
    out += ["## NASA-TLX (raw), after the learning phase", "",
            "Each on a 0–100 slider in steps of 5.", ""]
    out += [f"- **{t['label']}.** {t['question']} ({t['low']} – {t['high']})" for t in TLX_ITEMS]
    out += ["", "## System Usability Scale (Brooke, 1996)", "",
            "1 = Strongly disagree … 5 = Strongly agree.", ""]
    out += [f"{i}. {text}" for i, text in enumerate(SUS_ITEMS, 1)]
    out += ["", "## Mental effort (Paas, 1992), during learning", "",
            "One of nine buttons; skippable. The question depends on what prompted it:", ""]
    out += [f"- {when}: \"{q}\"" for when, q in PAAS_QUESTIONS.items()]
    out += ["", "Scale:", ""]
    out += [f"{i}. {label}" for i, label in enumerate(PAAS_LABELS, 1)]
    return "\n".join(out) + "\n"
