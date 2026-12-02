"""With and without self-consistency, on 20 multi-step word problems that each have one integer answer.

Both arms use the example's SYSTEM prompt; they differ only in how many samples the answer comes from.
"""
from .example import SYSTEM, extract_answer, run

SAMPLES = 5
WITHOUT = "One sample: the model reasons once and its last Answer line is the answer."
WITH = "Five samples, then a majority vote in code (run with samples=5); a tie or too few parseable samples is an error."

CASES = [
    {"id": "sc01", "answer": 84, "question": (
        "A bakery bakes 8 trays of rolls with 24 rolls on each tray. It sells 75% of the rolls at $0.50 each "
        "and the rest at $0.25 each. How many dollars does the bakery take in?")},
    {"id": "sc02", "answer": 282, "question": (
        "A train travels for 2 hours 30 minutes at 84 km/h, stops for 25 minutes, then travels for 45 minutes "
        "at 96 km/h. How many kilometers does it cover while moving?")},
    {"id": "sc03", "answer": 22, "question": (
        "A 600 liter tank holds 150 liters. Pipe A adds 25 liters a minute and pipe B drains 10 liters a minute. "
        "After 10 minutes pipe B is closed and pipe A keeps running. How many minutes after the start is the "
        "tank full?")},
    {"id": "sc04", "answer": 2448, "question": (
        "Priya earns $4,000 a month. She pays 20% of it in rent, spends 15% of what is left on food, and "
        "saves 10% of what is left after that. How many dollars remain after she has saved?")},
    {"id": "sc05", "answer": 60, "question": (
        "A recipe makes 12 cookies from 180 g of flour and 90 g of sugar. Maya has 1.2 kg of flour and 450 g "
        "of sugar and bakes only whole batches. What is the most cookies she can make?")},
    {"id": "sc06", "answer": 84, "question": (
        "A jacket costs $80. The shop raises the price by 25%, then takes 20% off the new price, then adds "
        "5% sales tax to the discounted price. How many dollars does the customer pay?")},
    {"id": "sc07", "answer": 92, "question": (
        "A dinner bill is $160 and the group adds a 15% tip. Three friends split the total in the ratio "
        "1 : 3 : 4. How many dollars does the friend with the largest share pay?")},
    {"id": "sc08", "answer": 740, "question": (
        "A runner runs 5 laps of a 400 m track at 4 m/s and then 3 more laps at 5 m/s. How many seconds does "
        "the whole run take?")},
    {"id": "sc09", "answer": 156, "question": (
        "A library has 1,200 books. 35% are fiction, and one fifth of the non-fiction books are about "
        "science. How many science books does the library have?")},
    {"id": "sc10", "answer": 1071, "question": (
        "A worker earns $18 an hour for the first 40 hours of a week and 1.5 times that for every hour after. "
        "One week she works 9, 9, 8, 10 and 12 hours from Monday to Friday and 5 hours on Saturday. How many "
        "dollars does she earn that week?")},
    {"id": "sc11", "answer": 99, "question": (
        "A phone plan costs $25 a month and includes 5 GB. Each extra GB, or part of a GB, costs $4. Over "
        "three months a customer uses 4.2 GB, 6.5 GB and 8.1 GB. How many dollars does the customer pay in "
        "total?")},
    {"id": "sc12", "answer": 2, "question": (
        "Two candles are lit at the same time. One is 24 cm tall and burns 3 cm an hour. The other is 40 cm "
        "tall and burns 2 cm an hour. After how many hours is the second candle exactly twice as tall as "
        "the first?")},
    {"id": "sc13", "answer": 160, "question": (
        "A rectangular lawn measures 18 m by 12 m. A gravel path 1 m wide runs along the whole inside edge "
        "of the lawn, so the grass lies inside the path. How many square meters of grass are there?")},
    {"id": "sc14", "answer": 3600, "question": (
        "Someone invests $2,000 at 10% a year, compounded annually, for 2 years. They then add $580 and move "
        "the whole amount to an account paying 20% for one more year. How many dollars do they have at the "
        "end?")},
    {"id": "sc15", "answer": 94, "question": (
        "A student's average over 5 tests is 78. After a 6th test the average is 80. What score on a 7th "
        "test brings the average over all 7 tests to 82?")},
    {"id": "sc16", "answer": 34, "question": (
        "Ben is 4 times as old as his sister. In 6 years he will be 2.5 times as old as she will be then. "
        "How old will Ben be in 10 years?")},
    {"id": "sc17", "answer": 20, "question": (
        "A 30 liter bottle holds a 20% salt solution. How many liters of pure water must be added to make "
        "it a 12% salt solution?")},
    {"id": "sc18", "answer": 150, "question": (
        "Ana can paint a fence in 6 hours and Ben can paint it in 3 hours. They start together, and after "
        "1 hour Ana leaves and Ben finishes alone. How many minutes does the whole job take?")},
    {"id": "sc19", "answer": 96, "question": (
        "A car uses 7.5 liters of fuel per 100 km and fuel costs $1.60 a liter. How many dollars of fuel "
        "does a round trip of 2 x 400 km cost?")},
    {"id": "sc20", "answer": 14760, "question": (
        "A theater has 30 rows. The first row has 12 seats and each row after it has 2 more seats than the "
        "row before. Tickets cost $15 and 80% of all seats are sold. How many dollars do the ticket sales "
        "bring in?")},
]


def without(complete, case):
    return complete(SYSTEM, case["question"])


def with_pattern(complete, case):
    answer, _votes, _samples, _dropped = run(complete, case["question"], samples=SAMPLES)
    return f"Answer: {answer}"


def correct(answer, case):
    return extract_answer(answer) == str(case["answer"])
