from unittest.mock import patch

import pytest

from aimaster.adapters.sources import Sources
from aimaster.domain.errors import AIMasterError


def test_offline_rules_and_missing_reference(monkeypatch):
    monkeypatch.delenv('AIMASTER_REFERENCE_URL', raising=False)
    sources = Sources()
    assert sources.resolve('srd-5.2.1', 'initiative')['results']
    with pytest.raises(AIMasterError):
        sources.resolve('srd-5.2.1', 'unpublished monster', 'creature')
    with pytest.raises(AIMasterError):
        sources.resolve('srd-5.1', 'initiative')


def test_mcp_source_is_not_an_arbitrary_url(monkeypatch):
    monkeypatch.setenv('AIMASTER_REFERENCE_URL', 'https://other.invalid/')
    with patch('aimaster.adapters.sources.build_opener') as opener:
        with pytest.raises(AIMasterError):
            Sources().resolve('srd-5.2.1', 'unpublished monster', 'creature')
        opener.assert_not_called()
