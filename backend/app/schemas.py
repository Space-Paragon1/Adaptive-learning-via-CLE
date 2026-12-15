from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

# --- Auth ---

class UserRegister(BaseModel):
    email: str
    password: str
    display_name: str

class UserLogin(BaseModel):
    email: str
    password: str

class UserOut(BaseModel):
    id: str
    email: str
    display_name: str
    role: str = "student"

class RoleUpdate(BaseModel):
    role: str

class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"  # noqa: S105

# --- Consent ---

class ConsentIn(BaseModel):
    consent_version: str
    age_confirmed: bool
    participate: bool
    telemetry: bool = False
    webcam: bool = False
    share_data: bool = False

class ConsentOut(ConsentIn):
    created_at: datetime

class ConsentStateOut(BaseModel):
    current_version: str
    needs_consent: bool
    consent: ConsentOut | None = None

# --- Sessions ---

class SessionCreate(BaseModel):
    session_id: str
    consent_telemetry: bool = True
    consent_webcam: bool = False
    webcam_on_device: bool = False  # app/on_device.py: the camera's features stay in the browser

class SessionOut(BaseModel):
    session_id: str
    consent_telemetry: bool = True
    consent_webcam: bool = False
    webcam_on_device: bool = False
    show_load: bool = True
    ai_tutor: bool = False

# --- Events ---

class EventIn(BaseModel):
    ts_ms: int
    name: str
    payload: dict[str, Any] = Field(default_factory=dict)

class EventsBatchIn(BaseModel):
    session_id: str
    # Event schema the client follows (app/event_schema.py). Clients from before
    # versioning sent none: they follow version 1.
    schema_version: int = 1
    events: list[EventIn] = Field(max_length=500)
    # Client clock when the batch was sent; lets the server correct clock skew.
    sent_at_ms: int | None = None

# --- Webcam ---

class WebcamFeatureIn(BaseModel):
    """One window of webcam features computed in the browser (frontend/src/lib/faceGeometry.ts)."""
    model_config = ConfigDict(extra="forbid")

    ts_ms: int
    face_present: float = Field(0.0, ge=0, le=1)
    gaze_on_screen: float = Field(0.0, ge=0, le=1)
    gaze_dispersion: float = Field(0.0, ge=0, le=100)
    blink_rate: float = Field(0.0, ge=0, le=200)   # blinks per minute
    head_motion: float = Field(0.0, ge=0, le=100)  # mean head angular speed, rad/s
    away_events: int = Field(0, ge=0, le=1000)
    frames: int | None = Field(None, ge=0, le=100_000)
    fps: float | None = Field(None, ge=0, le=240)
    calibrated: bool | None = None

class WebcamBatchIn(BaseModel):
    session_id: str
    features: list[WebcamFeatureIn] = Field(max_length=500)
    sent_at_ms: int | None = None

# --- Labels ---

class EffortLabelIn(BaseModel):
    session_id: str
    ts_ms: int
    rating_1_7: int
    sent_at_ms: int | None = None

class EffortProbeIn(BaseModel):
    """An experience-sampling response (app/models.py EffortProbe)."""
    model_config = ConfigDict(extra="forbid")
    session_id: str
    # When the prompt appeared, client clock.
    prompted_at_ms: int
    rating_1_9: Annotated[int, Field(ge=1, le=9)] | None = None
    trigger: Literal["timer", "after_problem", "manual"]
    # What the rating covers: 10 s to 10 min before the prompt.
    window_ms: Annotated[int, Field(ge=10_000, le=600_000)]
    problem_id: Annotated[str, Field(max_length=64)] | None = None
    response_ms: Annotated[int, Field(ge=0, le=3_600_000)] | None = None
    sent_at_ms: int | None = None

# --- Load ---

class LoadEstimateOut(BaseModel):
    model_config = ConfigDict(protected_namespaces=())  # model_version is ours, not pydantic's

    load_score: float
    label: str
    confidence: float
    recommended_action: str | None = None
    model_version: str | None = None  # "heuristic" when no trained model is in use
    # With ?include_features=true: the model's inputs as the server sees them (on-device mode).
    features: dict[str, float] | None = None


class CalibrationUpdateIn(BaseModel):
    model_config = ConfigDict(protected_namespaces=())

    model_version: str = Field(min_length=1, max_length=100)
    d_slope: float
    d_intercept: float

# --- Problems ---

class HintOut(BaseModel):
    id: str
    text: str
    level: int

class TestCaseOut(BaseModel):
    input: list[Any]
    expected: Any

class ProblemOut(BaseModel):
    id: str
    title: str
    description: str
    difficulty: int
    category: str
    starter_code: str
    function_name: str
    grader: str = "function"  # "function" | "class" (method calls on one instance)
    language: str = "javascript"  # "javascript" | "python"
    hints: list[HintOut] = []
    test_cases: list[TestCaseOut] = []
    concepts: list[str] = []
    # Set while the problem is an objective-anchor trial: when "Move on" becomes
    # available (server time) and the server's clock now.
    move_on_at_ms: int | None = None
    server_now_ms: int | None = None

class ItemStepOut(BaseModel):
    label: str
    start: int  # line index of the step's label in ``code``
    end: int  # one past its last line


class ParsonsLineOut(BaseModel):
    id: str
    text: str
    indent: int


class ItemViewOut(BaseModel):
    """A problem presented as one item type (app/item_types.py)."""
    problem_id: str
    item_type: str
    level: int | None = None  # faded: how many steps are blanked
    max_level: int  # steps that can be blanked
    support: float  # share of the solution handed over, 0 (full) to 1 (worked)
    starter_code: str
    code: str | None = None  # worked / subgoals: the annotated solution
    steps: list[ItemStepOut] | None = None
    lines: list[ParsonsLineOut] | None = None  # parsons: shuffled


class ProblemListItem(BaseModel):
    id: str
    title: str
    difficulty: int
    category: str
    language: str = "javascript"

class SubmissionIn(BaseModel):
    session_id: str
    problem_id: str
    code: str
    # How the item was presented (app/item_types.py); "worked"/"subgoals" are study-only.
    item_type: Literal["full", "faded", "completion", "parsons"] = "full"

class SubmissionOut(BaseModel):
    correct: bool
    tests_passed: int  # visible and hidden tests together
    tests_total: int
    hidden_passed: int = 0
    hidden_total: int = 0
    mastery: dict[str, float] = {}  # skill -> mastery after this submission (app/learner_model.py)
    errors: list[str] = []
    # "compile" | "runtime" | "timeout" | "wrong" | "infra" | None (correct)
    error_kind: str | None = None
    next_problem_id: str | None = None

# --- Experiments ---

class ExperimentCreate(BaseModel):
    name: str
    config: dict[str, Any]

class ExperimentUpdate(BaseModel):
    active: bool

class ExperimentOut(BaseModel):
    id: str
    name: str
    config: dict[str, Any]
    active: bool

class ExperimentResultsOut(BaseModel):
    experiment_id: str
    variants: dict[str, Any]
    p_value: float | None = None
    significant: bool = False
    balance: dict[str, Any] | None = None

# --- Analytics ---

class SessionSummary(BaseModel):
    session_id: str
    user_email: str | None = None
    created_at: str
    event_count: int
    mean_load: float | None = None
    problems_attempted: int
    problems_solved: int

class AggregateStats(BaseModel):
    total_sessions: int
    total_events: int
    total_users: int
    mean_load_score: float | None = None
