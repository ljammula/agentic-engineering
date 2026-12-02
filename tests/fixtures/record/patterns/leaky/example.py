from pathlib import Path

from model import Request, model_from_env


class Thing:
    pass


def ask(model):
    return model.complete(Request(system="s", prompt="p")).text


def where(path, n):
    return [path, Thing(), n, {"k": (1, 2)}]


if __name__ == "__main__":
    model = model_from_env()
    ask(model)
    where(Path("/" + "Us" + "ers/someone/x"), 3)
    print("done")
