from settings import REVIEW_FROM, REVIEW_TASKS


def plan_by_rules(model_input):
    split = split_budget(model_input)

    queue = []
    for part in split:
        queue.append({"skill": part["skill"], "tasks": tasks_before_review(part["tasks"])})
    for part in split:
        if part["tasks"] >= REVIEW_FROM:
            queue.append({"skill": part["skill"], "tasks": REVIEW_TASKS})

    days = []
    for day_number, limit in enumerate(model_input["day_tasks"], start=1):
        room = limit
        tasks_by_skill = {}
        while room and queue:
            first = queue[0]
            taken = min(first["tasks"], room)
            tasks_by_skill[first["skill"]] = tasks_by_skill.get(first["skill"], 0) + taken
            room -= taken
            if taken == first["tasks"]:
                queue.pop(0)
            else:
                first["tasks"] -= taken
        items = [{"skill": skill, "tasks": tasks} for skill, tasks in tasks_by_skill.items()]
        days.append({"day": day_number, "items": items})

    return {"split": split, "days": days}


def split_budget(model_input):
    left = model_input["budget"]
    split = []
    for skill in model_input["skills"]:
        tasks = min(skill["need"], left)
        if tasks <= 0:
            break
        left -= tasks
        split.append({"skill": skill["id"], "tasks": tasks, "left": left})
    return split


def tasks_before_review(tasks):
    if tasks >= REVIEW_FROM:
        return tasks - REVIEW_TASKS
    return tasks


def find_mistakes(plan, model_input):
    mistakes = []

    right_split = [(part["skill"], part["tasks"]) for part in split_budget(model_input)]
    plan_split = [(part["skill"], part["tasks"]) for part in plan["split"]]
    if plan_split != right_split:
        mistakes.append(f"split {plan_split} != {right_split}")

    limits = model_input["day_tasks"]
    day_numbers = [day["day"] for day in plan["days"]]
    if day_numbers != list(range(1, len(limits) + 1)):
        mistakes.append("wrong days")

    total_tasks = {}
    start_order = []
    for day, limit in zip(plan["days"], limits):
        skills = [item["skill"] for item in day["items"]]
        if len(skills) != len(set(skills)):
            mistakes.append(f"day {day['day']}: same skill twice")
        if sum(item["tasks"] for item in day["items"]) > limit:
            mistakes.append(f"day {day['day']}: over its limit of {limit} tasks")
        for item in day["items"]:
            if item["tasks"] < 1:
                mistakes.append(f"day {day['day']}: {item['skill']} has {item['tasks']} tasks")
            total_tasks[item["skill"]] = total_tasks.get(item["skill"], 0) + item["tasks"]
            if item["skill"] not in start_order:
                start_order.append(item["skill"])

    if total_tasks != dict(right_split):
        mistakes.append(f"days give {total_tasks}, split says {dict(right_split)}")
    elif start_order != [skill for skill, tasks in right_split]:
        mistakes.append("skills start out of order")
    return mistakes
