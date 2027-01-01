"""Identify questions that need a concrete detail and offer illustrative answers."""

import re


def needs_text_answer(question: str, options: list[str]) -> bool:
    lower = question.casefold()
    if not options or options == ["Not required for this project"] or lower.startswith("could you clarify:"):
        return True
    if re.search(r"\b(?:deadline|launch date|website.*ready|website.*due)\b", lower):
        return True
    if re.search(r"\b(?:which|what) (?:specific )?(?:services|service packages|packages|products|delivery zones|areas|postal codes|prices|contact details|business hours)", lower):
        return True
    if re.search(r"\b(?:what|which)\b.*\b(?:exact address|contact number|opening hours|delivery fee)\b", lower):
        return True
    return False


def example_answer(question: str, options: list[str]) -> str:
    """Return an illustration only; never save it as a client's choice."""
    if not needs_text_answer(question, options) and options:
        return f"“{options[0]}” — if that matches what the client wants."
    lower = question.casefold()
    examples = [
        (r"exact sizes", "Product A and Product B both come in 7-inch and 9-inch sizes."),
        (r"payment methods.*prices", "We accept online payment and cash on delivery. Product A costs ₹500 and Product B costs ₹750."),
        (r"areas.*delivery fees.*receive", "We deliver within 5 km, charge ₹50, and deliver between 10 AM and 6 PM."),
        (r"deadline|launch date|website.*ready|website.*due", "We need the website ready by 15 February."),
        (r"postal codes?|delivery zones?|delivery areas?|shipping area", "We deliver only to addresses within 10 km of our store."),
        (r"opening hours|business hours|availability|time slots?", "Customers can book Monday to Friday, 10 AM to 5 PM."),
        (r"service packages|\bpackages\b|\bservices\b", "We offer a basic service and a premium service. Each has its own price."),
        (r"\bproducts\b", "We sell three product types, each offered in two sizes."),
        (r"delivery fee|prices|pricing|price|cost", "The basic service costs ₹500. Any extra charge is shown before booking."),
        (r"address|location", "Customers visit our main branch; the website should display its address."),
        (r"contact|customer details|information.*collect", "Ask for the customer's name, phone number and email."),
        (r"design|layout|style|simple", "Use a clean layout with our logo and easy-to-find navigation."),
        (r"catalog|inventory|stock|categori", "Group items by category and show whether each is available."),
    ]
    for pattern, example in examples:
        if re.search(pattern, lower):
            return f"“{example}”"
    if options and options != ["Not required for this project"]:
        return f"“{options[0]}”, with the exact details confirmed by the client."
    return "“We need [specific detail]. It should work like [how the client wants it to work].”"


