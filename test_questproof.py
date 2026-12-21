"""The checker is compared with a second, deliberately naive interpreter written for the tests."""

import json
import random
import re
from pathlib import Path

import pytest

from benchmark import random_quest
from questproof import check, load, main

BELL = Path(__file__).parent / "examples" / "drowned_bell.json"


class Naive:
    """Plays a quest from its JSON with Python's own eval, one dictionary per situation."""

    def __init__(self, source):
        self.source = source
        self.start = {**source["start"], "taken": ()}

    @staticmethod
    def holds(needs, state):
        def python(text):
            match = re.fullmatch(r"(\w+) *(==|!=|>=|<=|>|<) *(.+)", text)
            if match and not re.fullmatch(r"-?\d+", match[3]):
                right = {"true": "True", "false": "False"}.get(match[3], repr(match[3]))
                return f"{match[1]} {match[2]} {right}"
            return text

        return all(eval(python(text), {}, dict(state)) for text in needs)

    def moves(self, state):
        for name, step in self.source["steps"].items():
            if name in state["taken"] or not self.holds(step.get("needs", []), state):
                continue
            after = dict(state)
            for text in step.get("does", []):
                variable, sign, value = re.fullmatch(r"(\w+) *(=|\+=|-=) *(.+)", text).groups()
                value = {"true": True, "false": False}.get(value, value)
                if isinstance(value, str) and re.fullmatch(r"-?\d+", value):
                    value = int(value)
                after[variable] = {
                    "=": lambda old, v: v,
                    "+=": lambda old, v: old + v,
                    "-=": lambda old, v: old - v,
                }[sign](after[variable], value)
            if step.get("once"):
                after["taken"] = tuple(sorted({*after["taken"], name}))
            if after != state:
                yield name, after

    def finished(self, state):
        return any(self.holds(e.get("needs", []), state) for e in self.source["endings"].values())

    def can_finish(self, state):
        seen, stack = set(), [state]
        while stack:
            here = stack.pop()
            key = json.dumps(here, sort_keys=True)
            if key in seen:
                continue
            seen.add(key)
            if self.finished(here):
                return True
            stack += [after for _, after in self.moves(here)]
        return False

    def play(self, names):
        state = self.start
        for name in names:
            state = dict(self.moves(state))[name]  # KeyError if the step is not possible here
        return state


def compare(source):
    report, naive = check(load(source)), Naive(source)
    layers, seen, shortest = [naive.start], {json.dumps(naive.start, sort_keys=True)}, {}
    depth, used = 0, set()
    while layers:
        depth, following = depth + 1, []
        for state in layers:
            fine = naive.can_finish(state)
            for name, after in naive.moves(state):
                used.add(name)
                if fine and not naive.can_finish(after):
                    shortest.setdefault(name, depth)
                key = json.dumps(after, sort_keys=True)
                if key not in seen:
                    seen.add(key)
                    following.append(after)
        layers = following
    assert {name: len(way) for name, way in report.stuck.items()} == shortest
    assert report.situations == len(seen)
    assert set(report.dead_steps) == source["steps"].keys() - used
    assert report.hopeless == (not naive.can_finish(naive.start))
    for way in report.stuck.values():
        assert naive.can_finish(naive.play(way[:-1])) and not naive.can_finish(naive.play(way))
    for ending, way in report.endings.items():
        assert naive.holds(source["endings"][ending].get("needs", []), naive.play(way))
    return report


def test_the_example():
    report = compare(json.loads(BELL.read_text()))
    assert report.dead_steps == ["ask the ferryman for the truth"]
    assert report.dead_endings == ["nobody ever finds out"]
    assert "buy a rope" in report.stuck


@pytest.mark.parametrize("seed", range(150))
def test_random_quests_against_the_naive_player(seed):
    compare(random_quest(random.Random(seed), steps=6))


def test_a_counter_that_grows_forever():
    quest = load({"start": {"n": 0}, "steps": {"add": {"does": ["n += 1"]}}, "endings": {"no": {"needs": ["n < 0"]}}})  # fmt: skip
    with pytest.raises(ValueError, match="grow forever"):
        check(quest, limit=1000)


@pytest.mark.parametrize(
    "needs, does",
    [
        (["gold"], []),
        (["coins"], []),
        (["coins >= many"], []),
        (["done > true"], []),
        ([], ["coins = true"]),
        ([], ["done += 1"]),
        (["__import__('os')"], []),
    ],
)
def test_mistakes_in_the_file_name_the_step(needs, does):
    start = {"coins": 1, "done": False}
    with pytest.raises(ValueError, match="^wrong step: "):
        load({"start": start, "steps": {"wrong step": {"needs": needs, "does": does}}, "endings": {"e": {}}})  # fmt: skip


def test_command_line(tmp_path, capsys):
    assert main([str(BELL)]) == 1
    assert "STUCK after 'buy a rope'" in capsys.readouterr().out
    fine = tmp_path / "fine.json"
    fine.write_text('{"start": {"a": false}, "steps": {"go": {"does": ["a = true"]}}, "endings": {"end": {"needs": ["a"]}}}')  # fmt: skip
    assert main([str(fine)]) == 0
    fine.write_text("[]")
    assert main([str(fine)]) == 2
