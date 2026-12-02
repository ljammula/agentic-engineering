from model import Tool, model_from_env


def run(model):
    model.complete_tools([{"role": "user", "content": "q"}], [Tool("t", "d", {"type": "object"})])
    return "stopped"


if __name__ == "__main__":
    print(run(model_from_env()))
