from model import Tool, model_from_env


def double(n):
    return str(n * 2)


def run(model):
    messages = [{"role": "system", "content": "Use tools."}, {"role": "user", "content": "double 4"}]
    tools = [Tool("double", "doubles", {"type": "object"})]
    while True:
        turn = model.complete_tools(messages, tools)
        if not turn.calls:
            return turn.text
        messages.append(turn.message)
        messages += [{"role": "tool", "tool_call_id": c.id, "content": double(**c.arguments)} for c in turn.calls]


if __name__ == "__main__":
    print(run(model_from_env()))
