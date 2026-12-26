"""Small standard-library HTTP transport, replaceable in tests."""

import json
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from ..errors import ProviderError


class UrlLibTransport:
    def request(self, method, url, headers=None, body=None, timeout=60):
        data = None if body is None else json.dumps(body).encode("utf-8")
        request = Request(url, data=data, headers=headers or {}, method=method)
        try:
            with urlopen(request, timeout=timeout) as response:
                return response.read()
        except HTTPError as exc:
            detail = exc.read(4096).decode("utf-8", "replace")
            raise ProviderError("Provider HTTP %s: %s" % (exc.code, detail[:1000])) from exc
        except URLError as exc:
            raise ProviderError("Provider request failed: %s" % exc.reason) from exc
