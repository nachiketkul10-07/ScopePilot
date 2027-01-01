"""Turn unresolved findings into reviewable questions and proposed work."""
import re


def _specific_gap_question(statement: str, booking: bool = False):
    """Return a topic, a neutral question, possible answers, and affected work."""
    text = statement.casefold()
    if re.search(r"\bbudget\b", text) or re.search(r"\b(?:hosting|gateway)\b.*\b(?:fees?|costs?|owner|responsib)", text):
        parts = []
        if "budget" in text:
            parts.append("What is the project budget?")
        if re.search(r"hosting|gateway|maintenance|ongoing", text):
            parts.append("Who will pay the ongoing hosting, payment gateway or maintenance fees mentioned in the finding?")
        return "project_costs", " ".join(parts) or "Who is responsible for these ongoing fees?", [], ["Project budget and operating costs"]
    if re.search(r"fulfill(?:ment)?|fulfil(?:ment)?|pickup|pick.up|collection|collect orders", text) and re.search(r"delivery|pickup|pick.up|collection|collect", text):
        if not re.search(r"fees?|zones?|areas?|slots?|schedule|timing|hours", text):
            return "fulfillment", "Will customers collect orders in-store, receive home delivery, or both?", ["Store pickup only", "Home delivery only", "Both pickup and delivery"], ["Fulfillment & Zones"]
    if re.search(r"\b(?:sizes?|dimensions?)\b", text) and re.search(r"\b(?:same|vague|ambiguous|unspecified|unclear|missing)\b", text):
        return (
            "product_sizes", "What exact sizes are available for each product whose sizes are unclear?",
            [], ["Product catalogue", "Shopping cart"],
        )
    payment = re.search(r"\b(?:payment|payments|pay|prepaid)\b", text)
    pricing = re.search(r"\b(?:price|prices|pricing|costs?)\b", text)
    if payment and pricing:
        return (
            "payment_pricing", "Which payment methods should customers use, and what are the prices for each product or service?",
            [], ["Checkout", "Pricing and payment details"] if booking else ["Checkout", "Product catalogue"],
        )
    if pricing and not re.search(r"delivery|shipping|hosting|gateway|budget", text):
        return "pricing", "What are the prices for each product or service, including any variations?", [], ["Pricing and payment details"]
    if re.search(r"\b(?:delivery|shipping)\b", text):
        details = []
        if re.search(r"\b(?:zones?|areas?|locations?|postal codes?|postcodes?|pin codes?)\b", text):
            details.append("which areas do you deliver to")
        if re.search(r"\b(?:fees?|charges?|rates?|costs?|pricing)\b", text):
            details.append("what are the delivery fees")
        if re.search(r"\b(?:scheduling|schedule|slots?|times?|timing|dates?|hours?|windows?)\b", text):
            details.append("when can customers receive their orders")
        if details:
            question = ", ".join(details[:-1]) + (" and " if len(details) > 1 else "") + details[-1] + "?"
            return "delivery_details", question[0].upper() + question[1:], [], ["Delivery scheduler", "Checkout"]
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
    concrete_rules = [
        (r"refund|return policy|cancellation", "refunds", "What cancellation, return or refund rules should the website follow?", ["Order management"]),
        (r"\blanguages?\b|multilingual", "language", "Which language or languages should the website support?", ["Website content"]),
        (r"customer (?:data|information|details)|contact (?:details|information)|data collection", "customer_details", "What information should the website collect, and which fields must customers provide?", ["Customer forms"]),
        (r"photos?|images?|logos?|content|copywriting|visual assets", "content", "Which content and visual assets should be included, and who will provide them?", ["Website content"]),
        (r"notifications?|confirmations?|alerts?", "notifications", "When should notifications be sent, to whom, and through which channels?", ["Notifications"]),
        (r"admin|staff access|staff roles?", "admin", "What should staff be able to manage, and who should have access?", ["Admin dashboard"]),
    ]
    for pattern, topic, question, affects in concrete_rules:
        if re.search(pattern, text):
            return topic, question, [], affects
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
        return "deadline", "What exact date should the website be ready, and are there any intermediate milestones?", [], ["Website delivery plan"]
    if re.search(r"design|layout|style|color|colour|simple", text):
        return "design", "Which pages and features must be included, and what design or complexity limits should the website follow?", [], ["Website design"]
    return None, f"Could you clarify: {statement.strip().rstrip('.?')}?", ["Not required for this project"], ["Website planning"]


def gap_question(statement: str, booking: bool = False):
    """Keep compound gaps answerable in full, including uncommon business details."""
    topic, question, options, affects = _specific_gap_question(statement, booking)
    if topic is None:
        return topic, question, [], affects
    # A known template can still omit other topics from the source finding.
    # Ask for a written answer to the entire finding when several details appear.
    if re.search(r"\b(?:and|as well as|along with)\b|[,;]", statement, re.I):
        complete_topics = {"payment_pricing", "delivery_details", "project_costs", "product_sizes", "design", "deadline", "catalogue"}
        # A compact question is appropriate only when it covers each detected topic.
        groups = {
            "payment": r"\b(?:payment|payments|pay|prepaid|checkout|refunds?)\b",
            "price": r"\b(?:prices?|pricing|costs?)\b",
            "delivery": r"\b(?:delivery|shipping|pickup|fulfillment)\b",
            "size": r"\b(?:sizes?|dimensions?)\b",
            "account": r"\b(?:accounts?|login|authentication|registration)\b",
            "inventory": r"\b(?:inventory|stock|catalogue|catalog|categories)\b",
            "budget": r"\b(?:budget|hosting|gateway|maintenance)\b",
            "design": r"\b(?:design|layout|pages|features|complexity)\b",
            "date": r"\b(?:deadline|launch|milestones?|timeline)\b",
        }
        mentioned = {name for name, pattern in groups.items() if re.search(pattern, statement, re.I)}
        addressed = {name for name, pattern in groups.items() if re.search(pattern, question, re.I)}
        if topic not in complete_topics or mentioned - addressed:
            return topic, f"Could you clarify all of these details: {statement.strip().rstrip('.?')}?", [], affects
    return topic, question, options, affects


def decision_topic(question: str):
    topic, _, _, _ = gap_question(question)
    if topic in {"product_sizes", "payment_pricing", "delivery_details"}:
        return topic
    if re.search(r"account|authenticat|sign.?in|login", question, re.I):
        return "accounts"
    if re.search(r"\bpay\b|\bpaid\b|payment|pricing|prices|charge", question, re.I):
        return "payment"
    # A question about information collected on a form does not answer when to book.
    if topic == "schedule" and re.search(r"information|details|data|collect", question, re.I):
        return None
    return topic
