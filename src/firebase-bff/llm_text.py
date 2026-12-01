"""Staff-facing copy: Vertex chooses wording; the BFF supplies every factual value.

Gemini writes a short bio with typed placeholders, or selects phrasing for model estimates.
The service validates supported clauses and expands placeholders locally. No animal data
or raw staff notes are transmitted to the provider.
"""
from __future__ import annotations

import json
import logging
import math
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


def _plan(settings, menu):
    options = {f"{group}_{i}": phrase for group, variants in menu.items() for i, phrase in enumerate(variants)}
    brief = ("As a shelter staff writer, compose a clear explanation. Lead with the most useful estimate, "
             "include missing-data facts, and put the interpretation or uncertainty last. "
             "Use one variant from every group. Return the chosen option IDs in order.")
    schema = {"type": "OBJECT", "properties": {"sentences": {"type": "ARRAY", "items":
              {"type": "STRING", "enum": list(options)}}}, "required": ["sentences"]}
    plan = _structured(settings, brief + "\n" + json.dumps(options, ensure_ascii=True), schema)
    if not isinstance(plan, dict) or set(plan) != {"sentences"}:
        raise ValueError("invalid plan")
    ids = plan["sentences"]
    if (not isinstance(ids, list) or len(ids) != len(menu)
            or any(not isinstance(k, str) or k not in options for k in ids)
            or {k.rsplit("_", 1)[0] for k in ids} != set(menu)):
        raise ValueError("incomplete or unsupported plan")
    return [options[k] for k in ids]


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
    "Use only periods or exclamation marks to finish sentences; write one paragraph."
)


def _bio(settings, fields):
    prompt = _BIO_STYLE + " Available placeholders: " + ", ".join("{" + k + "}" for k in fields)
    out = _structured(settings, prompt, {"type": "OBJECT", "properties": {"draft": {"type": "STRING"}},
                                         "required": ["draft"]})
    if not isinstance(out, dict) or set(out) != {"draft"} or not isinstance(out["draft"], str):
        raise ValueError("invalid bio")
    text = out["draft"].strip()
    if not 1 <= len(text) <= 640 or not re.fullmatch(r"[^\r\n]+[.!]", text):
        raise ValueError("invalid bio length or format")
    parts = re.split(r"[.!] +", text[:-1])
    slots = _SLOT.findall(text)
    if sorted(slots) != sorted(fields) or not _BIO_RULES[0].fullmatch(parts[0]):
        raise ValueError("invalid or missing fact slots")
    if not all(any(rule.fullmatch(part) for rule in _BIO_RULES) for part in parts):
        raise ValueError("unsupported claim or clause")
    return text.format_map(fields)


def _compose(task, menu, fields):
    settings = _settings()
    if settings:
        try:
            if task == "bio":
                return _bio(settings, fields), "llm"
            phrases = _plan(settings, menu)
            return " ".join(p.format_map(fields) for p in phrases), "llm"
        except Exception as exc:  # boundary: credentials, transport, provider response and schema
            # Never log external error text, credentials, notes or records.
            LOG.warning("FurCast text generation used fallback (task=%s error=%s)", task, type(exc).__name__)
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
    text, source = _compose("bio", menu, fields)
    return {"description": text, "source": source}


def _day(n):
    return isinstance(n, (int, float)) and not isinstance(n, bool) and 0 <= n <= 1e7 and n == int(n)


def _days(value):
    return f"{int(value)} {'day' if value == 1 else 'days'}"


def _available(p, current):
    return p.get("status") == "ok" and _day(current) and current <= 60 and _day(p.get("daysInShelter")) and p["daysInShelter"] == current


def _missing(key, p, animal):
    label = "adoption probability" if key == "adoption" else "remaining-stay estimate"
    if animal.get("exitDate") or animal.get("status") == "exited" or p.get("reason") == "animal_exited":
        return (f"There is no current {label} because this animal has left the shelter.",)
    if p.get("status") == "outside_model_window" or (_day(animal.get("daysInShelter")) and animal["daysInShelter"] > 60):
        return (f"The {label} is outside the model’s supported shelter-day range.",)
    if p.get("status") == "model_error":
        return (f"No current {label} is available because the model update failed.",)
    return (f"No current {label} is available.",)


def explain_predictions(animal: dict) -> dict:
    predictions = animal.get("predictions") or {}
    a, r = predictions.get("adoption30d") or {}, predictions.get("remainingStay") or {}
    current = animal.get("daysInShelter")
    in_care = animal.get("status") != "exited" and not animal.get("exitDate")
    p = a.get("pAdoptNext30")
    menu: Menu = {}
    fields = {}
    valid_a = (in_care and _available(a, current) and a.get("horizonDays") == 30 and
               isinstance(p, (int, float)) and not isinstance(p, bool) and 0 <= p <= 1)
    if valid_a:
        percent = "<1%" if 0 < p < 0.005 else ">99%" if 0.995 < p < 1 else f"{math.floor(p * 100 + 0.5)}%"
        fields.update(p=percent, day=int(current))
        menu["adoption"] = (
            "Given the animal is still in care on shelter day {day}, its estimated chance of adoption in the next 30 days is {p}.",
            "For this animal still in the shelter on day {day}, the model estimates a {p} chance of adoption over the following 30 days.")
    else:
        menu["adoption"] = _missing("adoption", a, animal)
    valid_r = in_care and _available(r, current) and r.get("endpoint") == "any_exit" and r.get("statistic") == "median"
    est, bound = r.get("estimatedDays"), r.get("lowerBoundDays")
    if valid_r and r.get("exceedsPredictionWindow") is True and est is None and _day(bound) and bound == 90 - current:
        fields["bound"] = _days(bound)
        menu["stay"] = ("The model gives only a lower bound for the median remaining stay: at least {bound} until exit by any route.",
                        "For departure by any route, the median remaining stay extends beyond the prediction window: at least {bound}.")
    elif valid_r and r.get("exceedsPredictionWindow") is False and _day(est) and est <= 90 - current and bound is None:
        fields["stay"] = _days(est)
        menu["stay"] = ("The estimated median remaining stay is {stay} until the animal leaves by any route, including adoption or transfer.",
                        "Counting departures by any route, such as adoption or transfer, the model estimates a median of {stay} remaining.")
    else:
        valid_r = False
        menu["stay"] = _missing("stay", r, animal)
    if not valid_a and not valid_r:
        # No numbers to interpret: do not contact the provider or label this AI-generated.
        return {"explanation": " ".join(v[0] for v in menu.values()), "source": "template"}
    menu["limits"] = ("Individual outcomes can differ; this is not a promised adoption date.",
                      "These estimates do not guarantee an individual animal’s outcome or adoption date.")
    text, source = _compose("explain", menu, fields)
    return {"explanation": text, "source": source}
