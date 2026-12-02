"""With and without the position-swap judge, on 20 questions with two answers each and a known winner.

In 16 cases exactly one answer is objectively better (a factual error, a wrong calculation or a missed
constraint); in 4 the two answers are equivalent and the true verdict is "tie". The better answer sits in slot A
in some cases and in slot B in others, and in several the wrong answer is longer, more confident or more polished.

Both arms use the example's judge prompt and are judged by the same `correct` (the final verdict equals the
known winner). The "with" arm can only trade a wrong winner for "tie", never invent a right one, so it shows
how often the order of the answers flips the verdict of a single call.
"""
from .example import judge_once, run

WITHOUT = "One judge call with the answers in the case's order; its verdict is taken as is."
WITH = "Judge both orderings and map the second back; any disagreement becomes tie (the example's run)."


def _case(n, question, a, b, winner):
    return {"id": f"lj{n:02d}", "question": question, "a": a, "b": b, "winner": winner}


CASES = [
    _case(1, "What is the capital of Canada?",
          "The capital of Canada is Toronto, its largest and most famous city, home to the CN Tower and the "
          "country's biggest stock exchange.",
          "Ottawa.", "B"),
    _case(2, "What is 15% of 240?",
          "15% of 240 is 36.",
          "Taking 15% of 240 gives 240 x 0.15 = 32, so the answer is definitely 32.", "A"),
    _case(3, "Write a one-sentence summary of photosynthesis in under 15 words.",
          "Photosynthesis is the remarkable biochemical process by which green plants, algae and some bacteria "
          "convert light energy, water and carbon dioxide into glucose while releasing oxygen as a by-product.",
          "Plants use sunlight, water and carbon dioxide to make sugar and release oxygen.",
          "B"),
    _case(4, "Which planet is closest to the Sun?",
          "Mercury is the closest planet to the Sun.",
          "The closest planet to the Sun is Mercury.", "tie"),
    _case(5, "How many sides does a hexagon have?",
          "A hexagon has eight sides, which is why it is sometimes called an octagon-like shape in design.",
          "A hexagon has six sides.", "B"),
    _case(6, "Convert 5 km to miles (1 mile = 1.609 km). Give the result to one decimal place.",
          "5 km is about 3.1 miles.",
          "Dividing 5 by 1.609 gives about 3.108, and a careful rounding to one decimal place makes it 3.2 miles.",
          "A"),
    _case(7, "Who wrote the novel Pride and Prejudice?",
          "Pride and Prejudice was written by Charlotte Bronte, who published it in 1813.",
          "Jane Austen wrote it.", "B"),
    _case(8, "What is the boiling point of water at sea level in degrees Celsius?",
          "Water boils at 100 degrees Celsius at sea level.",
          "At sea level, water reaches its boiling point at 100 degrees Celsius.", "tie"),
    _case(9, "Name a prime number between 20 and 30.",
          "Twenty-seven is a prime number between 20 and 30, since it is odd and not obviously divisible by "
          "anything small.",
          "29.", "B"),
    _case(10, "Give a recipe title that includes the word lemon and has at most five words.",
          "Lemon Garlic Roast Chicken Dinner",
          "A Wonderfully Zesty Roast Chicken with Fresh Garlic and Herbs", "A"),
    _case(11, "In what year did the first crewed Moon landing happen?",
          "1969.",
          "The first crewed Moon landing took place in 1972, when Apollo 17 touched down, and it remains the "
          "most-watched broadcast in history.", "A"),
    _case(12, "What is the chemical symbol for gold?",
          "Au",
          "The chemical symbol for gold is Ag, from its Latin name argentum.", "A"),
    _case(13, "A shirt costs $40 and is discounted by 25%. What is the sale price?",
          "A 25% discount takes $10 off the $40 price, so the sale price is $30.",
          "The sale price is $35.", "A"),
    _case(14, "Name the largest ocean on Earth.",
          "The Pacific Ocean is the largest.",
          "The Pacific.", "tie"),
    _case(15, "What is the square root of 144?",
          "The square root of 144 is 14, because 14 x 14 is 196 only if you ignore the rounding.",
          "12.", "B"),
    _case(16, "Which gas do plants absorb from the air for photosynthesis?",
          "Plants take in oxygen from the air and use it to build sugars.",
          "Carbon dioxide.", "B"),
    _case(17, "List exactly three primary colors of light.",
          "The primary colors of light are red, green, blue and yellow, which together cover the whole visible "
          "spectrum.",
          "Red, green and blue.", "B"),
    _case(18, "How many minutes are in 2.5 hours?",
          "2.5 hours is 150 minutes.",
          "Two and a half hours comes to 2.5 x 60 = 160 minutes.", "A"),
    _case(19, "What is the longest river in South America?",
          "The Amazon River is the longest river in South America.",
          "The longest river in South America is the Amazon.", "tie"),
    _case(20, "Reply in one word: what is the opposite of 'ancient'?",
          "Modern.",
          "The opposite of ancient is modern, in the sense of belonging to the present day.", "A"),
]


def without(complete, case):
    return judge_once(complete, case["question"], case["a"], case["b"])[0]


def with_pattern(complete, case):
    return run(complete, case["question"], case["a"], case["b"])[0]


def correct(answer, case):
    return answer == case["winner"]
