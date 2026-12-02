"""With and without routing, on 20 customer messages that each have one true category (billing, technical, general).

Design: the outcome is the routed label. Both arms end with a first line `category: <label>` and are judged by the same
code function, which reads that line and compares it with the case's category.
  - without: one prompt that states the three categories, asks for the label, then a reply written as that
    category's specialist (the example's own specialist prompts are included), in one call.
  - with: the example's `run` (classify call, code-validated label, specialist call); its label is written in the same format.
Category rules used for the truth: billing = the money itself (charges, refunds, invoices, tax, cards on a bill);
technical = something is broken or errors out, even on a payment or invoice page; general = everything else
(pre-sales, policy, feedback, account admin). Several cases mix signals on purpose (a payment page that errors,
praise that mentions billing).
"""
import re

from .example import CLASSIFY_SYSTEM, SPECIALISTS, run

WITHOUT = "One call: label the message and answer it as that category's specialist, in the fixed format `category: <label>` then the reply."
WITH = "Routing: a classify call, a code-validated label, then the specialist prompt for that label (run)."

BASELINE_SYSTEM = (
    CLASSIFY_SYSTEM.split(" Reply with")[0]
    + ". Then answer the message as the specialist for that category. The specialists are:\n"
    + "\n".join(f"- {label}: {prompt}" for label, prompt in SPECIALISTS.items())
    + "\nReply in exactly this format: first line `category: <billing|technical|general>`, then the reply."
)

_RAW = [
    ("billing", "I was charged twice for my subscription this month and need the duplicate invoice corrected."),
    ("billing", "Can I get a refund for the annual plan I bought yesterday? The app works fine, I just changed my mind."),
    ("billing", "The renewal emailed me a receipt for 49 dollars, but my plan page still says Free. Which one is right?"),
    ("technical", "I get Error 502 whenever I open the invoices page, and I need the March invoice for my taxes."),
    ("billing", "Why was I charged 12 dollars of tax on my last invoice when I did not pay tax before?"),
    ("billing", "I cancelled my plan last month and was billed again today."),
    ("technical", "The app crashes on launch since the latest update."),
    ("technical", "I cannot log in and the password reset email never arrives."),
    ("technical", "The export button produces an empty CSV file every time."),
    ("technical", "The Pay now button spins forever and never completes, although my card works in other shops."),
    ("technical", "Sync between my phone and laptop stopped on Monday. My plan is fully paid."),
    ("technical", "Our webhook calls to your API return 401 even though the key is the one from the dashboard."),
    ("general", "What are your support hours, and is there a phone number?"),
    ("general", "Where can I send a suggestion for a new feature?"),
    ("general", "Thanks, the agent who sorted out my billing problem last week was great."),
    ("general", "I want to close my account and have all my data deleted. What happens next?"),
    ("general", "Is your service available in Canada, and in French?"),
    ("general", "Do you offer an on-premise version, and who can I talk to about a contract for 500 users?"),
    ("general", "Can I change the name on my account to my company's name?"),
    ("billing", "My invoice shows the wrong company address. How do I get it corrected?"),
]
CASES = [{"id": f"rt{n:02d}", "category": category, "message": message} for n, (category, message) in enumerate(_RAW, 1)]


def _category_line(reply):
    first = reply.strip().splitlines()[0] if reply.strip() else ""
    found = re.match(r"^\W*category\s*:\s*\W*([a-z]+)", first, re.IGNORECASE)
    return found.group(1).lower() if found else None


def without(complete, case):
    return complete(BASELINE_SYSTEM, case["message"])


def with_pattern(complete, case):
    label, reply = run(complete, case["message"])
    return f"category: {label}\n{reply}"


def correct(answer, case):
    return _category_line(answer) == case["category"]
