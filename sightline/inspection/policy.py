"""A conservative review of one proposed shelf visit under an effective-dated plan.

The bundled examples are alternate simulated histories of one incident. A correction needs
a matching independent reading and a reviewer before and after a reported intervention.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

FIXTURE = "Cooler 04"
SITE = "Practice store"
ITEM = "Pulp Berry"
# Minutes after 09:00 in a single simulated day. All branch clocks use the same origin.
CAPTURE, REVIEW, WORK, CONFIRM = 0, 10, 15, 20
DECISIONS = {"slot-a": "A", "slot-b": "B", "unclear": "unknown"}


@dataclass(frozen=True)
class Plan:
    revision: int
    effective: int | None
    slots: tuple[str, ...]
    fixture: str = FIXTURE
    published: bool = True
    announced: int = -60


def plan_at(plans: tuple[Plan, ...], fixture: str, minute: int) -> Plan | None:
    candidates = [p for p in plans if p.fixture == fixture and p.published and p.announced <= minute]
    if any(p.effective is None for p in candidates):
        return None
    active = [p for p in candidates if p.effective <= minute]
    if not active:
        return None
    latest = max(p.effective for p in active)
    winners = [p for p in active if p.effective == latest]
    if len(winners) != 1 or not winners[0].slots or len({p.revision for p in active}) != len(active):
        return None
    return winners[0]


@dataclass(frozen=True)
class Photo:
    key: str
    fixture: str
    at: int
    digest: str
    reading: str


def locate(observed: dict | None) -> str:
    if observed == {"A": "berry", "B": "empty"}:
        return "A"
    if observed == {"A": "empty", "B": "berry"}:
        return "B"
    return "unknown"


@dataclass(frozen=True)
class Case:
    slug: str
    title: str
    plans: tuple[Plan, ...]
    views: tuple[Photo, ...]
    confirmation: Photo | None
    capture: Photo
    start_digest: str


@dataclass(frozen=True)
class State:
    status: str
    at: int
    plan: int | None
    photo: str
    opinion: str | None = None
    visited: bool = False
    reported: bool = False

    def fields(self):
        return {**asdict(self), "verified": self.status == "verified"}


def begin(case: Case) -> State:
    capture = case.capture
    original = plan_at(case.plans, capture.fixture, capture.at)
    active = plan_at(case.plans, capture.fixture, REVIEW)
    if not original or capture.reading not in ("A", "B") or capture.reading in original.slots:
        raise ValueError("Cannot start a placement check without a supported original mismatch.")
    if not active:
        status = "plan-hold"
    elif capture.reading in active.slots:
        status = "withdraw"
    else:
        status = "pending"
    return State(status, REVIEW, active.revision if active else None, capture.key)


def _display(case: Case, state: State, image: Photo, earlier: tuple[Photo, ...]) -> State:
    # Each photograph is consumed at most once in one history. Bytes alone don't prove provenance.
    prior = (case.capture, *earlier)
    where = case.capture.fixture
    active = plan_at(case.plans, where, image.at)
    status = "verify-photo" if state.reported else "review-photo"
    if image.fixture != where:
        status = "wrong-fixture"
    elif (
        image.at <= state.at
        or image.key in {p.key for p in prior}
        or image.digest in {case.start_digest, *(p.digest for p in prior)}
    ):
        status = "stale-photo"
    elif not active:
        status = "plan-hold"
    elif state.plan != active.revision:
        status = "superseded"
    return State(
        status,
        max(state.at, image.at),
        active.revision if active else None,
        image.key,
        visited=state.visited,
        reported=state.reported,
    )


def _read(case: Case, state: State, label: str) -> State:
    candidates = [p for p in (*case.views, case.confirmation) if p is not None and p.key == state.photo]
    if len(candidates) != 1:
        raise ValueError("Ambiguous observation")
    item = candidates[0]
    active = plan_at(case.plans, case.capture.fixture, state.at)
    if not active or state.plan != active.revision:
        status = "plan-hold"
    elif "unknown" in (item.reading, label):
        status = "need-view"
    elif item.reading != label:
        status = "disagree"
    elif state.reported:
        status = "verified" if label in active.slots else "not-fixed"
    else:
        status = "already-clear" if label in active.slots else "confirmed"
    return State(status, state.at, state.plan, state.photo, label, state.visited, state.reported)


def choices(case: Case, state: State) -> dict[str, State]:
    if state.status == "withdraw":
        return {"withdraw": State("withdrawn", state.at, state.plan, state.photo)}
    if state.status == "pending" and case.views:
        return {"inspect": _display(case, state, case.views[0], ())}
    if state.status in ("review-photo", "verify-photo"):
        return {action: _read(case, state, label) for action, label in DECISIONS.items()}
    if state.status in ("need-view", "disagree") and not state.reported:
        i = next(i for i, photo in enumerate(case.views) if photo.key == state.photo)
        if i + 1 < len(case.views):
            return {"retake": _display(case, state, case.views[i + 1], case.views[: i + 1])}
    if state.status == "confirmed":
        active = plan_at(case.plans, case.capture.fixture, WORK)
        if not active or active.revision != state.plan or WORK <= state.at:
            return {
                "check-plan": State("superseded", WORK, active.revision if active else None, state.photo)
            }
        return {"report": State("reported", WORK, state.plan, state.photo, visited=True, reported=True)}
    if state.status == "reported" and case.confirmation:
        return {"check": _display(case, state, case.confirmation, case.views)}
    return {}


def advance(case: Case, state: State, action: str) -> State:
    options = choices(case, state)
    if action not in options:
        raise ValueError("That action is unavailable at this point in the inspection.")
    return options[action]


def graph(case: Case) -> dict:
    """Freeze only states reachable under this policy for use without a running API."""
    states = [begin(case)]
    nodes = []
    for state in states:
        actions = {}
        for action, target in choices(case, state).items():
            if target not in states:
                states.append(target)
            actions[action] = states.index(target)
        nodes.append({**state.fields(), "actions": actions})
    return dict(
        id=case.slug,
        title=case.title,
        plans=[asdict(p) for p in case.plans],
        photos=[asdict(p) for p in (*case.views, case.confirmation) if p],
        nodes=nodes,
    )
