import math

from curriculum.curriculum import is_complex
from settings import (CHECK_TASKS, MAX_NEAR_TOPICS, MAX_OLD_WEAK_TOPICS, MAX_PLAN_DAYS, MAX_PLAN_SKILLS, MIN_TASKS,
                      MINUTES_PER_TASK, PREREQ_DEPTH, TARGET_ACCURACY, TASKS_PER_LESSON_HOUR, WEAK_BELOW)


def find_needs(curriculum, student):
    taught = curriculum.taught_topics(student["grade"], student["week"])
    results = student["results"]
    goal_topics = curriculum.goal_topics(student["goal"])
    goal_skills = set()
    for goal in student["goal"]:
        if goal in curriculum.topic_by_code:
            for skill in curriculum.topic_by_code[goal]["skills"]:
                goal_skills.add(skill["code"])
        else:
            goal_skills.add(goal)

    to_study = []
    skipped = []
    for topic, depth in topics_to_look_at(curriculum, goal_topics, results):
        level = topic_accuracy(topic, results)
        is_goal = topic["code"] in goal_topics

        if level is None and topic["code"] in taught:
            to_study.append({"id": topic["code"], "topic": topic["code"], "role": "check", "accuracy": None,
                             "need": CHECK_TASKS, "depth": depth})
            continue

        tasks_from_zero = topic["hours"] / len(topic["skills"]) * TASKS_PER_LESSON_HOUR
        if is_goal:
            skills = [skill for skill in topic["skills"] if skill["code"] in goal_skills]
        else:
            skills = [skill for skill in topic["skills"] if not is_complex(skill)]

        for skill in skills:
            accuracy = results.get(skill["code"], level)
            item = {"id": skill["code"], "topic": topic["code"], "accuracy": accuracy, "depth": depth}
            if accuracy is None:
                item["role"] = "learn"
                item["need"] = math.ceil(tasks_from_zero)
                to_study.append(item)
            elif accuracy >= TARGET_ACCURACY:
                item["why"] = "mastered"
                skipped.append(item)
            elif accuracy < WEAK_BELOW:
                item["role"] = "fix"
                item["need"] = tasks_to_fix(tasks_from_zero, accuracy)
                to_study.append(item)
            elif is_goal:
                item["role"] = "polish"
                item["need"] = tasks_to_fix(tasks_from_zero, accuracy)
                to_study.append(item)
            else:
                item["why"] = "good_enough"
                skipped.append(item)

    to_study.sort(key=study_order)
    return {"to_study": to_study, "skipped": skipped, "goal_topics": goal_topics}


def make_model_input(needs, minutes):
    skills = []
    need = 0
    for skill in needs["to_study"][:MAX_PLAN_SKILLS]:
        skills.append({"id": skill["id"], "role": skill["role"], "accuracy": skill["accuracy"], "need": skill["need"]})
        need += skill["need"]
    day_tasks = tasks_per_day(minutes, need)
    return {"day_tasks": day_tasks, "budget": sum(day_tasks), "skills": skills}


def topics_to_look_at(curriculum, goal_topics, results):
    distance = distance_to_goal(curriculum, goal_topics)
    weakest = {}
    for code in distance:
        weakest[code] = weakest_accuracy(curriculum.topic_by_code[code], results)

    near = []
    old_weak = []
    for code in distance:
        if 0 < distance[code] <= PREREQ_DEPTH:
            near.append(code)
        elif distance[code] > PREREQ_DEPTH and weakest[code] is not None and weakest[code] < WEAK_BELOW:
            old_weak.append(code)
    near.sort(key=lambda code: (distance[code], -curriculum.position[code]))
    old_weak.sort(key=lambda code: weakest[code])

    keep = set(goal_topics)
    keep.update(near[:MAX_NEAR_TOPICS])
    keep.update(old_weak[:MAX_OLD_WEAK_TOPICS])
    chosen = []
    for topic in curriculum.topics:
        if topic["code"] in keep:
            chosen.append((topic, distance[topic["code"]]))
    return chosen


def distance_to_goal(curriculum, goal_topics):
    distance = {}
    for code in goal_topics:
        distance[code] = 0
    layer = list(goal_topics)
    while layer:
        next_layer = []
        for code in layer:
            for prereq in curriculum.topic_by_code[code]["prereq"]:
                if prereq not in distance:
                    distance[prereq] = distance[code] + 1
                    next_layer.append(prereq)
        layer = next_layer
    return distance


def topic_accuracy(topic, results):
    if topic["code"] in results:
        return results[topic["code"]]
    known = [results[skill["code"]] for skill in topic["skills"] if skill["code"] in results]
    if known:
        return round(sum(known) / len(known), 2)
    return None


def weakest_accuracy(topic, results):
    level = topic_accuracy(topic, results)
    accuracies = []
    for skill in topic["skills"]:
        if is_complex(skill):
            continue
        accuracy = results.get(skill["code"], level)
        if accuracy is not None:
            accuracies.append(accuracy)
    if accuracies:
        return min(accuracies)
    return None


def tasks_to_fix(tasks_from_zero, accuracy):
    missing = TARGET_ACCURACY - accuracy
    tasks = round(tasks_from_zero * missing / TARGET_ACCURACY, 6)
    return max(MIN_TASKS, math.ceil(tasks))


def study_order(skill):
    if skill["role"] == "fix" and skill["depth"] <= 1:
        group = 0
    elif skill["role"] == "fix":
        group = 1
    elif skill["role"] == "check":
        group = 2
    elif skill["role"] == "learn":
        group = 3
    else:
        group = 4
    return group, skill["accuracy"] or 0


def tasks_per_day(minutes, need):
    room = [day_minutes // MINUTES_PER_TASK for day_minutes in minutes[:MAX_PLAN_DAYS]]
    if sum(room) <= need:
        return room
    cap = 0
    while sum(min(day_room, cap) for day_room in room) < need:
        cap += 1
    return [min(day_room, cap) for day_room in room]
