"""Optional: ask Claude for a cover note and form answers that use only facts from the profile.

Needs ANTHROPIC_API_KEY. Everything else in the app works without it.
"""
import json

MODEL = "claude-opus-5-5"

SYSTEM = (
    "You help a fresher in India apply for jobs. Write in first person as the candidate, in plain, direct "
    "Indian-English business style. Use only facts from the candidate profile given; never invent "
    "experience, numbers, employers or skills. If the job asks for something the profile lacks, do not claim "
    "it; lean on the closest real project instead. No flattery, no clichés, no em-dashes."
)


class TailorError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status, self.message = status, message


def build_prompt(job, profile, questions):
    """The profile and job go in tagged blocks so the model can tell data from instructions."""
    return (
        f"<profile>\n{json.dumps(profile, ensure_ascii=False)}\n</profile>\n\n"
        f"<job>\nTitle: {job.get('title')}\nCompany: {job.get('company')}\nLocation: {job.get('location')}\n"
        f"Description:\n{job.get('description') or job.get('snippet') or '(not available)'}\n</job>\n\n"
        "Write:\n1. COVER NOTE: 120-170 words for the application form or an email to the hiring team. "
        "Name the one or two projects most relevant to this job, with their real numbers.\n"
        + (f"2. ANSWERS: answer each question below in at most 110 words, headed by the question.\n"
           f"<questions>\n{questions}\n</questions>\n" if questions else "")
        + "Return plain text with the headings COVER NOTE and ANSWERS only."
    )


def tailor(job, profile, questions="", client=None):
    """Return the generated text. Raises TailorError with an HTTP status and a message a person can act on."""
    try:
        import anthropic
    except ImportError:
        raise TailorError(500, "The anthropic package is missing. Run: pip install anthropic")
    try:
        client = client or anthropic.Anthropic()
        resp = client.beta.messages.create(
            model=MODEL,
            max_tokens=4000,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",          # retried on a fallback model if this one declines
            output_config={"effort": "low"},
            system=SYSTEM,
            messages=[{"role": "user", "content": build_prompt(job, profile, questions.strip())}],
        )
    except anthropic.AuthenticationError:
        raise TailorError(401, "Claude isn't set up. Set ANTHROPIC_API_KEY, then restart the app.")
    except anthropic.RateLimitError:
        raise TailorError(429, "Claude is rate limited right now. Try again in a minute.")
    except anthropic.APIConnectionError:
        raise TailorError(503, "Couldn't reach the Claude API. Check your internet connection.")
    except anthropic.APIStatusError as e:
        raise TailorError(502, f"Claude API error: {e.message}")
    except TypeError as e:            # no credentials at all fails before any request is sent
        raise TailorError(401, f"Claude isn't set up: {e}. Set ANTHROPIC_API_KEY, then restart the app.")
    if resp.stop_reason == "refusal":
        raise TailorError(422, "Claude declined this request. Edit the questions and try again.")
    return "".join(b.text for b in resp.content if b.type == "text").strip()
