"""Would playtesting have found it? Writes results.json."""

import json
import random
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from questproof import check, load

QUESTS, PLAYERS = 400, 1000


def random_quest(rng, steps=10):
    """Items that can be bought, traded and used up, so mistakes happen on their own."""
    items = [f"item{i}" for i in range(max(3, steps // 2))]
    start = {"coins": rng.randint(1, 4), **{item: rng.random() < 0.2 for item in items}}
    made = {}
    for i in range(steps):
        kind = rng.choice(["buy", "sell", "trade", "work"])
        a, b = rng.sample(items, 2)
        price = rng.randint(1, 3)
        made[f"step{i}"] = {
            "buy": {"needs": [f"coins >= {price}", f"not {a}"], "does": [f"coins -= {price}", f"{a} = true"]},
            "sell": {"needs": [a], "does": [f"{a} = false", f"coins += {price}"], "once": True},
            "trade": {"needs": [a, f"not {b}"], "does": [f"{a} = false", f"{b} = true"]},
            "work": {"needs": [a], "does": [f"coins += {price}"], "once": True},
        }[kind]  # fmt: skip
    goal = rng.sample(items, 2)
    return {"start": start, "steps": made, "endings": {"end": {"needs": goal}}}


def playtest(quest, rng, longest=200):
    """One player who picks at random and stops at the first ending. The steps they took."""
    state, steps = quest.start, []
    while len(steps) < longest and not quest.open_endings(state):
        options = quest.available(state)
        if not options:
            break
        name, state = rng.choice(options)
        steps.append((name, state))
    return steps


def one(seed):
    rng = random.Random(seed)
    quest = load(random_quest(rng, steps=12))
    report = check(quest)
    if not report.stuck:
        return None
    # A player has found a bug when they took a fatal step, whether or not they noticed.
    fatal, missed = set(report.stuck), {}
    unseen = set(fatal)
    good = _finishable(quest)
    for player in range(1, PLAYERS + 1):
        before = quest.start
        for name, after in playtest(quest, rng):
            if before in good and after not in good:
                unseen.discard(name)
            before = after
        if player in (10, 100, 1000):
            missed[player] = len(unseen)
    return len(fatal), missed


def _finishable(quest):
    seen, stack, into = {quest.start}, [quest.start], {}
    while stack:
        state = stack.pop()
        for _, after in quest.available(state):
            into.setdefault(after, []).append(state)
            if after not in seen:
                seen.add(after)
                stack.append(after)
    good = {s for s in seen if quest.open_endings(s)}
    stack = list(good)
    while stack:
        for before in into.get(stack.pop(), []):
            if before not in good:
                good.add(before)
                stack.append(before)
    return good


if __name__ == "__main__":
    with ProcessPoolExecutor() as pool:
        found = [r for r in pool.map(one, range(QUESTS), chunksize=8) if r]
    total = sum(count for count, _ in found)
    bell = load(json.loads(Path("examples/drowned_bell.json").read_text()))
    good, rng = _finishable(bell), random.Random(0)
    stuck = sum((p[-1][1] if p else bell.start) not in good for p in (playtest(bell, rng) for _ in range(20_000)))  # fmt: skip
    big = load(random_quest(random.Random(3), steps=40))
    begin = time.perf_counter()
    situations = check(big).situations
    seconds = time.perf_counter() - begin
    results = {
        "quests": QUESTS,
        "quests_with_a_fatal_step": len(found),
        "fatal_steps": total,
        "missed_by_random_players": {n: sum(m[n] for _, m in found) for n in (10, 100, 1000)},
        "bell_share_of_random_players_stuck": round(stuck / 20_000, 3),
        "largest_quest": {"situations": situations, "seconds": round(seconds, 2)},
    }
    print(json.dumps(results, indent=2))
    with open("results.json", "w") as file:
        json.dump(results, file, indent=2)
