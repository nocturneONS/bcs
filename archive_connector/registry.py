import json
from pathlib import Path


DEFAULT_REGISTRY_CANDIDATES = (
    Path(__file__).resolve().parents[1] / "config" / "source_registry.json",
    Path(__file__).resolve().parent / "data" / "source_registry.json",
    Path.cwd() / "config" / "source_registry.json",
)


def _default_registry_path() -> Path:
    return next(
        (candidate for candidate in DEFAULT_REGISTRY_CANDIDATES if candidate.is_file()),
        DEFAULT_REGISTRY_CANDIDATES[0],
    )


def load_source_registry(path: str | Path | None = None) -> dict:
    registry_path = Path(path) if path else _default_registry_path()
    try:
        payload = json.loads(registry_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Cannot read source registry at {registry_path}: {exc}") from exc
    if payload.get("registry_version") != 1 or not isinstance(payload.get("providers"), dict):
        raise ValueError("Unsupported or invalid source registry structure.")
    return payload


def provider_policy(provider: str, registry: dict | None = None) -> dict:
    active_registry = registry or load_source_registry()
    key = str(provider or "UNKNOWN").strip().upper() or "UNKNOWN"
    return active_registry["providers"].get(
        key,
        {
            "source_id": "unregistered_provider",
            "name": "Unregistered or missing source provider",
            "rights_status": "unknown",
            "commercial_publication_allowed": False,
            "commercial_derived_statistics_allowed": False,
            "notes": "Provider is not recorded in the source registry.",
        },
    )


def commercial_provider_approved(provider: str, registry: dict | None = None) -> bool:
    policy = provider_policy(provider, registry)
    return (
        policy.get("rights_status") == "approved"
        and policy.get("commercial_publication_allowed") is True
        and policy.get("commercial_derived_statistics_allowed") is True
    )
