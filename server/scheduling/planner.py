"""조리 순서 계산. 기준은 docs/SCHEDULING.md의 '조리 순서 계산 기준'.

점수 = 총 조리 시간 + (단계가 끝난 뒤 기다린 시간 x 등급별 점수)의 합

"각 단계가 몇 분 남았는가"를 하나의 상태로 보고, 1분씩 진행하며 점수가 가장 낮은
길을 찾는다(A*). 1분이 지날 때 드는 점수는 1 + 그때 기다리는 결과물들의 등급 점수다.
상태가 너무 많으면 유망한 상태만 남기는 방식(beam)으로 바꿔서 답을 낸다.
"""
import random
from collections import defaultdict
from heapq import heappop, heappush
from math import gcd

MAX_RECIPES = 2
MAX_BURNERS = 3
WAIT_SCORE = {1: 0, 2: 1, 3: 2, None: 1}
REQUIRED_FIELDS = ("minutes", "uses_burner", "needs_hands", "is_prep")

MAX_STATES = 8_000  # 최적해 탐색에서 살펴볼 최대 상태 수
BEAM_WIDTH = 100
LOCAL_STARTS, LOCAL_TRIES = 4, 500
FINE_MINUTES = 60  # 이보다 오래 기다릴 때는 1분보다 크게 건너뛰며 살펴본다
NOT_STARTED = -1
PREP_MODES = ("before", "during")  # 손질을 조리 전에 끝낼지, 조리 중 손이 빌 때 할지


class ScheduleError(ValueError):
    """순서표를 만들 수 없는 입력. problems는 [{recipe_id, step_no, reason}]."""

    def __init__(self, problems):
        super().__init__(problems)
        self.problems = problems


def make_schedule(recipes, burners, prep_mode="before"):
    """recipes: {recipe_id: schedule_steps}. docs/SCHEMA.md의 POST /schedules 응답을 반환한다."""
    if prep_mode not in PREP_MODES:
        raise ValueError(f"prep_mode는 {', '.join(PREP_MODES)} 중 하나여야 합니다")
    if not 1 <= len(recipes) <= MAX_RECIPES:
        raise ValueError(f"메뉴는 1~{MAX_RECIPES}개여야 합니다")
    if not 1 <= burners <= MAX_BURNERS:
        raise ValueError(f"화구 수는 1~{MAX_BURNERS}이어야 합니다")
    problems = [p for recipe_id, steps in recipes.items() for p in check_steps(recipe_id, steps)]
    if problems:
        raise ScheduleError(problems)

    prep = [
        {"recipe_id": recipe_id, "step_no": s["step_no"], "description": s["description"],
         "minutes": s["minutes"], "minutes_estimated": s["minutes_estimated"],
         "cookware": s["cookware"], "needs_hands": s["needs_hands"]}
        for recipe_id, steps in recipes.items()
        for s in _in_dependency_order(steps) if s["is_prep"] and prep_mode == "before"
    ]
    kitchen = _Kitchen(recipes, burners, prep_mode)
    starts = kitchen.solve()
    if starts is None:
        raise ScheduleError([
            {"recipe_id": r, "step_no": None, "reason": "조건을 모두 지키는 순서가 없습니다"}
            for r in recipes])

    items = [
        {"recipe_id": recipe_id, "step_no": s["step_no"], "description": s["description"],
         "start": start, "end": start + s["minutes"],
         "minutes_estimated": s["minutes_estimated"], "burner": None,
         "cookware": s["cookware"], "needs_hands": s["needs_hands"], "is_prep": bool(s["is_prep"])}
        for (recipe_id, s), start in zip(kitchen.steps, starts)
    ]
    kitchen.assign_burners(items)
    items.sort(key=lambda i: (i["start"], i["end"]))
    return {"total_minutes": max((i["end"] for i in items), default=0), "prep": prep, "items": items}


def check_steps(recipe_id, steps, allow_missing=False):
    """단계의 문제 목록. allow_missing이면 아직 모르는 값(null)은 문제로 보지 않는다(저장할 때)."""
    def problem(step_no, reason):
        return {"recipe_id": recipe_id, "step_no": step_no, "reason": reason}

    if not steps:
        return [problem(None, "schedule_steps가 비어 있습니다")]
    by_no = {s["step_no"]: s for s in steps}
    if len(by_no) != len(steps):
        return [problem(None, "step_no가 겹칩니다")]
    problems = []
    followed = [s["continuous_from"] for s in steps if s["continuous_from"] is not None]
    if len(set(followed)) != len(followed):
        problems.append(problem(None, "한 단계에 continuous_from으로 이어지는 단계가 둘 이상입니다"))
    for s in steps:
        no = s["step_no"]
        missing = [f for f in REQUIRED_FIELDS if s[f] is None]
        if missing and not allow_missing:
            problems.append(problem(no, f"값이 없습니다: {', '.join(missing)}"))
            continue
        if s["minutes"] is not None and s["minutes"] < 1:
            problems.append(problem(no, "minutes는 1 이상이어야 합니다"))
        if any(d not in by_no for d in s["depends_on"]):
            problems.append(problem(no, "depends_on이 없는 단계를 가리킵니다"))
        elif s["is_prep"] and (s["uses_burner"] or any(by_no[d]["is_prep"] == 0 for d in s["depends_on"])):
            problems.append(problem(no, "is_prep 단계는 불을 쓰거나 조리 단계에 의존할 수 없습니다"))
        before = s["continuous_from"]
        if before is not None:
            b = by_no.get(before)
            if (b is None or before not in s["depends_on"] or b["uses_burner"] == 0
                    or s["uses_burner"] == 0 or b["cookware"] != s["cookware"]):
                problems.append(problem(
                    no, "continuous_from은 depends_on에 있고 같은 도구로 화구를 쓰는 단계여야 합니다"))
    if not problems and _in_dependency_order(steps) is None:
        problems.append(problem(None, "단계의 앞뒤 관계가 서로 맞물려 있습니다"))
    return problems


def _in_dependency_order(steps):
    """앞 단계가 먼저 오도록 정렬한다. 순환하면 None."""
    done, ordered, left = set(), [], sorted(steps, key=lambda s: s["step_no"])
    while left:
        ready = next((s for s in left if done.issuperset(s["depends_on"])), None)
        if ready is None:
            return None
        left.remove(ready)
        ordered.append(ready)
        done.add(ready["step_no"])
    return ordered


class _Kitchen:
    """시간표에 넣을 단계들과, 그 사이의 제약. prep_mode가 before면 is_prep 단계는 뺀다."""

    def __init__(self, recipes, burners, prep_mode):
        self.burners = burners
        self.steps = [(r, s) for r, steps in recipes.items()
                      for s in _in_dependency_order(steps) if prep_mode == "during" or not s["is_prep"]]
        index = {(r, s["step_no"]): i for i, (r, s) in enumerate(self.steps)}
        n = len(self.steps)
        self.needs = [[index[r, d] for d in s["depends_on"] if (r, d) in index] for r, s in self.steps]
        self.used_by = [[j for j in range(n) if i in self.needs[j]] for i in range(n)]
        self.continues = [index.get((r, s["continuous_from"])) for r, s in self.steps]
        # 모든 시간이 5의 배수면 5분 단위로 계산해도 결과가 같다
        self.unit = gcd(*(s["minutes"] for _, s in self.steps)) or 1
        self.minutes = [s["minutes"] // self.unit for _, s in self.steps]
        self.hands = [bool(s["needs_hands"]) for _, s in self.steps]
        self.burner = [bool(s["uses_burner"]) for _, s in self.steps]
        self.tool = [(r, s["cookware"]) if s["cookware"] else None for r, s in self.steps]
        self.clash = [  # 손이나 도구가 겹쳐 동시에 할 수 없는 단계들 (비트)
            sum(1 << j for j in range(n) if j != i and (
                (self.hands[i] and self.hands[j]) or (self.tool[i] and self.tool[i] == self.tool[j])))
            for i in range(n)]
        self.wait = [WAIT_SCORE[s["wait_level"]] for _, s in self.steps]
        self.tail = [0] * n  # 이 단계가 끝난 뒤에도 꼭 필요한 최소 시간
        for i in reversed(range(n)):
            self.tail[i] = max((self.minutes[j] + self.tail[j] for j in self.used_by[i]), default=0)

        ancestors = []
        for needs in self.needs:
            ancestors.append(set(needs).union(*(ancestors[d] for d in needs)))
        # 이어서 할 단계가 있는 단계: (앞 단계, 이어지는 단계, 앞 단계가 끝나기 전에 마쳐야 할 단계들)
        # 손·불·도구를 안 쓰고 기다려도 되는 단계는 빨리 시작할수록 좋으므로 미루는 경우를 보지 않는다
        self.at_once = [not (self.clash[i] or self.burner[i] or self.wait[i]) and i not in self.continues
                        for i in range(n)]
        self.links = [(i, j, sorted(ancestors[j] - ancestors[i] - {i}))
                      for j, i in enumerate(self.continues) if i is not None]

    def solve(self):
        """단계별 시작 시각(분). 가능한 순서가 없으면 None."""
        if not self.steps:
            return []
        path, finished = self._search_best()
        if path is None and not finished:
            path = self._search_local() or self._search_beam()
        if path is None:
            return None
        starts = [0] * len(self.steps)
        for time, started in path:
            for i in started:
                starts[i] = time * self.unit
        return starts

    # 비용은 (점수, 시간). 점수가 같으면 빨리 끝나는 쪽을 고른다.

    def _search_best(self):
        first = (NOT_STARTED,) * len(self.steps)
        parents = {first: None}
        costs = {first: (0, 0)}
        closed = set()
        heap = [(self._at_least(first), 0, first)]
        while heap:
            _, _, state = heappop(heap)
            if state in closed:
                continue
            if not any(state):
                path = []
                while parents[state] is not None:
                    state, started = parents[state]
                    path.append((costs[state][1], started))
                return path, True
            closed.add(state)
            if len(closed) > MAX_STATES:
                return None, False
            score, time = costs[state]
            for started, after, passed, added in self._moves(state):
                cost = (score + added, time + passed)
                if after not in costs or cost < costs[after]:
                    costs[after] = cost
                    parents[after] = (state, started)
                    left = self._at_least(after)
                    # 남은 시간이 짧은 상태를 먼저 봐서 동점일 때 빨리 끝낸다
                    heappush(heap, ((cost[0] + left[0], cost[1] + left[1]), -cost[1], after))
        return None, True

    def _search_beam(self):
        first = (NOT_STARTED,) * len(self.steps)
        # 시각마다 {상태: (점수, 직전 (시각, 상태), 그때 시작한 단계)}
        layers = defaultdict(dict, {0: {first: (0, None, ())}})
        best = None  # (점수, 시각, 상태)
        times = [0]
        while times:
            time = heappop(times)
            layer = layers[time]
            ranked = sorted((entry[0] + self._at_least(state)[0], state) for state, entry in layer.items())
            for expected, state in ranked[:BEAM_WIDTH]:
                if best is not None and expected >= best[0]:
                    break
                for started, after, passed, added in self._moves(state):
                    score, then = layer[state][0] + added, time + passed
                    if then not in layers:
                        heappush(times, then)
                    known = layers[then].get(after)
                    if known is None or score < known[0]:
                        layers[then][after] = (score, (time, state), started)
                        if not any(after) and (best is None or (score, then) < best[:2]):
                            best = (score, then, after)
        if best is None:
            return None
        path, at = [], best[1:]
        while at is not None:
            _, before, started = layers[at[0]][at[1]]
            if before is not None:
                path.append((before[0], started))
            at = before
        return path

    def _search_local(self):
        """완성 시각부터 거꾸로, 단계를 최대한 늦게 놓는다. 놓는 차례(order)와 "이것보다
        먼저 끝내기"(ahead)를 조금씩 바꿔 가며 점수를 낮춘다.

        이어서 하는 단계들은 한 덩어리로 놓는다. 그렇게 놓을 수 없는 관계면 None.
        """
        after = {i: j for i, j, _ in self.links}
        blocks = []
        for i, before in enumerate(self.continues):
            if before is None:
                block = [i]
                while block[-1] in after:
                    block.append(after[block[-1]])
                blocks.append(block)
        block_of = {i: b for b, block in enumerate(blocks) for i in block}
        users = [{block_of[j] for i in block for j in self.used_by[i]} - {b} for b, block in enumerate(blocks)]

        rng = random.Random(0)  # 같은 입력이면 항상 같은 순서표가 나오게
        best = None
        for _ in range(LOCAL_STARTS):
            order = list(range(len(blocks)))[::-1]
            if best is not None:
                rng.shuffle(order)
            ahead = {}
            cost, starts = self._place(blocks, users, order, ahead)
            if starts is None:
                return None
            if best is None or cost < best[0]:
                best = cost, starts
            for _ in range(LOCAL_TRIES if len(blocks) > 1 else 0):
                changed, limits = order[:], dict(ahead)
                block = changed.pop(rng.randrange(len(changed)))
                if rng.random() < 0.5:
                    changed.insert(rng.randrange(len(changed) + 1), block)
                    if rng.random() < 0.5:
                        limits.pop(block, None)
                else:
                    limits[block] = rng.choice(changed)
                    changed.append(block)
                found, starts = self._place(blocks, users, changed, limits)
                if found <= cost:
                    cost, order, ahead = found, changed, limits
                    if cost < best[0]:
                        best = cost, starts
        return [(time, (i,)) for i, time in enumerate(best[1])]

    def _place(self, blocks, users, order, ahead):
        """order에서 앞에 있는 덩어리부터 뒤쪽 시간에 놓고 ((점수, 시간), 시작 시각들)을 돌려준다."""
        n = len(self.steps)
        starts, ends = [None] * n, [0] * n  # 완성 시각이 0, 그 전은 음수
        placed, left, burning = set(), list(order), []
        while left:
            b = next((b for b in left if users[b] <= placed), None)
            if b is None:
                return None, None
            left.remove(b)
            block, end = blocks[b], 0
            offsets, later = [], 0  # 덩어리의 끝에서 각 단계의 끝까지
            for i in reversed(block):
                offsets.append((i, later))
                later += self.minutes[i]
            for i, later in offsets:
                for j in self.used_by[i]:
                    if starts[j] is not None:
                        end = min(end, starts[j] + later)
            if ahead.get(b) in placed:
                end = min(end, starts[blocks[ahead[b]][0]])
            moved = True
            while moved:
                moved = False
                for i, later in offsets:
                    stop = end - later
                    start = stop - self.minutes[i]
                    limit = min((starts[j] for j in range(n) if self.clash[i] >> j & 1 and starts[j] is not None
                                 and starts[j] < stop and start < ends[j]), default=stop)
                    if self.burner[i]:
                        over = [j for j in burning if starts[j] < stop and start < ends[j]]
                        if any(sum(starts[j] <= t < ends[j] for j in over) >= self.burners
                               for t in [start, *(starts[j] for j in over)] if t >= start):
                            limit = min(limit, max(starts[j] for j in over))
                    if limit < stop:
                        end = limit + later
                        moved = True
                        break
            for i, later in offsets:
                ends[i] = end - later
                starts[i] = ends[i] - self.minutes[i]
                if self.burner[i]:
                    burning.append(i)
            placed.add(b)
        total = -min(starts)
        waited = sum(self.wait[i] * (max((starts[j] for j in self.used_by[i]), default=0) - ends[i]) for i in range(n))
        return (total + waited, total), [s + total for s in starts]

    def _stuck(self, state):
        """하고 있는 단계가 끝나는 순간 이어서 할 단계를 절대 시작할 수 없으면 True."""
        for i, j, others in self.links:
            left = state[i]
            if left <= 0:
                continue
            ends, hands = {}, 0
            for d in others:  # 앞 단계가 먼저 오는 순서라 ends가 항상 채워져 있다
                if state[d] == 0:
                    continue
                own = state[d] if state[d] > 0 else self.minutes[d]
                ends[d] = own if state[d] > 0 else own + max((ends.get(k, 0) for k in self.needs[d]), default=0)
                hands += own if self.hands[d] else 0
                if ends[d] > left or hands > left:
                    return True
            if any(other > left and self.clash[j] >> k & 1 for k, other in enumerate(state)):
                return True
        return False

    def _at_least(self, state):
        """끝날 때까지 최소한 더 드는 (점수, 시간). 실제보다 크게 잡으면 안 된다."""
        time = hands = burner = done_wait = 0
        for i, left in enumerate(state):
            if left == 0:
                if not self.used_by[i]:
                    done_wait += self.wait[i]  # 완성된 요리는 끝까지 기다린다
                continue
            if left == NOT_STARTED:
                left = self.minutes[i]
            time = max(time, left + self.tail[i])
            if self.hands[i]:
                hands += left
            if self.burner[i]:
                burner += left
        time = max(time, hands, -(-burner // self.burners))
        return time * (1 + done_wait), time

    def _moves(self, state):
        """(지금 시작한 단계, 다음 상태, 지난 시간, 더해진 점수)들."""
        active = used = 0  # 하고 있는 단계들(비트), 쓰고 있는 화구 수
        ready, forced = [], []
        for i, left in enumerate(state):
            if left > 0:
                active |= 1 << i
                used += self.burner[i]
            elif left == NOT_STARTED:
                before = self.continues[i]
                must = before is not None and state[before] == 0  # 방금 끝났으니 바로 이어야 함
                if all(state[d] == 0 for d in self.needs[i]):
                    (forced if must or self.at_once[i] else ready).append(i)
                elif must:
                    return
        for i in forced:
            if not self._fits(i, active, used):
                return
            active |= 1 << i
            used += self.burner[i]

        choices = [(tuple(forced), active, used)]
        for i in ready:
            choices += [(started + (i,), a | 1 << i, u + self.burner[i])
                        for started, a, u in choices if self._fits(i, a, u)]
        for started, active, used in choices:
            if not active:
                continue
            after = list(state)
            for i in started:
                after[i] = self.minutes[i]
            if self._stuck(after):
                continue
            per_minute = 1
            for i, left in enumerate(after):
                if left == 0 and self.wait[i] and (
                        not self.used_by[i]
                        or any(after[j] == NOT_STARTED for j in self.used_by[i])):
                    per_minute += self.wait[i]
            # 새로 시작할 수 있는 단계가 없으면 다음에 하나 끝날 때까지 건너뛴다
            if any(after[i] == NOT_STARTED and self._fits(i, active, used) for i in ready):
                passed = max(1, min(left for left in after if left > 0) // FINE_MINUTES)
            else:
                passed = min(left for left in after if left > 0)
            yield (started, tuple(left - passed if left > 0 else left for left in after),
                   passed, per_minute * passed)

    def _fits(self, i, active, used):
        return not self.clash[i] & active and used + self.burner[i] <= self.burners

    def assign_burners(self, items):
        """화구 번호를 붙인다. 이어서 하는 단계는 반드시, 같은 도구는 되도록 쓰던 화구에 둔다."""
        free_at = [0] * self.burners
        last = {}
        order = sorted((i for i in range(len(items)) if self.burner[i]),
                       key=lambda i: (items[i]["start"], self.continues[i] is None))
        for i in order:
            item = items[i]
            if self.continues[i] is not None:
                burner = items[self.continues[i]]["burner"] - 1
            else:
                free = [b for b in range(self.burners) if free_at[b] <= item["start"]]
                burner = last.get(self.tool[i])
                if burner not in free:
                    burner = free[0]
            free_at[burner] = item["end"]
            if self.tool[i]:
                last[self.tool[i]] = burner
            item["burner"] = burner + 1
