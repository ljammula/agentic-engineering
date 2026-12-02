"""With and without reflection, on 20 short writing briefs with hard constraints that code checks.

Both arms get the same generator prompt (built from the case's checks) and are judged by the same code function.
`answer` is a known draft that passes the checks, which shows each case can be satisfied.
"""
from .example import generate_system, hard_checks, run

WITHOUT = "One generation from the generator prompt, taken as is."
WITH = "Reflection: generate, evaluate (a model verdict plus the code checks), regenerate with the feedback, up to 3 rounds."


def _case(n, brief, max_words, required, banned, answer):
    return {"id": f"rf{n:02d}", "brief": brief, "max_words": max_words, "required": required,
            "banned": banned, "answer": answer}


CASES = [
    _case(1, "A tagline for a rooftop solar panel kit.", 8, ("solar",), (), "Solar power for every roof you own"),
    _case(2, "A slogan for a reusable water bottle.", 6, ("refill",), ("plastic",), "Refill, reuse, repeat: simply hydrate"),
    _case(3, "A tagline for a night-shift coffee roaster.", 7, ("midnight", "bold"), (), "Bold midnight roast keeps you going"),
    _case(4, "A tagline for a bicycle repair shop.", 5, ("spokes",), ("l",), "Straight spokes, smooth rides"),
    _case(5, "A tagline for a community garden.", 9, ("grow", "together"), (), "Grow together, one seed at a time"),
    _case(6, "A tagline for a language-learning app.", 6, ("speak",), ("t",), "Speak up, speak boldly, speak daily"),
    _case(7, "A slogan for a late-night bakery.", 10, ("fresh", "dawn"), (), "Fresh bread long before the dawn arrives"),
    _case(8, "A tagline for noise-cancelling headphones.", 5, ("quiet",), ("m",), "Find your quiet"),
    _case(9, "A tagline for a trail-running shoe.", 8, ("trail",), ("fast", "best"), "Trail ready from the first step"),
    _case(10, "A slogan for a neighborhood library.", 12, ("stories", "open"), (), "Open doors, open minds, endless stories for everyone"),
    _case(11, "A tagline for a home energy monitor.", 7, ("watt",), ("h",), "Know every watt you use"),
    _case(12, "A tagline for a children's science museum.", 6, ("curious",), (), "Stay curious, touch everything"),
    _case(13, "A tagline for a travel insurance company.", 9, ("journey", "covered"), ("p",), "Every journey covered, from takeoff to landing"),
    _case(14, "A tagline for a recycled-paper notebook.", 5, ("paper",), (), "Paper with a second life"),
    _case(15, "A tagline for a mountain hut.", 8, ("summit",), ("l",), "Rest here, then reach the summit"),
    _case(16, "A tagline for a weekend farmers' market.", 10, ("local", "fresh"), (), "Fresh local food from growers you know"),
    _case(17, "A slogan for a smart thermostat.", 6, ("cozy",), ("n",), "Cozy rooms, smaller bills"),
    _case(18, "A slogan for a city bike-share.", 5, ("ride",), ("car", "cars"), "Ride the city your way"),
    _case(19, "A tagline for a chess club.", 7, ("move",), ("d",), "Plan carefully, make your move"),
    _case(20, "A tagline for a bird-watching tour.", 12, ("wings", "dawn"), (), "Follow the wings at dawn"),
]


def _checks(case):
    return case["max_words"], case["required"], case["banned"]


def without(complete, case):
    return complete(generate_system(*_checks(case)), case["brief"]).strip().strip('"')


def with_pattern(complete, case):
    return run(complete, case["brief"], *_checks(case))[2]


def correct(answer, case):
    return not hard_checks(answer, *_checks(case))
