import json
import math

from config import (CHECK_TASKS, GRAPH_FILE, MAX_NEAR_TOPICS, MAX_OLD_WEAK_TOPICS, MAX_PLAN_DAYS, MAX_PLAN_SKILLS,
                    MIN_TASKS, MINUTES_PER_TASK, PREREQ_DEPTH, TARGET_ACCURACY, TASKS_PER_LESSON_HOUR, WEAK_BELOW)


PROMPT = ("You are a math study planner. Split the budget between the skills in the given order, "
          "then fill each day up to its task limit; a day with limit 0 is a rest day. Answer with JSON.")


class Curriculum:
    def __init__(self, topics):
        self.topics = topics
        self.topic = {t["code"]: t for t in topics}
        self.order = {t["code"]: i for i, t in enumerate(topics)}
        self.topic_of = {s["code"]: t["code"] for t in topics for s in t["skills"]}
        self.school = [t for t in topics if t["week"] is not None]

    def ancestors(self, code):
        found, stack = set(), list(self.topic[code]["prereq"])
        while stack:
            c = stack.pop()
            if c not in found:
                found.add(c)
                stack.extend(self.topic[c]["prereq"])
        return found


def load_curriculum():
    return Curriculum(json.loads(GRAPH_FILE.read_text(encoding="utf-8")))


def school_position(cur, grade, week):
    this_year = [t for t in cur.school if t["grade"] == grade]
    current = ([t for t in this_year if t["week"] <= week] or this_year[:1])[-1]
    taught = {t["code"] for t in cur.school
              if t["grade"] < grade or (t["grade"] == grade and t["week"] < current["week"])}
    return current, taught


def topic_accuracy(topic, results):
    if topic["code"] in results:
        return results[topic["code"]]
    known = [results[s["code"]] for s in topic["skills"] if s["code"] in results]
    return round(sum(known) / len(known), 2) if known else None


def is_complex(skill):
    return skill["code"].endswith(".K")


def relevant_topics(cur, goal_topics, results):
    dist, frontier = {g: 0 for g in goal_topics}, list(goal_topics)
    while frontier:
        nxt = []
        for code in frontier:
            for p in cur.topic[code]["prereq"]:
                if p not in dist:
                    dist[p] = dist[code] + 1
                    nxt.append(p)
        frontier = nxt

    weakest = {}
    for code in dist:
        t = cur.topic[code]
        level = topic_accuracy(t, results)
        accs = [results.get(s["code"], level) for s in t["skills"] if not is_complex(s)]
        accs = [a for a in accs if a is not None]
        weakest[code] = min(accs) if accs else None

    near = sorted((c for c in dist if 0 < dist[c] <= PREREQ_DEPTH), key=lambda c: (dist[c], -cur.order[c]))
    old_weak = sorted((c for c in dist if dist[c] > PREREQ_DEPTH and weakest[c] is not None
                       and weakest[c] < WEAK_BELOW), key=weakest.get)
    keep = set(goal_topics) | set(near[:MAX_NEAR_TOPICS]) | set(old_weak[:MAX_OLD_WEAK_TOPICS])
    return [(t, dist[t["code"]]) for t in cur.topics if t["code"] in keep]


def analyse(cur, state):
    _, taught = school_position(cur, state["grade"], state["week"])
    results = state["results"]
    goal_topics = list(dict.fromkeys(cur.topic_of.get(g, g) for g in state["goal"]))
    goal_skills = set()
    for g in state["goal"]:
        if g in cur.topic:
            goal_skills.update(s["code"] for s in cur.topic[g]["skills"])
        else:
            goal_skills.add(g)

    plan, skipped = [], []
    for t, depth in relevant_topics(cur, goal_topics, results):
        level = topic_accuracy(t, results)
        is_goal = t["code"] in goal_topics
        if level is None and t["code"] in taught:
            plan.append({"id": t["code"], "topic": t["code"], "role": "check", "accuracy": None, "need": CHECK_TASKS,
                         "depth": depth})
            continue
        full = t["hours"] / len(t["skills"]) * TASKS_PER_LESSON_HOUR
        if is_goal:
            wanted = [s for s in t["skills"] if s["code"] in goal_skills]
        else:
            wanted = [s for s in t["skills"] if not is_complex(s)]
        for s in wanted:
            acc = results.get(s["code"], level)
            item = {"id": s["code"], "topic": t["code"], "accuracy": acc, "depth": depth}
            if acc is None:
                plan.append({**item, "role": "learn", "need": math.ceil(full)})
            elif acc >= TARGET_ACCURACY:
                skipped.append({**item, "why": "mastered"})
            elif acc < WEAK_BELOW or is_goal:
                need = max(MIN_TASKS, math.ceil(round(full * (TARGET_ACCURACY - acc) / TARGET_ACCURACY, 6)))
                plan.append({**item, "role": "fix" if acc < WEAK_BELOW else "polish", "need": need})
            else:
                skipped.append({**item, "why": "good_enough"})

    plan.sort(key=priority)
    return {"plan": plan, "skipped": skipped, "goal_topics": goal_topics}


def priority(s):
    if s["role"] == "fix":
        return 0 if s["depth"] <= 1 else 1, s["accuracy"]
    return {"check": 2, "learn": 3, "polish": 4}[s["role"]], s["accuracy"] or 0


def day_limits(minutes, need):
    caps = [m // MINUTES_PER_TASK for m in minutes[:MAX_PLAN_DAYS]]
    if sum(caps) <= need:
        return caps
    level = 0
    while sum(min(c, level) for c in caps) < need:
        level += 1
    return [min(c, level) for c in caps]


def prepare(cur, state):
    info = analyse(cur, state)
    kept = info["plan"][:MAX_PLAN_SKILLS]
    limits = day_limits(state["minutes"], sum(s["need"] for s in kept))
    model_input = {"day_tasks": limits, "budget": sum(limits),
                   "skills": [{k: s[k] for k in ("id", "role", "accuracy", "need")} for s in kept]}
    return model_input, info


def schema_for(model_input):
    ids = [s["id"] for s in model_input["skills"]]
    n = len(model_input["day_tasks"])

    def obj(props):
        return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}

    split = obj({"skill": {"type": "string", "enum": ids}, "tasks": {"type": "integer"}, "left": {"type": "integer"}})
    item = obj({"skill": {"type": "string", "enum": ids}, "tasks": {"type": "integer"}})
    day = obj({"day": {"type": "integer"}, "items": {"type": "array", "items": item}})
    return obj({"split": {"type": "array", "items": split},
                "days": {"type": "array", "items": day, "minItems": n, "maxItems": n}})


def messages(model_input, plan=None):
    out = [{"role": "system", "content": PROMPT},
           {"role": "user", "content": json.dumps(model_input, separators=(",", ":"))}]
    if plan is not None:
        out.append({"role": "assistant", "content": json.dumps(plan, separators=(",", ":"))})
    return out
