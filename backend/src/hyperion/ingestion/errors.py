class SteamApiError(Exception):
    """Raised when the Steam API returns an unexpected status, malformed JSON,
    or a response shape that doesn't match the expected contract.
    Messages must never embed raw payloads or the API key (SR4)."""


class IngestionError(Exception):
    """Raised for database or orchestration failures during an ingestion run."""


class ProviderBlocked(SteamApiError):
    """Expected private/denied response; preserve previous successful data."""


class ProviderUnavailable(SteamApiError):
    """No provider request may start without shared budget availability."""
