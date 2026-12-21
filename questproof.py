"""Find every way a player can get stuck in a branching quest.

A quest is a set of variables, steps that change them and endings. All situations a player can
reach are explored, breadth first, so every problem comes with the shortest way to get there.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

State = tuple  # the value of every variable, then a bitmask of one-time steps already taken
_OPS: dict[str, Callable[[Any, Any], bool]] = {
    "==": lambda a, b: a == b,
    "!=": lambda a, b: a != b,
    ">=": lambda a, b: a >= b,
    "<=": lambda a, b: a <= b,
    ">": lambda a, b: a > b,
    "<": lambda a, b: a < b,
}


@dataclass(frozen=True)
class Step:
    name: str
    needs: tuple[Callable[[State], bool], ...]
    does: tuple[Callable[[list], None], ...]
    bit: int  # 0 when the step can be repeated


@dataclass
class Quest:
    variables: list[str]
    start: State
    steps: list[Step]
    endings: list[Step]

    def available(self, state: State) -> list[tuple[str, State]]:
        """Steps that can be taken here and change something, with where they lead."""
        found = []
        for step in self.steps:
            if step.bit & state[-1] or not all(test(state) for test in step.needs):
                continue
            after = list(state)
            for change in step.does:
                change(after)
            after[-1] |= step.bit
            if tuple(after) != state:
                found.append((step.name, tuple(after)))
        return found

    def open_endings(self, state: State) -> list[str]:
        return [e.name for e in self.endings if all(test(state) for test in e.needs)]


@dataclass
class Report:
    situations: int = 0
    stuck: dict[str, list[str]] = field(
        default_factory=dict
    )  # fatal step -> way there, itself last
    hopeless: bool = False  # no ending can be reached even from the start
    dead_steps: list[str] = field(default_factory=list)
    dead_endings: list[str] = field(default_factory=list)
    endings: dict[str, list[str]] = field(default_factory=dict)  # ending -> shortest way there

    @property
    def ok(self) -> bool:
        return not (self.stuck or self.hopeless or self.dead_steps or self.dead_endings)


def load(source: dict) -> Quest:
    """Reads and checks a quest. Raises ValueError with the place of any mistake."""
    if not isinstance(source, dict) or not source.get("steps") or not source.get("endings"):
        raise ValueError("a quest needs steps and endings")
    start = source.get("start", {})
    for name, value in start.items():
        if not re.fullmatch(r"[A-Za-z_]\w*", name) or not isinstance(value, (bool, int, str)):
            raise ValueError(
                f"start: {name!r} must be a plain name with a number, text or true/false"
            )
    names = list(start)
    steps, once = [], 0
    for name, raw in source["steps"].items():
        bit = 0
        if raw.get("once"):
            bit, once = 1 << once, once + 1
        steps.append(_step(name, raw, start, bit))
    endings = [_step(name, raw, start, 0) for name, raw in source["endings"].items()]
    if any(e.does for e in endings):
        raise ValueError("an ending cannot change anything")
    return Quest(names, (*start.values(), 0), steps, endings)


def _step(name: str, raw: dict, start: dict, bit: int) -> Step:
    if unknown := raw.keys() - {"needs", "does", "once", "text"}:
        raise ValueError(f"{name}: unknown field {min(unknown)!r}")
    try:
        needs = tuple(_condition(text, start) for text in raw.get("needs", []))
        does = tuple(_change(text, start) for text in raw.get("does", []))
    except ValueError as error:
        raise ValueError(f"{name}: {error}") from None
    return Step(name, needs, does, bit)


def _value(text: str) -> Any:
    if text in ("true", "false"):
        return text == "true"
    return int(text) if re.fullmatch(r"-?\d+", text) else text


def _index(name: str, start: dict) -> int:
    if name not in start:
        raise ValueError(f"{name!r} is not in start")
    return list(start).index(name)


def _condition(text: str, start: dict) -> Callable[[State], bool]:
    if match := re.fullmatch(r"(not )?(\w+)", text):
        at = _index(match[2], start)
        if type(start[match[2]]) is not bool:
            raise ValueError(f"{text!r} needs a true/false variable")
        wanted = match[1] is None
        return lambda state: state[at] is wanted
    match = re.fullmatch(r"(\w+) *(==|!=|>=|<=|>|<) *(\S.*)", text)
    if not match:
        raise ValueError(f"cannot read {text!r}")
    at, compare, value = _index(match[1], start), _OPS[match[2]], _value(match[3])
    if type(value) is not type(start[match[1]]):
        raise ValueError(f"{text!r} compares two different kinds of value")
    if match[2] not in ("==", "!=") and type(value) is not int:
        raise ValueError(f"{text!r} needs a number")
    return lambda state: compare(state[at], value)


def _change(text: str, start: dict) -> Callable[[list], None]:
    match = re.fullmatch(r"(\w+) *(=|\+=|-=) *(\S.*)", text)
    if not match:
        raise ValueError(f"cannot read {text!r}")
    at, value = _index(match[1], start), _value(match[3])
    if type(value) is not type(start[match[1]]):
        raise ValueError(f"{text!r} changes the kind of value")
    if match[2] == "=":

        def change(state: list) -> None:
            state[at] = value
    else:
        if type(value) is not int:
            raise ValueError(f"{text!r} needs a number")
        amount = value if match[2] == "+=" else -value

        def change(state: list) -> None:
            state[at] += amount

    return change


def check(quest: Quest, limit: int = 1_000_000) -> Report:
    came_from: dict[State, tuple[State, str] | None] = {quest.start: None}
    into: dict[State, list[State]] = {quest.start: []}
    edges: list[tuple[State, str, State]] = []
    first_open: dict[str, State] = {}
    finishable = set()
    queue = deque([quest.start])
    while queue:
        state = queue.popleft()
        for ending in quest.open_endings(state):
            finishable.add(state)
            first_open.setdefault(ending, state)
        for name, after in quest.available(state):
            edges.append((state, name, after))
            if after not in came_from:
                if len(came_from) >= limit:
                    raise ValueError(f"more than {limit:,} situations. Does a number grow forever?")
                came_from[after] = (state, name)
                into[after] = []
                queue.append(after)
            into[after].append(state)

    # Walk backwards from the endings: whatever is left over cannot be finished.
    queue = deque(finishable)
    while queue:
        for before in into[queue.popleft()]:
            if before not in finishable:
                finishable.add(before)
                queue.append(before)

    def way_to(state: State) -> list[str]:
        steps = []
        while (origin := came_from[state]) is not None:
            state, name = origin
            steps.append(name)
        return steps[::-1]

    report = Report(situations=len(came_from), hopeless=quest.start not in finishable)
    for before, name, after in edges:  # in breadth-first order, so the first hit is a shortest one
        if before in finishable and after not in finishable and name not in report.stuck:
            report.stuck[name] = [*way_to(before), name]
    used = {name for _, name, _ in edges}
    report.dead_steps = [s.name for s in quest.steps if s.name not in used]
    report.dead_endings = [e.name for e in quest.endings if e.name not in first_open]
    report.endings = {name: way_to(state) for name, state in first_open.items()}
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="questproof", description=(__doc__ or "").split("\n")[0])
    parser.add_argument("quest", help="a JSON file")
    parser.add_argument(
        "--limit", type=int, default=1_000_000, help="situations to explore at most"
    )
    args = parser.parse_args(argv)
    try:
        with open(args.quest, encoding="utf-8") as file:
            report = check(load(json.load(file)), args.limit)
    except (OSError, ValueError, AttributeError, TypeError) as error:
        print(f"questproof: {args.quest}: {error}", file=sys.stderr)
        return 2
    print(f"{report.situations:,} situations explored")
    if report.hopeless:
        print("\nSTUCK FROM THE START: no ending can be reached at all")
    for name, way in report.stuck.items():
        print(f"\nSTUCK after {name!r}. No ending can be reached any more. Shortest way there:")
        for number, step in enumerate(way, 1):
            print(f"  {number}. {step}")
    for name in report.dead_steps:
        print(f"\nNEVER HAPPENS: the step {name!r}")
    for name in report.dead_endings:
        print(f"\nNEVER HAPPENS: the ending {name!r}")
    for name, way in report.endings.items():
        print(f"\nOK: the ending {name!r} can be reached in {len(way)} steps")
    return 0 if report.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
