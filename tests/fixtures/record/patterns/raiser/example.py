from model import Request, model_from_env


def fails(model):
    model.complete(Request(system="s", prompt="p"))
    raise ValueError("bad")


def swallow(model):
    try:
        fails(model)
    except ValueError:
        return None


if __name__ == "__main__":
    swallow(model_from_env())
    print("done")
