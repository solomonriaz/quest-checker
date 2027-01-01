# quest-checker

[![tests](https://github.com/solomonriaz/quest-checker/actions/workflows/tests.yml/badge.svg)](https://github.com/solomonriaz/quest-checker/actions/workflows/tests.yml)

Finds every way a player can get stuck in a branching quest, with the shortest
way to get there. It also finds steps and endings that can never happen.

```
$ questproof examples/drowned_bell.json
16 situations explored

STUCK after 'buy a rope'. No ending can be reached any more. Shortest way there:
  1. buy a rope
  2. give the ferryman your rope
  3. buy a rope

NEVER HAPPENS: the step 'ask the ferryman for the truth'

NEVER HAPPENS: the ending 'nobody ever finds out'
...
```

You have three coins, and the bell needs a rope and a lantern. Give your rope away,
buy another, and you can never afford the lantern. A quarter of players who click at random
end up there.

## Inspired by CD Projekt Red

[CD Projekt Red](https://www.cdprojektred.com/en) makes games where quests branch
and choices come back later. The more a quest branches, the harder it gets to
be sure that every path leads somewhere. They also released
[REDkit](https://www.thewitcher.com/us/en/redkit), so players can build quests
of their own. This is the kind of checker I would want next to a tool like that.

This is an independent project. It is not affiliated with CD Projekt Red, it
cannot read REDkit files, and the sample quest is my own.

## A quest

```json
{
  "start": { "coins": 3, "rope": false },
  "steps": {
    "buy a rope": { "needs": ["coins >= 2", "not rope"], "does": ["coins -= 2", "rope = true"] },
    "sell fish": { "once": true, "does": ["coins += 2"] }
  },
  "endings": { "ready to climb": { "needs": ["rope"] } }
}
```

Variables are numbers, text or true/false. All conditions under `needs` must hold.

## How it works

It explores every situation a player can be in, breadth first. Then it walks
backwards from the endings. Any situation that is never reached this way is a
trap, and the step that leads from a good situation into a trap is the one to
fix. Because the search is breadth first, the walkthrough it prints is a
shortest one.

The tests compare it with a second interpreter, written separately and as
simply as possible. On 150 random quests both agree on every fatal step, on the
length of the way there and on the number of situations. The second one also plays every
walkthrough and confirms that an ending was possible before the last step and
impossible after it.

## Would playtesting have found it?

From `results.json`, written by `python benchmark.py`. 400 random quests, of
which 112 had at least one fatal step, 396 in total. Players pick a random
step until they reach an ending or nothing is left to do.

| Random players per quest | Fatal steps nobody took |
|---:|---:|
| 10 | 210 of 396 |
| 100 | 102 of 396 |
| 1,000 | 57 of 396 |

Real testers are smarter than random clicks. They also tend to play the way
the quest was meant to be played.

## Run it

```bash
pip install git+https://github.com/solomonriaz/quest-checker
questproof my_quest.json   # exits with 1 if it finds a problem
```

For the tests and the benchmark, clone the repository and run
`pip install -e ".[dev]"`, `pytest -q` and `python benchmark.py`.

## Limitations

- The number of situations can double with every independent choice. A random
  quest with 40 steps and 23,906 situations took 0.9 seconds, and most others of
  that size have more than 300,000. Checking a whole game this way is not
  possible, one quest at a time is.
- It stops after a million situations (`--limit`), for example when a counter
  can grow forever.
- It knows nothing about time, places or fights. If those can block a player,
  they have to be written as variables.
- There is no "or" in conditions. Write two steps instead.

## License

MIT, for the code in this repository.
