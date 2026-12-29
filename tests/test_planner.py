from itertools import product
from random import Random

import pytest

from borrowspace import planner
from borrowspace.planner import PlanningError, plan


def assert_safe(sizes, capacities, target, limits, allocation):
    used = [0] * len(capacities)
    for file, drive in allocation.items():
        assert 0 <= file < len(sizes)
        assert 0 <= drive < len(capacities)
        assert sizes[file] > 0
        assert not limits[drive] or sizes[file] <= limits[drive]
        used[drive] += sizes[file]
    assert sum(used) >= target
    assert all(amount <= cap for amount, cap in zip(used, capacities, strict=True))


def test_best_fit_can_leave_two_unusable_gaps():
    sizes = [7, 6, 4, 3, 2, 2]
    result = plan(sizes, [12, 12], 24)
    assert_safe(sizes, [12, 12], 24, [0, 0], result)


def test_both_greedy_passes_can_miss_a_partition():
    sizes = [5, 3, 3, 3, 2, 2]
    result = plan(sizes, [9, 9], 18)
    assert_safe(sizes, [9, 9], 18, [0, 0], result)


def test_prefers_exact_size_then_fewer_files():
    # All three choices cover the target: 11, 6+4, or 5+3+2.
    assert plan([11, 6, 5, 4, 3, 2], [16], 10) == {1: 0, 3: 0}
    assert plan([12, 7, 4], [15], 10) == {1: 0, 2: 0}
    assert plan([9, 8, 5, 5], [10], 10) == {2: 0, 3: 0}


def test_file_limit_is_per_file_not_per_drive():
    limit = 2**32 - 1
    sizes = [limit, limit + 1, limit, 0]
    capacities = [2 * limit, limit + 1]
    assert plan(sizes, capacities, sum(sizes), max_sizes=[limit, 0]) == {0: 0, 1: 1, 2: 0}


def test_integer_precision_and_unusable_files():
    huge = 2**55
    sizes = [huge + 2, 0, huge + 1, huge]
    assert plan(sizes, [0, huge + 1], huge) == {3: 1}


def test_large_repeated_group_can_replace_greedy_oversized_prefix():
    assert plan([9, 8] + [5] * 10_000, [10], 10) == {2: 0, 3: 0}


def test_larger_file_must_be_left_behind_to_fit_many_small_files():
    target = 900 * 4096
    # An unrelated one-byte file must not prevent grouping the 4 KiB files.
    sizes = [4097] + [4096] * 1_000 + [1]
    assert plan(sizes, [target], target) == dict.fromkeys(range(1, 901), 0)


def test_equal_free_space_with_distinct_limits_keeps_both_choices():
    # Taking 7 first overshoots. Only the first drive can accept a 6, so
    # the smaller exceptional file must go on the other drive.
    sizes = [7] + [6] * 1000 + [5]
    assert plan(sizes, [7, 7], 11, max_sizes=[7, 5]) == {1: 0, 1001: 1}


def test_large_group_can_complete_an_exact_non_greedy_prefix():
    target = 1_400 * 4096 + 5001
    sizes = [8088, 6012, 5001] + [4096] * 2_000
    for capacity in (target, target * 2):
        result = plan(sizes, [capacity], target)
        assert result == dict.fromkeys(range(2, 1403), 0)


def test_large_uniform_input_respects_limits_and_uses_stable_indices():
    sizes = [0, 4096, 8192, 4096] + [4096] * 49_996
    capacities = [2048 * 4096, 10**12, 2048 * 4096]
    limits = [4096, 4095, 4096]
    target = 4096 * 4096
    result = plan(sizes, capacities, target, max_sizes=limits)
    assert_safe(sizes, capacities, target, limits, result)
    assert list(result) == [1, *range(3, 4098)]
    assert result == plan(sizes, capacities, target, max_sizes=limits)


def test_uniform_capacity_fragments_prove_impossibility():
    sizes = [4096] * 50_000
    # Two half-file gaps cannot hold the last file.
    caps = [24_999 * 4096 + 2048] * 2
    with pytest.raises(PlanningError) as exc:
        plan(sizes, caps, 49_999 * 4096)
    assert exc.value.proven_impossible


def test_zero_requires_no_moves():
    assert plan([], [], 0) == {}
    assert plan([0, 1], [1], 0) == {}


@pytest.mark.parametrize(
    ("sizes", "capacities", "target", "limits"),
    [
        ([], [1], 1, None),
        ([1], [], 1, None),
        ([1, 0], [0], 1, None),
        ([10], [5, 5], 10, None),
        ([6, 6, 6], [9, 9], 18, None),
        ([5, 5, 2], [6, 6], 10, [4, 0]),
        ([10], [10], 9, [9]),
    ],
)
def test_provably_impossible(sizes, capacities, target, limits):
    with pytest.raises(PlanningError) as exc:
        plan(sizes, capacities, target, max_sizes=limits)
    assert exc.value.proven_impossible


@pytest.mark.parametrize(
    ("sizes", "capacities", "target", "limits"),
    [
        ([-1], [2], 1, None),
        ([2], [-1], 1, None),
        ([2], [2], -1, None),
        ([2], [2], 1, [-1]),
        ([2], [2], 1, []),
        ([2.5], [2], 1, None),
        ([2], [2], True, None),
        ([2], [False], 0, None),
    ],
)
def test_invalid_input(sizes, capacities, target, limits):
    with pytest.raises(PlanningError) as exc:
        plan(sizes, capacities, target, max_sizes=limits)
    assert not exc.value.proven_impossible


def test_cutoff_does_not_claim_impossibility(monkeypatch):
    monkeypatch.setattr(planner, "_STATE_BUDGET", 1)
    with pytest.raises(PlanningError, match="search limit") as exc:
        plan([5, 3, 3, 3, 2, 2], [9, 9], 18)
    assert not exc.value.proven_impossible


def brute_force_score(sizes, capacities, target, limits):
    """Independent oracle for tiny inputs. -1 leaves the file on its source."""
    best = None
    for assignment in product(range(-1, len(capacities)), repeat=len(sizes)):
        used = [0] * len(capacities)
        for size, drive in zip(sizes, assignment, strict=True):
            if drive == -1:
                continue
            used[drive] += size
            if used[drive] > capacities[drive] or (limits[drive] and size > limits[drive]):
                break
        else:
            score = sum(used), len(sizes) - assignment.count(-1)
            if score[0] >= target and (best is None or score < best):
                best = score
    return best


def test_small_allocations_match_exhaustive_search():
    rng = Random(137)
    for _ in range(180):
        sizes = [rng.randrange(10) for _ in range(rng.randrange(1, 7))]
        capacities = [rng.randrange(16) for _ in range(rng.randrange(1, 4))]
        limits = [rng.choice([0, 3, 6, 9]) for _ in capacities]
        target = rng.randrange(sum(sizes) + 2)
        expected = brute_force_score(sizes, capacities, target, limits)
        if expected is None:
            with pytest.raises(PlanningError) as exc:
                plan(sizes, capacities, target, max_sizes=limits)
            assert exc.value.proven_impossible
        else:
            result = plan(sizes, capacities, target, max_sizes=limits)
            assert_safe(sizes, capacities, target, limits, result)
            assert (sum(sizes[i] for i in result), len(result)) == expected


def test_large_input_is_repeatable_and_does_not_mutate_arguments():
    rng = Random(913)
    sizes = [rng.randrange(100_000_000) for _ in range(10_000)]
    capacities = [150_000_000_000] * 3
    limits = [50_000_000, 80_000_000, 0]
    target = 400_000_000_000
    originals = sizes.copy(), capacities.copy(), limits.copy()
    result = plan(sizes, capacities, target, max_sizes=limits)
    assert_safe(sizes, capacities, target, limits, result)
    assert result == plan(sizes, capacities, target, max_sizes=limits)
    assert (sizes, capacities, limits) == originals
