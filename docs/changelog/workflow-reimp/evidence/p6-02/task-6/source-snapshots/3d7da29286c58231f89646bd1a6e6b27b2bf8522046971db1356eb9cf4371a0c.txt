"""Pure credential rules shared by host audit display projections."""

import re

from app.workflow.logging_conf import SECRET_KEY_PATTERNS

_REDACTED = "***REDACTED***"
_SECRET_KEY_RE = re.compile("|".join(re.escape(part) for part in SECRET_KEY_PATTERNS), re.IGNORECASE)
_SECRET_TEXT_RE = re.compile(
    r'(?P<key>["\']?(?:api_key|apikey|token|secret|password|authorization|cookie)["\']?\s*[:=]\s*)'
    r'(?P<value>"[^"]*"|\'[^\']*\'|(?:Basic|Bearer)\s+\S+|\S+)',
    re.IGNORECASE,
)


def _mask_text(value: str) -> str:
    """Mask credential assignments in free text as well as JSON fragments."""
    return _SECRET_TEXT_RE.sub(r"\g<key>***", value)
