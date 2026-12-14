#!/usr/bin/env python3
"""forge/testgroup.py take_shard: the shards together are every file once, and the deal is a snake, so the slice that gets the heaviest
file of one round gets the lightest of the next.

Plain script: prints its FAILs and exits 1 on any.
Seen red on the round-robin deal (`order[i - 1::n]`):
  FAIL snake: shard 1/3 of A..G: got ['A', 'D', 'G'], want ['A', 'F', 'G']
  FAIL snake: shard 3/3 of A..G: got ['C', 'F'], want ['C', 'D']
  FAIL real order: test_wave_review shares its shard with no part: got ['tests/test_wave_run_steer.py'], want []
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from forge import testgroup  # noqa: E402

failures = []


def want(label, got, expected):
    if got != expected:
        failures.append("FAIL %s: got %r, want %r" % (label, got, expected))


order = list("ABCDEFG")
shards = [testgroup.take_shard(order, (i, 3)) for i in (1, 2, 3)]
want("snake: shard 1/3 of A..G", shards[0], ["A", "F", "G"])
want("snake: shard 2/3 of A..G", shards[1], ["B", "E"])
want("snake: shard 3/3 of A..G", shards[2], ["C", "D"])
want("every file once", sorted(sum(shards, [])), order)
want("no shard is the whole list", testgroup.take_shard(order, None), order)
want("one shard of one is everything", testgroup.take_shard(order, (1, 1)), order)

slow = testgroup.FWX_SLOW_FIRST
parts = [f for f in slow if "test_wave_run_" in f]
want("the slow list names the four split files", len(parts), 4)
held = [testgroup.take_shard(list(slow), (i, 3)) for i in (1, 2, 3)]
heavy = [slow[0]] + parts  # test_wave_review and the four parts: five files on three shards, so at most two on one
want("real order: the heaviest five hold at most two to a shard", max(len([f for f in h if f in heavy]) for h in held) <= 2, True)
want("real order: test_wave_review shares its shard with no part", [f for f in held[0] if f in parts], [])

for f in failures:
    print(f)
print("%d failure(s)" % len(failures))
sys.exit(1 if failures else 0)
