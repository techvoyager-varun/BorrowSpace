"""Plan whole-file moves using byte counts only. No filesystem access."""

from bisect import bisect_left, insort
from itertools import groupby, islice

# A fixed work budget keeps results repeatable regardless of the machine's speed.
_SEARCH_FILES = 28
_SEARCH_DRIVES = 12
_STATE_BUDGET = 50_000


class PlanningError(ValueError):
    """A plan was not produced. A search cutoff does not prove infeasibility."""

    def __init__(self, message: str, *, proven_impossible: bool = False):
        super().__init__(message)
        self.proven_impossible = proven_impossible


def plan(
    sizes: list[int],
    capacities: list[int],
    target: int,
    *,
    max_sizes: list[int] | None = None,
) -> dict[int, int]:
    """Assign a subset of file indices to drive indices to free at least target.

    All inputs are nonnegative integer bytes. A per-file limit of zero means
    unrestricted. Prefer fewer excess bytes, then fewer files. Bounded searches
    return the best valid plan found, which need not be globally optimal.
    """
    if max_sizes is None:
        max_sizes = [0] * len(capacities)
    if len(max_sizes) != len(capacities):
        raise PlanningError("Provide one file size limit per drive.")
    for values in ((target,), sizes, capacities, max_sizes):
        if any(type(value) is not int or value < 0 for value in values):
            raise PlanningError(
                "Sizes, capacities, limits and target must be nonnegative integer bytes."
            )
    if target == 0:
        return {}

    limits = [min(cap, limit or cap) for cap, limit in zip(capacities, max_sizes, strict=True)]
    largest = max(limits, default=0)
    order = sorted(
        (i for i, size in enumerate(sizes) if 0 < size <= largest),
        key=sizes.__getitem__,
        reverse=True,
    )
    available = sum(sizes[i] for i in order)
    if min(available, sum(capacities)) < target:
        raise PlanningError(
            "The eligible files or total drive capacity cannot cover the target.",
            proven_impossible=True,
        )

    drives = sorted(range(len(capacities)), key=limits.__getitem__, reverse=True)
    uniform = sizes[order[0]] == sizes[order[-1]]
    best = best_score = None
    if not uniform:
        strategies = (True, False) if len(drives) > 1 else (True,)
        for tightest in strategies:
            result = _greedy(sizes, order, capacities, limits, drives, target, tightest)
            if not result:
                continue
            score = sum(sizes[i] for i in result), len(result)
            if best_score is None or score < best_score:
                best, best_score = result, score
                # If even the largest k-1 files fall short, an exact k-file plan is optimal.
                if score[0] == target and sum(sizes[i] for i in order[: len(best) - 1]) < target:
                    return best

    if uniform or len(drives) <= _SEARCH_DRIVES:
        # Reserve the largest group of interchangeable files. Once the other
        # choices are made, this group only needs a count of whole-file slots.
        candidates = []
        bulk = []
        for size, group in groupby(order, key=sizes.__getitem__):
            # No optimal plan needs more than ceil(target / size) copies.
            count = (target - 1) // size + 1
            files = list(islice(group, min(count, len(order))))
            if len(files) >= len(bulk):
                files, bulk = bulk, files
            candidates.extend(files)
            if len(candidates) > _SEARCH_FILES:
                break
        else:
            candidates.sort(key=sizes.__getitem__, reverse=True)
            best, completed = _search(sizes, candidates, bulk, capacities, limits, target, best)
            if not best and completed:
                raise PlanningError(
                    "No whole-file allocation fits the drive capacities and file size limits.",
                    proven_impossible=True,
                )
    if not best:
        raise PlanningError(
            "No plan found within the search limit. A fit may exist. "
            "Try a smaller target or more available space."
        )
    return best


def _greedy(sizes, order, capacities, limits, drives, target, tightest):
    """Try best-fit or worst-fit decreasing, comparing alternative final files."""
    # As sizes decrease, each drive becomes eligible once. Afterwards only its
    # free space matters. The sorted list scales with drive count, not file count.
    free = []
    cursor = 0
    picks = []
    finish = None
    needed = target
    for i in order:
        size = sizes[i]
        while cursor < len(drives) and limits[drives[cursor]] >= size:
            drive = drives[cursor]
            insort(free, (capacities[drive], drive))
            cursor += 1
        if not free or free[-1][0] < size:
            continue
        pos = bisect_left(free, (size,)) if tightest else -1
        space, drive = free[pos]
        if size >= needed:
            # Don't copy the entire plan on each improvement. A prefix length
            # plus its final file identifies the candidate even as picks grows.
            option = (size - needed, len(picks), i, drive)
            if finish is None or option < finish:
                finish = option
            if size == needed:
                break
            continue
        picks.append((i, drive))
        needed -= size
        free.pop(pos)
        if space > size:
            insort(free, (space - size, drive))
    if finish is None:
        return None
    _, count, i, drive = finish
    return dict(picks[:count] + [(i, drive)])


def _search(sizes, order, bulk, capacities, limits, target, best):
    """Branch on individual candidates and solve the repeated group in one step."""
    unit = sizes[bulk[0]]
    suffix = [0] * (len(order) + 1)
    suffix[-1] = len(bulk) * unit
    for k in reversed(range(len(order))):
        suffix[k] = suffix[k + 1] + sizes[order[k]]

    space = capacities.copy()
    picks = {}
    seen = {}
    best_score = (sum(sizes[i] for i in best), len(best)) if best else (suffix[0] + 1, 0)
    best_bulk = None
    budget = _STATE_BUDGET

    def visit(k, total):
        nonlocal best, best_score, best_bulk, budget
        if not budget or total + suffix[k] < target:
            return
        budget -= 1
        if total >= target:
            if (total, len(picks)) < best_score:
                best_score = (total, len(picks))
                best = picks.copy()
                best_bulk = None
            return
        if k == len(order):
            needed = (target - total - 1) // unit + 1
            score = total + needed * unit, len(picks) + needed
            if score >= best_score:
                return
            slots = sum(free // unit for d, free in enumerate(space) if limits[d] >= unit)
            if slots >= needed:
                best_score = score
                best = picks.copy()
                # Materialize potentially thousands of assignments only once.
                best_bulk = space.copy(), needed
            return
        i = order[k]
        size = sizes[i]
        # With zero excess already achieved, a better plan must use fewer files.
        slots = best_score[1] - len(picks) - 1
        if best_score[0] == target and total + max(size, unit) * slots < target:
            return
        # The same residual capacities imply the same total already placed.
        state = (k, tuple(space))
        if state in seen and seen[state] <= len(picks):
            return
        seen[state] = len(picks)
        tried = set()
        for drive, remaining in enumerate(space):
            if size > limits[drive] or size > remaining:
                continue
            # Later candidates are smaller, but the reserved group may be larger.
            # Equal space is symmetric only when the group fits both size limits.
            profile = remaining, limits[drive] >= unit
            if profile in tried:
                continue
            tried.add(profile)
            picks[i] = drive
            space[drive] -= size
            visit(k + 1, total + size)
            space[drive] += size
            del picks[i]
        visit(k + 1, total)

    visit(0, 0)
    if best_bulk:
        free, needed = best_bulk
        files = iter(bulk)
        for drive in sorted(range(len(free)), key=free.__getitem__):
            if limits[drive] < unit:
                continue
            count = min(free[drive] // unit, needed)
            for index in islice(files, count):
                best[index] = drive
            needed -= count
            if not needed:
                break
    return best, budget > 0
