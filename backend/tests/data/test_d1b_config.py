import pytest
from pydantic import ValidationError

from hyperion.config import Settings


def test_explicit_zero_is_invalid_but_missing_cli_account_is_optional(monkeypatch):
    monkeypatch.delenv("STEAM_ID", raising=False)
    assert Settings(_env_file=None).steam_id is None
    with pytest.raises(ValidationError):
        Settings(_env_file=None, steam_id=0)
