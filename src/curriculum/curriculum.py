import json

from settings import CURRICULUM_FILE


def is_complex(skill):
    return skill["code"].endswith(".K")


class Curriculum:
    def __init__(self):
        self.topics = json.loads(CURRICULUM_FILE.read_text(encoding="utf-8"))
        self.school_topics = [topic for topic in self.topics if topic["week"] is not None]
        self.topic_by_code = {}
        self.position = {}
        self.topic_of_skill = {}
        for number, topic in enumerate(self.topics):
            self.topic_by_code[topic["code"]] = topic
            self.position[topic["code"]] = number
            for skill in topic["skills"]:
                self.topic_of_skill[skill["code"]] = topic["code"]

    def goal_topics(self, goals):
        topics = []
        for goal in goals:
            code = self.topic_of_skill.get(goal, goal)
            if code not in topics:
                topics.append(code)
        return topics

    def current_topic(self, grade, week):
        this_year = [topic for topic in self.school_topics if topic["grade"] == grade]
        started = [topic for topic in this_year if topic["week"] <= week]
        if started:
            return started[-1]
        return this_year[0]

    def taught_topics(self, grade, week):
        current = self.current_topic(grade, week)
        taught = set()
        for topic in self.school_topics:
            if topic["grade"] < grade or (topic["grade"] == grade and topic["week"] < current["week"]):
                taught.add(topic["code"])
        return taught

    def all_prerequisites(self, code):
        found = set()
        to_visit = list(self.topic_by_code[code]["prereq"])
        while to_visit:
            prereq = to_visit.pop()
            if prereq not in found:
                found.add(prereq)
                to_visit.extend(self.topic_by_code[prereq]["prereq"])
        return found
