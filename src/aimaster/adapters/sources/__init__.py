"""Local-first reference provider with an optional isolated worker."""
import json
import os
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

from aimaster.domain.errors import AIMasterError
from aimaster.domain.rules import RulesCatalog


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise AIMasterError('reference_unavailable', 'Reference redirects are forbidden')


class Sources:
    def __init__(self, catalog=None):
        self.catalog = catalog or RulesCatalog()

    def resolve(self, version, query, kind='rule', accept_older=False):
        endpoint = os.environ.get('AIMASTER_REFERENCE_URL')
        if endpoint != 'http://reference:8765':
            if kind == 'rule':
                return self.catalog.lookup(version, query, kind)
            raise AIMasterError('reference_unavailable', 'Enable the DnD.su reference worker for catalogue data')
        params = urlencode({'version': version, 'query': query, 'kind': kind, 'accept_older': int(accept_older)})
        try:
            with build_opener(_NoRedirect()).open(Request(endpoint + '/resolve?' + params), timeout=12) as response:
                if response.headers.get_content_type() != 'application/json':
                    raise ValueError('content type')
                raw = response.read(256 * 1024 + 1)
                if len(raw) > 256 * 1024:
                    raise ValueError('size')
                data = json.loads(raw)
                if (not isinstance(data, dict) or data.get('version') != version or data.get('edition') != '2024'
                        or data.get('source_version') != 'dndsu-2024'
                        or data.get('provider') != 'DnD.su' or data.get('origin') != 'community'
                        or data.get('license') != 'not-asserted' or data.get('requires_edition_review') is not False
                        or not isinstance(data.get('results'), list) or not data['results']):
                    raise ValueError('schema')
                return data
        except HTTPError as exc:
            if exc.code == 400:
                try:
                    error = json.loads(exc.read(4096))
                except (ValueError, OSError):
                    error = {}
                if isinstance(error, dict) and error.get('error') in ('reference_version_mismatch', 'reference_unavailable', 'invalid_input'):
                    raise AIMasterError(error['error'], error.get('message', 'DnD.su lookup failed')) from exc
            raise AIMasterError('reference_unavailable', 'Reference worker unavailable') from exc
        except (URLError, TimeoutError, OSError, ValueError, UnicodeDecodeError) as exc:
            raise AIMasterError('reference_unavailable', 'Reference worker unavailable or returned invalid data') from exc
