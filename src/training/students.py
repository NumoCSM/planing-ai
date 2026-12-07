import random

from curriculum.curriculum import is_complex
from settings import MAX_PLAN_DAYS, MINUTE_OPTIONS
from training.settings import SCHOOL_WEEKS

GRADE_WEIGHTS = {1: 2, 2: 3, 3: 4, 4: 6, 5: 8, 6: 9, 7: 10, 8: 10, 9: 12, 10: 9, 11: 8, 12: 8}
SCENARIOS = {"current": 30, "test": 20, "ahead": 16, "catch_up": 12, "exam": 12, "olympiad": 10}
STYLES = ["mixed", "mixed", "mixed", "all_strong", "weak_basics"]
SCHEDULES = ["every_day", "weekdays", "some_days_off", "weekend_more"]


def make_student(number, curriculum):
    rng = random.Random(number)
    scenario, grade, week = pick_situation(rng)
    current = curriculum.current_topic(grade, week)
    taught = curriculum.taught_topics(grade, week)
    if scenario == "ahead" and current is curriculum.school_topics[-1]:
        scenario = "current"

    if scenario == "olympiad":
        ability = rng.uniform(0.75, 0.98)
        style = rng.choice(STYLES[:-1])
    else:
        ability = rng.uniform(0.35, 0.97)
        style = rng.choice(STYLES)
    some_usage = rng.random()
    app_usage = rng.choice([0.0, some_usage, 1.0])
    complex_gap = rng.uniform(0, 0.25)

    results = {}
    for topic in curriculum.school_topics:
        if topic["code"] in taught:
            level = topic_level(rng, topic, grade, ability, style)
            add_results(rng, results, topic, level, app_usage, complex_gap)

    if rng.random() < 0.35:
        taught_skills = []
        for topic in curriculum.school_topics:
            if topic["code"] in taught:
                for skill in topic["skills"]:
                    taught_skills.append(skill["code"])
        count = min(len(taught_skills), rng.randint(1, 2))
        for code in rng.sample(taught_skills, count):
            results[code] = round(rng.uniform(0.2, 0.6), 2)

    if rng.random() < 0.5:
        level = min(ability + rng.gauss(0, 0.1), 0.85)
        add_results(rng, results, current, level, max(app_usage, 0.3), complex_gap, topic_result_chance=0.5)

    goals = pick_goals(rng, scenario, curriculum, grade, current, results)
    for code in curriculum.goal_topics(goals):
        topic = curriculum.topic_by_code[code]
        if scenario == "ahead":
            forget(results, topic)
        elif scenario == "olympiad":
            if rng.random() < 0.6:
                forget(results, topic)
            else:
                results[code] = round(rng.uniform(0.3, 0.9), 2)
        elif scenario == "catch_up":
            forget(results, topic)
            level = rng.uniform(0.2, 0.65)
            add_results(rng, results, topic, level, app_usage, complex_gap, topic_result_chance=1.0)
        elif scenario in ("test", "exam"):
            guess = ability + rng.gauss(0, 0.1)
            results[code] = clamp(min(results.get(code, guess), 0.85))

    if scenario == "olympiad":
        for topic in curriculum.topics:
            if topic["week"] is None and topic["grade"] <= grade and topic["code"] not in goals and rng.random() < 0.3:
                results[topic["code"]] = round(rng.uniform(0.3, 0.9), 2)

    minutes = pick_minutes(rng, scenario)
    return {"grade": grade, "week": week, "goal": goals, "results": results, "minutes": minutes,
            "context": {"scenario": scenario}}


def pick_situation(rng):
    scenario = rng.choices(list(SCENARIOS.keys()), weights=list(SCENARIOS.values()))[0]
    grade = rng.choices(list(GRADE_WEIGHTS.keys()), weights=list(GRADE_WEIGHTS.values()))[0]
    week = rng.randint(1, SCHOOL_WEEKS)
    if scenario == "exam":
        grade = rng.choice([9, 12])
        week = rng.randint(26, SCHOOL_WEEKS)
    if scenario == "olympiad" and grade < 5:
        grade = rng.randint(5, 12)
    if scenario == "catch_up" and grade == 1:
        scenario = "current"
    return scenario, grade, week


def topic_level(rng, topic, grade, ability, style):
    years_ago = grade - topic["grade"]
    if style == "all_strong":
        return rng.uniform(0.88, 1.0)
    if style == "weak_basics" and years_ago >= 2:
        return rng.uniform(0.3, 0.68)
    return ability + rng.gauss(0, 0.12) + 0.05 * min(years_ago, 4)


def add_results(rng, results, topic, level, app_usage, complex_gap, topic_result_chance=0.94):
    if rng.random() < topic_result_chance:
        results[topic["code"]] = clamp(level)
    for skill in topic["skills"]:
        if rng.random() < app_usage:
            gap = 0
            if is_complex(skill):
                gap = complex_gap
            results[skill["code"]] = clamp(level - gap + rng.gauss(0, 0.1))


def forget(results, topic):
    results.pop(topic["code"], None)
    for skill in topic["skills"]:
        results.pop(skill["code"], None)


def clamp(accuracy):
    return round(min(max(accuracy, 0.05), 1.0), 2)


def pick_goals(rng, scenario, curriculum, grade, current, results):
    school = curriculum.school_topics
    position = school.index(current)
    if scenario == "current":
        return [current["code"]]
    if scenario == "test":
        return pick_test_goals(rng, school[:position + 1], grade, current)
    if scenario == "ahead":
        step = rng.randint(1, 6)
        return [school[min(position + step, len(school) - 1)]["code"]]
    if scenario == "catch_up":
        last_year = [topic for topic in school if topic["grade"] == grade - 1]
        return [rng.choice(last_year)["code"]]
    if scenario == "exam":
        recent = [topic["code"] for topic in school
                  if grade - 2 <= topic["grade"] <= grade and topic["code"] in results]
        return rng.sample(recent, 2)
    olympiad = [topic for topic in curriculum.topics if topic["week"] is None and topic["grade"] <= grade]
    return [rng.choice(olympiad)["code"]]


def pick_test_goals(rng, school_so_far, grade, current):
    this_year = [topic for topic in school_so_far if topic["grade"] == grade]
    if len(this_year) > 1 and rng.random() < 0.4:
        return [topic["code"] for topic in this_year[-2:]]
    skills = current["skills"]
    if len(skills) > 2 and rng.random() < 0.25:
        codes = [skill["code"] for skill in skills]
        count = rng.randint(2, min(4, len(skills) - 1))
        picked = set(rng.sample(codes, count))
        return [skill["code"] for skill in skills if skill["code"] in picked]
    return [current["code"]]


def pick_minutes(rng, scenario):
    base = rng.choices(MINUTE_OPTIONS, weights=range(len(MINUTE_OPTIONS), 0, -1))[0]
    if scenario == "test" or rng.random() < 0.25:
        days = rng.randint(1, MAX_PLAN_DAYS)
    else:
        days = MAX_PLAN_DAYS
    kind = rng.choice(SCHEDULES)
    first_weekday = rng.randrange(7)
    minutes = []
    for day in range(days):
        weekend = (first_weekday + day) % 7 >= 5
        if kind == "weekdays" and weekend:
            minutes.append(0)
        elif kind == "some_days_off" and rng.random() < 0.3:
            minutes.append(0)
        elif kind == "weekend_more" and weekend:
            minutes.append(min(base * 2, MINUTE_OPTIONS[-1]))
        else:
            minutes.append(base)
    if not any(minutes):
        minutes[0] = base
    return minutes
