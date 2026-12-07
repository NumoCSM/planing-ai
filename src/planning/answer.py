import math

from planning.rules import tasks_before_review
from settings import MINUTE_OPTIONS, MINUTES_PER_TASK


def make_answer(curriculum, student, needs, plan, source):
    tasks_of_skill = {}
    for part in plan["split"]:
        tasks_of_skill[part["skill"]] = part["tasks"]

    chosen_minutes = student["minutes"][:len(plan["days"])]
    study_days = len([minutes for minutes in chosen_minutes if minutes > 0])
    need = sum(skill["need"] for skill in needs["to_study"])
    days = describe_days(plan, needs, chosen_minutes, tasks_of_skill)

    if need:
        covered = round(sum(tasks_of_skill.values()) / need, 2)
    else:
        covered = 1.0

    planned_skills = []
    skipped = []
    for skill in needs["to_study"]:
        if skill["id"] in tasks_of_skill:
            planned_skills.append({"skill": skill["id"], "topic": skill["topic"], "role": skill["role"],
                                   "accuracy": skill["accuracy"], "tasks": tasks_of_skill[skill["id"]],
                                   "need": skill["need"],
                                   "for": goals_served(curriculum, skill["topic"], needs["goal_topics"])})
        else:
            skipped.append({"skill": skill["id"], "topic": skill["topic"], "accuracy": skill["accuracy"],
                            "why": "no_time"})
    for skill in needs["skipped"]:
        skipped.append({"skill": skill["id"], "topic": skill["topic"], "accuracy": skill["accuracy"],
                        "why": skill["why"]})

    return {
        "source": source,
        "goal": student["goal"],
        "minutes": describe_minutes(chosen_minutes, days, study_days, need),
        "covered": covered,
        "skills": planned_skills,
        "skipped": skipped,
        "days": days,
    }


def describe_days(plan, needs, chosen_minutes, tasks_of_skill):
    skill_by_id = {skill["id"]: skill for skill in needs["to_study"]}
    done = {}
    days = []
    for day, minutes in zip(plan["days"], chosen_minutes):
        items = []
        for item in day["items"]:
            skill = skill_by_id[item["skill"]]
            done_before = done.get(item["skill"], 0)
            done[item["skill"]] = done_before + item["tasks"]
            mode = task_mode(skill, done_before, tasks_of_skill[item["skill"]])
            items.append({"skill": item["skill"], "topic": skill["topic"], "tasks": item["tasks"], "mode": mode})
        day_tasks = sum(item["tasks"] for item in items)
        days.append({"day": day["day"], "minutes": day_tasks * MINUTES_PER_TASK, "rest": minutes == 0,
                     "items": items})
    return days


def task_mode(skill, done_before, planned_tasks):
    if skill["role"] == "check":
        return "check"
    if done_before >= tasks_before_review(planned_tasks):
        return "review"
    if skill["role"] == "learn":
        return "learn"
    return "practice"


def describe_minutes(chosen_minutes, days, study_days, need):
    for_everything = None
    if study_days:
        for_everything = math.ceil(need / study_days) * MINUTES_PER_TASK
    enough_option = None
    if need:
        for option in MINUTE_OPTIONS:
            if option // MINUTES_PER_TASK * study_days >= need:
                enough_option = option
                break
    return {
        "chosen": chosen_minutes,
        "planned": [day["minutes"] for day in days],
        "for_everything": for_everything,
        "enough_option": enough_option,
    }


def goals_served(curriculum, topic, goal_topics):
    if topic in goal_topics:
        return [topic]
    return [goal for goal in goal_topics if topic in curriculum.all_prerequisites(goal)]
