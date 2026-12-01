"""Staff-facing copy: Vertex chooses wording; the BFF supplies every factual value.

Gemini writes a short bio with typed placeholders.
The service validates supported clauses and expands placeholders locally. No animal data
or raw staff notes are transmitted to the provider.
"""
from __future__ import annotations

import json
import logging
import os
import re
import unicodedata

LOG = logging.getLogger(__name__)
# Each group is a required fact; a tuple contains its interchangeable phrasings.
# Placeholders are expanded on the server only, never inside the model.
Menu = dict[str, tuple[str, ...]]


def _settings():
    if os.getenv("FURCAST_LLM_ENABLED", "").strip().lower() not in {"true", "1", "yes"}:
        return None
    project = (os.getenv("FURCAST_LLM_PROJECT") or os.getenv("GOOGLE_CLOUD_PROJECT") or "").strip()
    region = os.getenv("FURCAST_LLM_LOCATION", "global").strip()
    model = os.getenv("FURCAST_LLM_MODEL", "").strip()
    if not (re.fullmatch(r"[a-z0-9][a-z0-9-]{0,62}", project)
            and re.fullmatch(r"[a-z][a-z0-9-]{0,40}", region)
            and re.fullmatch(r"gemini-[a-zA-Z0-9._-]{1,80}", model)):
        LOG.warning("FurCast text generation has incomplete or invalid server configuration")
        return None
    return project, region, model


def _provider_result(url, payload):
    # google-auth and requests ship in the existing locked Firebase Admin environment.
    # Import lazily so disabled installations and offline tests need no Google setup.
    import google.auth
    import requests
    from google.auth.transport.requests import AuthorizedSession, Request

    # Bound token discovery/refresh separately from generateContent.
    with requests.Session() as auth_session:
        request = Request(session=auth_session)
        def bounded_auth_request(*args, **kwargs):
            kwargs["timeout"] = 4
            return request(*args, **kwargs)
        credentials, _ = google.auth.default(
            scopes=["https://www.googleapis.com/auth/cloud-platform"], request=bounded_auth_request
        )
        with AuthorizedSession(credentials, auth_request=bounded_auth_request, max_refresh_attempts=0) as client:
            response = client.post(url, json=payload, timeout=(3, 10), max_allowed_time=16, allow_redirects=False)
            if response.status_code != 200:
                raise ValueError("Vertex request did not succeed")
            return response.json()


def _structured(settings, prompt, schema):
    project, region, model = settings
    host = "aiplatform.googleapis.com" if region == "global" else f"{region}-aiplatform.googleapis.com"
    url = f"https://{host}/v1/projects/{project}/locations/{region}/publishers/google/models/{model}:generateContent"
    payload = {"contents": [{"role": "user", "parts": [{"text": prompt}]}],
               "generationConfig": {"temperature": 0.45, "maxOutputTokens": 2048,
                                    "responseMimeType": "application/json", "responseSchema": schema}}
    data = _provider_result(url, payload)
    candidate = data["candidates"][0]
    if candidate.get("finishReason") != "STOP":
        raise ValueError("incomplete or blocked output")
    raw = "".join(p["text"] for p in candidate["content"]["parts"] if not p.get("thought") and "text" in p)
    return json.loads(raw)


# Each of these grammars entails only the indicated staff-confirmed facts.
# Combining slots, chosen subjects, transitions, phrasing and clause order are up to
# Gemini. The BFF validates the finished paragraph, not a model assertion of safety.
_BIO_RULES = [
    r"(?:Meet|Get to know|Say hello to|Introducing) {name}(?:, {kind})?(?: with (?:a |an )?{color} coat)?",
    r"(?:This is|This pet is|Our shelter profile describes this pet as) {kind}(?: with (?:a |an )?{color} coat)?",
    r"(?:The shelter|The intake profile|The staff profile|The shelter team|Staff) (?:lists?|records?|notes?|describes?) (?:the |this pet['’]s )?breed as {breed}",
    r"(?:Breed|Recorded breed|Breed on file): {breed}",
    r"(?:This pet has|Look for) (?:a |an )?{color} coat",
    r"(?:The shelter|The staff profile|Staff) (?:lists?|records?|notes?) (?:the )?coat color as {color}",
    r"(?:Coat color|Recorded coat color): {color}",
    r"(?:According to (?:the )?(?:shelter staff|staff profile), this pet|Staff (?:say|note|report) (?:that )?this pet) (?:does well|is good) with {companions}",
    r"(?:Shelter staff|Staff) (?:have )?marked this pet as good with {companions}",
]
_BIO_RULES = tuple(re.compile(rule, re.IGNORECASE | re.ASCII) for rule in _BIO_RULES)
_SLOT = re.compile(r"{([a-z]+)}")
_BIO_STYLE = (
    "Write a brief, welcoming shelter adoption profile in English. Return JSON containing the actual paragraph in draft. "
    "Keep the placeholders exactly as given; never fill them or introduce claims. Use each available placeholder once. "
    "Start with Meet, Introducing, Say hello to, or Get to know plus {name}. You may combine the greeting with "
    "', {kind}' or ' with a {color} coat' if those slots exist, or use separate sentences. "
    "For the other sentences, choose natural variations on: This pet is {kind}. The shelter lists the breed as {breed}. "
    "Staff note the coat color as {color}. According to shelter staff, this pet does well with {companions}. "
    "An alternative short form for breed or coat is 'Breed on file: {breed}.' or 'Coat color: {color}.'. "
    "{kind} already includes its article (for example 'an adult dog'), so never write 'a' or 'an' before it. "
    "Write each fact as its own sentence instead of joining facts with 'and'. "
    "Use only periods or exclamation marks to finish sentences; write one paragraph."
)


def _bio(settings, fields):
    prompt = _BIO_STYLE + " Available placeholders: " + ", ".join("{" + k + "}" for k in fields)
    out = _structured(settings, prompt, {"type": "OBJECT", "properties": {"draft": {"type": "STRING"}},
                                         "required": ["draft"]})
    if not isinstance(out, dict) or set(out) != {"draft"} or not isinstance(out["draft"], str):
        raise ValueError("invalid bio")
    # {kind} carries its own article; drop a duplicate one ("a {kind}") rather than reject the draft
    text = re.sub(r"\b(?:a|an) (?=\{kind\})", "", out["draft"].strip(), flags=re.IGNORECASE)
    if not 1 <= len(text) <= 640 or not re.fullmatch(r"[^\r\n]+[.!]", text):
        raise ValueError("invalid bio length or format")
    # Clauses joined with "and" are checked one by one; each must still match a rule
    parts = [clause for sentence in re.split(r"[.!] +", text[:-1]) for clause in re.split(r",? and ", sentence)]
    slots = _SLOT.findall(text)
    if sorted(slots) != sorted(fields) or not _BIO_RULES[0].fullmatch(parts[0]):
        raise ValueError("invalid or missing fact slots")
    if not all(any(rule.fullmatch(part) for rule in _BIO_RULES) for part in parts):
        raise ValueError("unsupported claim or clause")
    return text.format_map(fields)


def _compose(menu, fields):
    settings = _settings()
    if settings:
        try:
            return _bio(settings, fields), "llm"
        except Exception as exc:  # boundary: credentials, transport, provider response and schema
            # Never log external error text, credentials, notes or records.
            LOG.warning("FurCast text generation used fallback (error=%s)", type(exc).__name__)
    return " ".join(variants[0].format_map(fields) for variants in menu.values()), "template"


def _label(value, max_length, max_words):
    """Display labels, not arbitrary notes or prompt material."""
    if not isinstance(value, str):
        return ""
    if any(unicodedata.category(c).startswith("C") for c in value):
        return ""
    value = " ".join(value.split())
    if (not value or len(value) > max_length or len(value.split()) > max_words
            or value.casefold() in {"unknown", "other", "n/a", "not recorded", "unspecified"}
            or not all(c.isalpha() or c.isdecimal() or c in " '-’/." for c in value)
            or not any(c.isalpha() for c in value)):
        return ""
    return value


def draft_description(profile: dict, attributes: dict | None, age_group: str | None = None) -> dict:
    a = attributes or {}
    name = _label(profile.get("name"), 55, 6)
    species = {"Dog": "dog", "Cat": "cat"}.get(a.get("species"))
    breed = _label(a.get("breedAtIntake"), 65, 8)
    color = _label(a.get("colorAtIntake"), 42, 6)
    age = age_group if age_group in ("Puppy", "Kitten", "Young", "Adult", "Senior") else None
    if age in ("Puppy", "Kitten") and species and (age == "Puppy") != (species == "dog"):
        age = None  # do not repeat inconsistent species/age claims
    fields = {"name": name or "this shelter pet"}
    menu: Menu = {"intro": ("Meet {name}!", "Say hello to {name}!")}

    # Separate the life stage (puppy/kitten are nouns) from the optional breed.
    if age in ("Puppy", "Kitten"):
        kind = age.lower()
    else:
        kind = " ".join(x for x in (age and age.lower(), species or ("pet" if age else "")) if x)
    if kind:
        fields["kind"] = ("an " if kind[0] in "aeiou" else "a ") + kind
        menu["stage"] = ("This is {kind}.", "Say hello to {kind} in our care.")
    if breed:
        fields["breed"] = breed + (" mix" if a.get("isMixed") is True and "mix" not in breed.casefold() else "")
        menu["breed"] = ("The intake profile lists the breed as {breed}.", "Staff have recorded the breed as {breed}.")
    if color:
        fields["color"] = color.lower()
        menu["coat"] = ("Coat color: {color}.", "The shelter lists the coat color as {color}.")
    good = [word for key, word in (("goodWithKids", "children"), ("goodWithDogs", "dogs"), ("goodWithCats", "cats"))
            if profile.get(key) == "yes"]
    if good:
        fields["companions"] = " and ".join(good) if len(good) < 3 else ", ".join(good[:-1]) + ", and " + good[-1]
        menu["compatibility"] = ("Staff have marked this pet as good with {companions}.",
                                 "According to the staff profile, this pet does well with {companions}.")
    text, source = _compose(menu, fields)
    return {"description": text, "source": source}

