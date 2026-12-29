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

    def score(result: dict[int, int]) -> tuple[int, int]:
        return sum(sizes[i] for i in result), len(result)

    drives = sorted(range(len(capacities)), key=limits.__getitem__, reverse=True)
    best = None
    for tightest in (True, False):
        result = _greedy(sizes, order, capacities, limits, drives, target, tightest)
        if result and (best is None or score(result) < score(best)):
            best = result
            if score(best) == (target, 1):
                return best

    if len(drives) <= _SEARCH_DRIVES:
        # Equal-size files are interchangeable. No optimal plan needs more than
        # ceil(target / size) copies, even in folders containing thousands.
        candidates = []
        for size, group in groupby(order, key=sizes.__getitem__):
            count = (target - 1) // size + 1
            candidates.extend(islice(group, min(count, _SEARCH_FILES + 1)))
            if len(candidates) > _SEARCH_FILES:
                break
        else:
            best, completed = _search(sizes, candidates, capacities, limits, target, best)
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


def _search(sizes, order, capacities, limits, target, best):
    """Branch and bound over small inputs. Report whether search completed."""
    suffix = [0] * (len(order) + 1)
    for k in reversed(range(len(order))):
        suffix[k] = suffix[k + 1] + sizes[order[k]]

    space = capacities.copy()
    picks = {}
    seen = {}
    best_score = (sum(sizes[i] for i in best), len(best)) if best else (suffix[0] + 1, 0)
    budget = _STATE_BUDGET

    def visit(k, total):
        nonlocal best, best_score, budget
        if not budget or total + suffix[k] < target:
            return
        budget -= 1
        if total >= target:
            if (total, len(picks)) < best_score:
                best_score = (total, len(picks))
                best = picks.copy()
            return
        i = order[k]
        size = sizes[i]
        # With zero excess already achieved, a better plan must use fewer files.
        slots = best_score[1] - len(picks) - 1
        if best_score[0] == target and total + size * slots < target:
            return
        # The same residual capacities imply the same total already placed.
        state = (k, tuple(space))
        if state in seen and seen[state] <= len(picks):
            return
        seen[state] = len(picks)
        tried = set()
        for drive, remaining in enumerate(space):
            if size > limits[drive] or size > remaining or remaining in tried:
                continue
            # Both drives that can accept this file can accept every smaller
            # file under their per-file limits, so equal free space is symmetric.
            tried.add(remaining)
            picks[i] = drive
            space[drive] -= size
            visit(k + 1, total + size)
            space[drive] += size
            del picks[i]
        visit(k + 1, total)

    visit(0, 0)
    return best, budget > 0
