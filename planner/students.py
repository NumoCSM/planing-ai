from config import MAX_PLAN_DAYS, MINUTE_OPTIONS, SCHOOL_WEEKS
from planner.prepare import school_position


GRADE_WEIGHTS = {1: 2, 2: 3, 3: 4, 4: 6, 5: 8, 6: 9, 7: 10, 8: 10, 9: 12, 10: 9, 11: 8, 12: 8}
SCENARIOS = {"current": 30, "test": 20, "ahead": 16, "catch_up": 12, "exam": 12, "olympiad": 10}
STYLES = ["mixed", "mixed", "mixed", "all_strong", "weak_basics"]
SCHEDULES = ["every_day", "weekdays", "some_days_off", "weekend_more"]


def clamp(x):
    return round(min(max(x, 0.05), 1.0), 2)


def pick_situation(rng):
    scenario = rng.choices(list(SCENARIOS), weights=list(SCENARIOS.values()))[0]
    grade = rng.choices(list(GRADE_WEIGHTS), weights=list(GRADE_WEIGHTS.values()))[0]
    week = rng.randint(1, SCHOOL_WEEKS)
    if scenario == "exam":
        grade, week = rng.choice([9, 12]), rng.randint(26, SCHOOL_WEEKS)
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


def add_results(rng, results, topic, level, usage, complex_gap, grade_known=0.94):
    if rng.random() < grade_known:
        results[topic["code"]] = clamp(level)
    for s in topic["skills"]:
        if rng.random() < usage:
            gap = complex_gap if s["code"].endswith(".K") else 0
            results[s["code"]] = clamp(level - gap + rng.gauss(0, 0.1))


def forget(results, topic):
    results.pop(topic["code"], None)
    for s in topic["skills"]:
        results.pop(s["code"], None)


def pick_goals(rng, scenario, cur, grade, current, results):
    school = cur.school
    pos = school.index(current)
    if scenario == "current":
        return [current["code"]]
    if scenario == "test":
        this_year = [t for t in school[:pos + 1] if t["grade"] == grade]
        if len(this_year) > 1 and rng.random() < 0.4:
            return [t["code"] for t in this_year[-2:]]
        skills = current["skills"]
        if len(skills) > 2 and rng.random() < 0.25:
            picked = set(rng.sample([s["code"] for s in skills], rng.randint(2, min(4, len(skills) - 1))))
            return [s["code"] for s in skills if s["code"] in picked]
        return [current["code"]]
    if scenario == "ahead":
        return [school[min(pos + rng.randint(1, 6), len(school) - 1)]["code"]]
    if scenario == "catch_up":
        return [rng.choice([t for t in school if t["grade"] == grade - 1])["code"]]
    if scenario == "exam":
        return rng.sample([t["code"] for t in school if grade - 2 <= t["grade"] <= grade and t["code"] in results], 2)
    return [rng.choice([t for t in cur.topics if t["week"] is None and t["grade"] <= grade])["code"]]


def schedule(rng, scenario):
    base = rng.choices(MINUTE_OPTIONS, weights=range(len(MINUTE_OPTIONS), 0, -1))[0]
    days = rng.randint(1, MAX_PLAN_DAYS) if scenario == "test" or rng.random() < 0.25 else MAX_PLAN_DAYS
    kind, start = rng.choice(SCHEDULES), rng.randrange(7)
    minutes = []
    for d in range(days):
        weekend = (start + d) % 7 >= 5
        if (kind == "weekdays" and weekend) or (kind == "some_days_off" and rng.random() < 0.3):
            minutes.append(0)
        elif kind == "weekend_more" and weekend:
            minutes.append(min(base * 2, MINUTE_OPTIONS[-1]))
        else:
            minutes.append(base)
    if not any(minutes):
        minutes[0] = base
    return minutes


def make_student(rng, cur):
    scenario, grade, week = pick_situation(rng)
    current, taught = school_position(cur, grade, week)
    if scenario == "ahead" and current is cur.school[-1]:
        scenario = "current"

    ability = rng.uniform(0.75, 0.98) if scenario == "olympiad" else rng.uniform(0.35, 0.97)
    style = rng.choice(STYLES[:-1] if scenario == "olympiad" else STYLES)
    usage = rng.choice([0.0, rng.random(), 1.0])
    complex_gap = rng.uniform(0, 0.25)
    results = {}
    for t in cur.school:
        if t["code"] in taught:
            add_results(rng, results, t, topic_level(rng, t, grade, ability, style), usage, complex_gap)
    if rng.random() < 0.35:
        skills = [s["code"] for t in cur.school if t["code"] in taught for s in t["skills"]]
        for code in rng.sample(skills, min(len(skills), rng.randint(1, 2))):
            results[code] = round(rng.uniform(0.2, 0.6), 2)
    if rng.random() < 0.5:
        level = min(ability + rng.gauss(0, 0.1), 0.85)
        add_results(rng, results, current, level, max(usage, 0.3), complex_gap, grade_known=0.5)

    goals = pick_goals(rng, scenario, cur, grade, current, results)
    for code in dict.fromkeys(cur.topic_of.get(g, g) for g in goals):
        t = cur.topic[code]
        if scenario == "ahead" or (scenario == "olympiad" and rng.random() < 0.6):
            forget(results, t)
        elif scenario == "olympiad":
            results[code] = round(rng.uniform(0.3, 0.9), 2)
        elif scenario == "catch_up":
            forget(results, t)
            add_results(rng, results, t, rng.uniform(0.2, 0.65), usage, complex_gap, grade_known=1.0)
        elif scenario in ("test", "exam"):
            results[code] = clamp(min(results.get(code, ability + rng.gauss(0, 0.1)), 0.85))
    if scenario == "olympiad":
        for t in cur.topics:
            if t["week"] is None and t["grade"] <= grade and t["code"] not in goals and rng.random() < 0.3:
                results[t["code"]] = round(rng.uniform(0.3, 0.9), 2)

    return {"grade": grade, "week": week, "goal": goals, "results": results,
            "minutes": schedule(rng, scenario), "context": {"scenario": scenario}}
