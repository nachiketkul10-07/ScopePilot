"""Turn unresolved findings into reviewable questions and proposed work."""
import re


def gap_question(statement: str, booking: bool = False):
    """Return a topic, a neutral question, possible answers, and affected work."""
    text = statement.casefold()
    if re.search(r"\b(?:issue|borrow|lend|lent|rent\w*|loan\w*)\b", text) and re.search(r"\b(?:books?|library)\b", text):
        return (
            "library_lending", "Can customers borrow books, buy them, or both?",
            ["Borrow through membership", "Buy books", "Both borrowing and buying"],
            ["Product catalogue", "Book borrowing and purchase flow"],
        )
    if re.search(r"catalog(?:ue)?|inventory|categori[sz]|stock", text):
        return (
            "catalogue", "How should items be organized and their availability tracked?",
            ["Organize by category and update availability manually", "Track availability automatically"],
            ["Product catalogue", "Inventory management"],
        )
    rules = [
        (r"account|authenticat|sign.?in|login", "accounts", "Do customers need an account to book?",
         ["Book as a guest", "Offer an optional account", "Require an account"], ["Booking form design", "Customer account flow"]),
        (r"\bpay\b|\bpaid\b|payment|pricing|prices|charge", "payment", "Should customers pay through the website or in person?",
         ["Pay in person only (no online payment)", "Pay online", "Offer both"], ["Booking checkout", "Pricing and payment details"]),
        (r"package|service types|services offered|service options", "packages", "What services or packages should customers be able to book?",
         ["One standard service", "Choose from multiple packages"], ["Service selection", "Booking form design"]),
        (r"time slots?|preferred dates?|appointment|\bschedul\w*\b|booking times?", "schedule", "How should customers choose an appointment time?",
         ["Choose an available time slot", "Request a preferred date for staff to confirm"], ["Booking form design", "Appointment scheduling"]),
    ]
    for pattern, topic, question, options, affects in rules:
        if re.search(pattern, text):
            if booking:
                return topic, question, options, affects
            general_work = {
                "accounts": ["Customer account flow"],
                "payment": ["Pricing and payment details"],
                "packages": ["Service selection"],
                "schedule": ["Appointment scheduling"],
            }
            general_choices = {
                "accounts": ("Do users need to sign in?", ["No account", "Optional account", "Account required"]),
                "payment": ("How should users pay?", ["Pay outside the website", "Pay online", "Offer both"]),
                "packages": ("How should services be listed?", ["One standard service", "Multiple service options"]),
                "schedule": ("How should users schedule?", ["Choose an available time", "Request a date for staff to confirm"]),
            }
            question, options = general_choices[topic]
            return topic, question, options, general_work[topic]
    if re.search(r"deadline|launch|timeline|\bdate\b", text):
        return "deadline", "How should we agree on the website deadline?", ["Set a fixed launch date later", "Agree on a flexible timeline"], ["Website delivery plan"]
    if re.search(r"design|layout|style|color|colour|simple", text):
        return "design", "How should we choose the website design?", ["Use a simple layout", "Review a custom design with the client"], ["Website design"]
    return None, f"Could you clarify: {statement.strip().rstrip('.?')}?", ["Not required for this project"], ["Website planning"]


def decision_topic(question: str):
    if re.search(r"account|authenticat|sign.?in|login", question, re.I):
        return "accounts"
    if re.search(r"\bpay\b|\bpaid\b|payment|pricing|prices|charge", question, re.I):
        return "payment"
    topic, _, _, _ = gap_question(question)
    # A question about information collected on a form does not answer when to book.
    if topic == "schedule" and re.search(r"information|details|data|collect", question, re.I):
        return None
    return topic
