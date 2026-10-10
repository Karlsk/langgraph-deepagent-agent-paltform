"""Read-only provider facts without importing the legacy LLM service package."""

from sqlmodel import Session, col, select

from app.models.provider import DEFAULT_MODEL_REF, ModelConfig, Provider


def parse_model_ref(reference: str) -> tuple[str, str]:
    """Split a ``provider/model`` reference into its two name segments.

    Args:
        reference: Model reference string.

    Returns:
        Tuple of (provider name, model name).

    Raises:
        ValueError: When the reference lacks exactly one non-empty segment
            on each side of the first slash.
    """
    provider_name, sep, model_name = reference.partition("/")
    if not sep or not provider_name or not model_name:
        raise ValueError(f"invalid model reference '{reference}': expected '<provider>/<model>'")
    return provider_name, model_name


def _load_model_rows(session: Session, reference: str | None) -> tuple[Provider | None, ModelConfig | None]:
    """Shared exact named-row lookup; never enumerate the unrelated catalog."""
    provider_name, model_name = parse_model_ref(reference or DEFAULT_MODEL_REF)
    provider = session.exec(
        select(Provider).where(col(Provider.name) == provider_name, col(Provider.deleted) == False)  # noqa: E712
    ).first()
    model = (
        session.exec(
            select(ModelConfig).where(
                col(ModelConfig.provider_id) == provider.id,
                col(ModelConfig.name) == model_name,
                col(ModelConfig.deleted) == False,  # noqa: E712
            )
        ).first()
        if provider is not None
        else None
    )
    return provider, model


def validate_reference_in_session(session: Session, reference: str) -> tuple[Provider, ModelConfig]:
    """Validate configured availability on the caller session with safe errors."""
    provider, model = _load_model_rows(session, reference)
    if provider is None or model is None or not provider.enabled or not model.enabled:
        raise ValueError("provider reference is unavailable")
    return provider, model
