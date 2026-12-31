"""Identify broad business types without putting private client details in web searches."""

import re


def website_category(text: str, profile: str | None) -> str:
    categories = (
        (r"\b(?:library|borrow books|lend books)\b", "library book lending and sales"),
        (r"\b(?:car wash|car washes|auto detailing)\b", "car wash appointment booking"),
        (r"\b(?:cake|cakes|bakery|bakeries)\b", "bakery ordering"),
        (r"\b(?:restaurant|cafe|food delivery)\b", "restaurant ordering and reservations"),
        (r"\b(?:clinic|dentist|hospital|doctor)\b", "clinic appointment booking"),
        (r"\b(?:salon|barber|spa)\b", "salon appointment booking"),
        (r"\b(?:hotel|resort)\b", "hotel bookings"),
        (r"\b(?:school|tuition|course|education)\b", "education and course information"),
        (r"\b(?:portfolio|photographer|photography)\b", "professional portfolio and enquiries"),
        (r"\b(?:property|real estate)\b", "real estate listings"),
        (r"\b(?:gym|fitness)\b", "fitness classes and memberships"),
    )
    for pattern, category in categories:
        if re.search(pattern, text, re.I):
            return category
    return {
        "ecommerce": "online product ordering",
        "booking": "service appointment booking",
        "education_portal": "education and course information",
    }.get(profile, "small business service website")


_EXAMPLES = {
    "car wash appointment booking": (
        "Public examples show separate service selection and pricing, vehicle details, "
        "appointment date and time, contact information and a booking confirmation. "
        "Some businesses use mobile service areas, technician selection and online payment; "
        "ask whether those are needed for this client.",
        ["https://www.washdoctors.co.uk/blog/how-to-book-a-car-wash/",
         "https://www.easy-car-wash.co.uk/booking-appointments"],
    ),
    "bakery ordering": (
        "Public examples offer cake customization, size pricing and pickup selection. "
        "Some use postal-code delivery checks; others accept custom orders without web payment. "
        "Clarify which options and fulfillment methods the client wants.",
        ["https://cakes.bristolfarms.com/create-cakes",
         "https://potlasbakery.com/custom-cake-order/"],
    ),
    "library book lending and sales": (
        "Public library examples have searchable catalogues, availability, membership accounts, "
        "holds, loan due dates and renewals. Ask which lending functions apply; "
        "a separate purchase flow may be needed when sales are requested.",
        ["https://library.lacounty.gov/getting-started-using-the-online-catalog/",
         "https://alexlibraryva.org/borrow-hold-renew-return"],
    ),
}


def reference_patterns(category: str) -> dict | None:
    """Previously checked public examples for use when live search is unavailable."""
    example = _EXAMPLES.get(category)
    if example is None:
        return None
    summary, sources = example
    return {"status": "reference_examples", "summary": summary, "sources": sources}
