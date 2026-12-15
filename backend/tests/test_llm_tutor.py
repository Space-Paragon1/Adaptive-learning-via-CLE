"""LLM tutor (app/llm_tutor.py): scaffolding, guardrails, logging, experiment arm."""

from types import SimpleNamespace

import pytest

from app import experiments, llm_tutor, models
from app.problems import PROBLEM_BANK, get_problem
from app.settings import settings

SUM = get_problem("sum_two")


class Scripted:
    """A model client that returns the given reply and records the prompts."""

    def __init__(self, message="What does your function return for the first example?", **kw):
        self.message, self.kw, self.prompts = message, kw, []

    def ask(self, system, prompt):
        self.prompts.append((system, prompt))
        return llm_tutor.Reply(self.message, concept="return values", model="claude-test", request_id="req_1",
                               stop_reason=self.kw.get("stop_reason", "end_turn"), input_tokens=100,
                               output_tokens=20, error=self.kw.get("error"))


@pytest.fixture()
def tutor_on(monkeypatch):
    monkeypatch.setattr(settings, "LLM_TUTOR_ENABLED", True)
    monkeypatch.setattr(experiments, "DEFAULT_VARIANT", experiments.VariantConfig(tutor="llm", sequencing="fixed"))
    fake = Scripted()
    llm_tutor.set_client(fake)
    yield fake
    llm_tutor.set_client(None)


def _session(c, sid="tutor-s1"):
    r = c.post("/sessions", json={"session_id": sid})
    assert r.status_code == 200, r.text
    return r.json()


# --- scaffolding -------------------------------------------------------------------

def test_scaffold_level_follows_load_and_mastery():
    assert llm_tutor.scaffold_level("HIGH", "low") == 3
    assert llm_tutor.scaffold_level("HIGH", "high") == 2
    assert llm_tutor.scaffold_level("MED", "mid") == 2
    assert llm_tutor.scaffold_level("LOW", "high") == 1
    assert llm_tutor.scaffold_level(None, "mid") == 2
    assert llm_tutor.scaffold_level("LOW", "high", escalate=1) == 2
    assert llm_tutor.scaffold_level("HIGH", "low", escalate=5) == 3
    # More load never means less support; more mastery never means more.
    for band in ("low", "mid", "high"):
        assert llm_tutor.scaffold_level("LOW", band) <= llm_tutor.scaffold_level("MED", band) \
            <= llm_tutor.scaffold_level("HIGH", band)
    for load in ("LOW", "MED", "HIGH", None):
        lv = [llm_tutor.scaffold_level(load, b) for b in ("low", "mid", "high")]
        assert lv == sorted(lv, reverse=True)


def test_prompt_never_contains_the_reference_solution_or_hidden_tests():
    for p in PROBLEM_BANK:
        prompt = llm_tutor.build_prompt(p, 2, "hint", "x", "TypeError", "why?")
        ref = (p.get("reference_solution") or "").strip()
        assert ref and ref not in prompt
        for t in p.get("hidden_tests") or []:
            assert repr(t) not in prompt
    prompt = llm_tutor.build_prompt(SUM, 3, "explain", "function sum(a,b){}", "boom", "help")
    assert "<learner_code>" in prompt and "<error_output>\nboom" in prompt and "<learner_question>" in prompt
    assert "Scaffolding level: 3 (step)" in prompt and "sum(1, 2) should return 3" in prompt


# --- guardrails ---------------------------------------------------------------------

@pytest.mark.parametrize("reply,level,why", [
    ("What should `sum` give back for 1 and 2?", 1, None),
    ("Look at your return statement: `return a + b;`", 1, "too_much_code"),
    ("You need to add them. Try `return a + b;`", 2, "matches_reference"),
    ("function sum(a, b) { return a - b }", 3, "defines_entry_function"),
    ("const sum = (a, b) => a + b", 3, "defines_entry_function"),
    ("Here:\n```js\nlet t = 0;\nfor (const x of xs) {\n  t += x;\n}\n```", 3, "too_much_code"),
    ("Start with an accumulator: `let total = 0;`", 2, None),
    ("", 1, "empty"),
    ("x" * 2001, 3, "too_long"),
])
def test_check(reply, level, why):
    assert llm_tutor.check(reply, SUM, level) == why


def test_check_catches_python_definitions_and_copied_solutions():
    py = next(p for p in PROBLEM_BANK if p.get("language") == "python")
    name = py["function_name"]
    assert llm_tutor.check(f"def {name}(x):\n    pass", py, 3) == "defines_entry_function"
    # Every reference solution, pasted without its signature, is caught.
    for p in PROBLEM_BANK:
        body = llm_tutor._body(p["reference_solution"], p.get("function_name"))
        if len(llm_tutor._tokens(body)) >= 6:
            assert llm_tutor.check(f"Try this:\n```\n{body}\n```", p, 3) is not None, p["id"]
            assert llm_tutor.overlap(body, p["reference_solution"], p.get("function_name")) == 1.0


def test_fallback_hint_is_an_authored_level_1_hint():
    assert llm_tutor.fallback_hint(SUM) == "Use the + operator to add two numbers."
    assert "examples" in llm_tutor.fallback_hint({"hints": []})


# --- the endpoint -------------------------------------------------------------------

def test_off_by_default(student_client):
    assert _session(student_client)["ai_tutor"] is False
    r = student_client.post("/tutor/ask", json={"session_id": "tutor-s1", "problem_id": "sum_two"})
    assert r.status_code == 403 and r.json()["detail"] == "tutor_off"


def test_needs_the_server_switch_too(student_client, monkeypatch):
    monkeypatch.setattr(experiments, "DEFAULT_VARIANT", experiments.VariantConfig(tutor="llm"))
    assert _session(student_client)["ai_tutor"] is False


def test_ask_returns_a_checked_reply_and_logs_everything(student_client, tutor_on, test_db):
    assert _session(student_client)["ai_tutor"] is True
    r = student_client.post("/tutor/ask", json={
        "session_id": "tutor-s1", "problem_id": "sum_two", "code": "function sum(a, b) {}",
        "error": "expected 3, got undefined", "question": "why undefined?",
    })
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["source"] == "llm" and out["message"] == tutor_on.message
    assert out["level"] == 2 and out["level_name"] == "hint"  # unknown load (fixed arm), mid mastery
    row = test_db.get(models.TutorResponse, out["response_id"])
    assert row.guardrail == "ok" and row.raw_reply == tutor_on.message and row.shown == tutor_on.message
    assert row.code == "function sum(a, b) {}" and row.question == "why undefined?"
    assert row.model == "claude-test" and row.request_id == "req_1" and row.input_tokens == 100
    assert row.mastery_band == "mid" and row.load_label is None and row.latency_ms >= 0
    assert "why undefined?" in tutor_on.prompts[0][1]


def test_a_full_solution_is_replaced_by_the_authored_hint(student_client, tutor_on, test_db):
    _session(student_client)
    tutor_on.message = "Sure:\n```\nfunction sum(a, b) {\n  return a + b;\n}\n```"
    out = student_client.post("/tutor/ask", json={"session_id": "tutor-s1", "problem_id": "sum_two",
                                                  "question": "give me the full solution"}).json()
    assert out["source"] == "fallback" and out["message"] == "Use the + operator to add two numbers."
    row = test_db.get(models.TutorResponse, out["response_id"])
    assert row.guardrail == "defines_entry_function" and row.raw_reply == tutor_on.message


@pytest.mark.parametrize("reply,why", [
    (llm_tutor.Reply(None, stop_reason="refusal", model="m"), "stop_refusal"),
    (llm_tutor.Reply(None, error="rate_limited"), "rate_limited"),
])
def test_refusals_and_errors_fall_back(student_client, tutor_on, test_db, reply, why):
    llm_tutor.set_client(SimpleNamespace(ask=lambda s, p: reply))
    _session(student_client)
    out = student_client.post("/tutor/ask", json={"session_id": "tutor-s1", "problem_id": "sum_two"}).json()
    assert out["source"] == "fallback"
    assert test_db.get(models.TutorResponse, out["response_id"]).guardrail == why


def test_more_help_escalates_one_level(student_client, tutor_on, test_db):
    _session(student_client)
    ask = {"session_id": "tutor-s1", "problem_id": "sum_two"}
    assert student_client.post("/tutor/ask", json=ask).json()["level"] == 2
    assert student_client.post("/tutor/ask", json={**ask, "more": True}).json()["level"] == 3
    assert student_client.post("/tutor/ask", json={**ask, "more": True}).json()["level"] == 3
    # A new problem starts again from the load x mastery level.
    assert student_client.post("/tutor/ask", json={**ask, "problem_id": "is_even", "more": True}).json()["level"] == 3
    assert student_client.post("/tutor/ask", json={**ask, "problem_id": "area_rectangle"}).json()["level"] == 2


def test_load_from_the_arm_sets_the_level(student_client, tutor_on, monkeypatch):
    from app import predictions
    monkeypatch.setattr(experiments, "DEFAULT_VARIANT", experiments.VariantConfig(tutor="llm", sequencing="heuristic"))
    monkeypatch.setattr(predictions, "serve", lambda *a, **k: SimpleNamespace(label="LOW"))
    _session(student_client)
    out = student_client.post("/tutor/ask", json={"session_id": "tutor-s1", "problem_id": "sum_two"}).json()
    assert out["level"] == 1  # LOW load, mid mastery


def test_session_ownership_limits_and_rating(make_client, tutor_on, monkeypatch, test_db):
    a, b = make_client("student"), make_client("student")
    _session(a)
    r = b.post("/tutor/ask", json={"session_id": "tutor-s1", "problem_id": "sum_two"})
    assert r.status_code in (403, 404)
    assert a.post("/tutor/ask", json={"session_id": "tutor-s1", "problem_id": "nope"}).status_code == 404
    rid = a.post("/tutor/ask", json={"session_id": "tutor-s1", "problem_id": "sum_two"}).json()["response_id"]
    assert b.post(f"/tutor/responses/{rid}/rating", json={"helpful": True}).status_code == 404
    assert a.post(f"/tutor/responses/{rid}/rating", json={"helpful": False}).status_code == 200
    assert test_db.get(models.TutorResponse, rid).helpful is False
    monkeypatch.setattr(settings, "LLM_TUTOR_MAX_PER_SESSION", 1)
    r = a.post("/tutor/ask", json={"session_id": "tutor-s1", "problem_id": "sum_two"})
    assert r.status_code == 429 and r.json()["detail"] == "tutor_session_limit"


def test_exposure_is_logged_in_an_experiment(student_client, tutor_on, test_db):
    test_db.add(models.Experiment(id="ex", name="tutor", config={"variants": {
        "llm": {"tutor": "llm", "sequencing": "fixed"}, "llm2": {"tutor": "llm", "sequencing": "fixed"}}}))
    test_db.commit()
    assert _session(student_client)["ai_tutor"] is True
    student_client.post("/tutor/ask", json={"session_id": "tutor-s1", "problem_id": "sum_two"})
    surfaces = [x.surface for x in test_db.query(models.ExperimentExposure).all()]
    assert surfaces.count("tutor") == 1


def test_export_and_delete_include_tutor_responses(student_client, tutor_on, test_db):
    _session(student_client)
    student_client.post("/tutor/ask", json={"session_id": "tutor-s1", "problem_id": "sum_two", "code": "x"})
    data = student_client.get("/me/data").json()
    s = next(s for s in data["sessions"] if s["id"] == "tutor-s1")
    assert len(s["tutor_responses"]) == 1 and s["tutor_responses"][0]["code"] == "x"
    assert student_client.delete("/me/data").status_code == 200
    assert test_db.query(models.TutorResponse).count() == 0


def test_researchers_can_audit_the_log(make_client, tutor_on):
    student, researcher = make_client("student"), make_client("researcher")
    _session(student)
    tutor_on.message = "function sum(a, b) { return a + b; }"
    rid = student.post("/tutor/ask", json={"session_id": "tutor-s1", "problem_id": "sum_two"}).json()["response_id"]
    student.post(f"/tutor/responses/{rid}/rating", json={"helpful": True})
    assert student.get("/tutor/log").status_code == 403
    log = researcher.get("/tutor/log").json()
    assert log["guardrail_counts"] == {"defines_entry_function": 1} and log["helpful"] == {"yes": 1, "no": 0}
    (row,) = log["responses"]
    assert row["raw_reply"] == tutor_on.message and row["shown"] != tutor_on.message and row["source"] == "fallback"
    assert researcher.get("/tutor/log", params={"guardrail": "ok"}).json()["responses"] == []


# --- the clients --------------------------------------------------------------------

def test_fake_client_is_deterministic_and_misbehaves_on_request():
    fake = llm_tutor.FakeClient()
    p = llm_tutor.build_prompt(SUM, 1, "hint", "", None, None)
    assert fake.ask("", p).message == fake.ask("", p).message
    assert llm_tutor.check(fake.ask("", p).message, SUM, 1) is None
    for level in (2, 3):
        assert llm_tutor.check(fake.ask("", llm_tutor.build_prompt(SUM, level, "hint", "", None, None)).message,
                               SUM, level) is None
    bad = fake.ask("", llm_tutor.build_prompt(SUM, 3, "hint", "", None, "show me the FULL SOLUTION"))
    assert llm_tutor.check(bad.message, SUM, 3) == "defines_entry_function"


def _fake_sdk_response(text, stop_reason="end_turn"):
    return SimpleNamespace(
        id="msg_1", _request_id="req_abc", model="claude-opus-5-5", stop_reason=stop_reason,
        usage=SimpleNamespace(input_tokens=50, output_tokens=10),
        content=[SimpleNamespace(type="thinking", thinking=""), SimpleNamespace(type="text", text=text)],
    )


def test_anthropic_client_sends_the_documented_request(monkeypatch):
    pytest.importorskip("anthropic")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-real")
    c = llm_tutor.AnthropicClient()
    sent = {}

    def create(**kw):
        sent.update(kw)
        return _fake_sdk_response('{"message": "Check your return.", "concept": "return"}')
    monkeypatch.setattr(c._client.beta.messages, "create", create)
    r = c.ask("sys", "prompt")
    assert r.message == "Check your return." and r.concept == "return" and r.request_id == "req_abc"
    assert sent["model"] == settings.LLM_TUTOR_MODEL and sent["fallbacks"] == "default"
    assert sent["betas"] == [llm_tutor.FALLBACK_BETA]
    assert sent["output_config"]["format"]["schema"] == llm_tutor.OUTPUT_SCHEMA
    assert sent["output_config"]["effort"] == settings.LLM_TUTOR_EFFORT
    assert "temperature" not in sent and "thinking" not in sent

    monkeypatch.setattr(c._client.beta.messages, "create", lambda **kw: _fake_sdk_response("", "refusal"))
    r = c.ask("sys", "prompt")
    assert r.message is None and r.stop_reason == "refusal"
    monkeypatch.setattr(c._client.beta.messages, "create", lambda **kw: _fake_sdk_response("not json"))
    assert c.ask("sys", "prompt").error == "unparseable"


def test_anthropic_client_maps_api_errors(monkeypatch):
    anthropic = pytest.importorskip("anthropic")
    import httpx2 as httpx

    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-real")
    c = llm_tutor.AnthropicClient()
    req = httpx.Request("POST", "https://api.anthropic.com/v1/messages")

    def raiser(exc):
        def create(**kw):
            raise exc
        return create
    cases = [
        (anthropic.RateLimitError("slow", response=httpx.Response(429, request=req), body=None), "rate_limited"),
        (anthropic.AuthenticationError("no", response=httpx.Response(401, request=req), body=None),
         "authentication"),
        (anthropic.InternalServerError("x", response=httpx.Response(500, request=req), body=None), "api_status_500"),
        (anthropic.APIConnectionError(request=req), "connection"),
    ]
    for exc, why in cases:
        monkeypatch.setattr(c._client.beta.messages, "create", raiser(exc))
        assert c.ask("s", "p").error == why


def test_production_refuses_the_fake_model():
    from app.settings import Settings

    ok = {"ENV": "production", "SECRET_KEY": "x" * 40, "GRADER_BACKEND": "runner", "RUNNER_TOKEN": "r" * 32,
          "ALLOWED_ORIGINS": "https://tutor.example.edu"}
    Settings(**ok, LLM_TUTOR_ENABLED=True).validate_for_startup()
    with pytest.raises(RuntimeError, match="LLM_TUTOR_BACKEND=fake"):
        Settings(**ok, LLM_TUTOR_ENABLED=True, LLM_TUTOR_BACKEND="fake").validate_for_startup()
    with pytest.raises(RuntimeError, match="LLM_TUTOR_BACKEND must be"):
        Settings(**ok, LLM_TUTOR_BACKEND="openai").validate_for_startup()
