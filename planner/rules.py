from config import REVIEW_FROM, REVIEW_TASKS


def split_budget(model_input):
    left, split = model_input["budget"], []
    for s in model_input["skills"]:
        n = min(s["need"], left)
        if n <= 0:
            break
        left -= n
        split.append({"skill": s["id"], "tasks": n, "left": left})
    return split


def main_part(tasks):
    return tasks - REVIEW_TASKS if tasks >= REVIEW_FROM else tasks


def build_plan(model_input):
    split = split_budget(model_input)
    queue = [[s["skill"], main_part(s["tasks"])] for s in split]
    queue += [[s["skill"], REVIEW_TASKS] for s in split if s["tasks"] >= REVIEW_FROM]
    days = []
    for d, limit in enumerate(model_input["day_tasks"], 1):
        room, items = limit, {}
        while room and queue:
            sid, n = queue[0]
            k = min(n, room)
            items[sid] = items.get(sid, 0) + k
            room -= k
            if k == n:
                queue.pop(0)
            else:
                queue[0][1] -= k
        days.append({"day": d, "items": [{"skill": s, "tasks": n} for s, n in items.items()]})
    return {"split": split, "days": days}


def check_plan(plan, model_input):
    problems = []
    want = [(s["skill"], s["tasks"]) for s in split_budget(model_input)]
    got = [(s["skill"], s["tasks"]) for s in plan["split"]]
    if got != want:
        problems.append(f"split {got} != {want}")
    limits = model_input["day_tasks"]
    if [d["day"] for d in plan["days"]] != list(range(1, len(limits) + 1)):
        problems.append("wrong days")
    totals, first = {}, []
    for d, limit in zip(plan["days"], limits):
        names = [i["skill"] for i in d["items"]]
        if len(names) != len(set(names)):
            problems.append(f"day {d['day']}: same skill twice")
        if sum(i["tasks"] for i in d["items"]) > limit:
            problems.append(f"day {d['day']}: over its limit of {limit} tasks")
        for i in d["items"]:
            if i["tasks"] < 1:
                problems.append(f"day {d['day']}: {i['skill']} has {i['tasks']} tasks")
            totals[i["skill"]] = totals.get(i["skill"], 0) + i["tasks"]
            if i["skill"] not in first:
                first.append(i["skill"])
    if totals != dict(want):
        problems.append(f"days give {totals}, split says {dict(want)}")
    elif first != [s for s, _ in want]:
        problems.append("skills start out of order")
    return problems
