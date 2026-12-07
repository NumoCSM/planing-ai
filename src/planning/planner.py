from curriculum.curriculum import Curriculum
from neural_net.neural_net import NeuralNet
from planning.answer import make_answer
from planning.needs import find_needs, make_model_input
from planning.rules import find_mistakes, plan_by_rules


class Planner:
    def __init__(self, use_neural_net=True):
        self.curriculum = Curriculum()
        self.neural_net = None
        if use_neural_net:
            self.neural_net = NeuralNet()

    def plan(self, student):
        needs = find_needs(self.curriculum, student)
        model_input = make_model_input(needs, student["minutes"])
        plan = plan_by_rules(model_input)
        source = "rules"
        if self.neural_net is not None and model_input["skills"] and model_input["budget"]:
            try:
                neural_plan = self.neural_net.make_plan(model_input)
                if not find_mistakes(neural_plan, model_input):
                    plan = neural_plan
                    source = "neural"
            except Exception:
                pass
        return make_answer(self.curriculum, student, needs, plan, source)

    def close(self):
        if self.neural_net is not None:
            self.neural_net.close()
