import json
import os
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

LOCAL_GEMMA_PORT = 8090
LOCAL_GEMMA_URL = f"http://127.0.0.1:{LOCAL_GEMMA_PORT}/v1/chat/completions"


class ProviderError(Exception):
    """The configured provider could not return a usable reply."""


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class ModelClient:
    def __init__(self, env=None, transport=None, sleep=time.sleep, timeout=30):
        self.env = os.environ if env is None else env
        self.provider = self.env.get("QA_MODEL_PROVIDER", "gemma").strip().lower()
        self.transport = transport or build_opener(NoRedirect()).open
        self.sleep = sleep
        self.timeout = timeout

    def _request(self, prompt):
        headers = {"Content-Type": "application/json"}
        body = {"messages": [{"role": "user", "content": prompt}]}
        if self.provider == "gemma":
            url = self.env.get("GEMMA_CHAT_URL", LOCAL_GEMMA_URL).strip()
            try:
                endpoint = urlsplit(url)
                valid = (
                    (endpoint.scheme == "https" and endpoint.hostname or
                     endpoint.scheme == "http" and endpoint.hostname in {"localhost", "127.0.0.1", "::1"})
                    and endpoint.username is None and endpoint.password is None
                    and endpoint.path == "/v1/chat/completions"
                    and not endpoint.query and not endpoint.fragment
                    and not any(character.isspace() for character in url)
                )
            except ValueError:
                valid = False
            if not valid:
                raise ProviderError("Set GEMMA_CHAT_URL to an HTTPS chat endpoint or a loopback HTTP chat endpoint.")
        elif self.provider == "openai":
            url = "https://api.openai.com/v1/chat/completions"
            key = self.env.get("OPENAI_API_KEY", "").strip()
            model = self.env.get("OPENAI_MODEL", "").strip()
            if not key or not model or any(character.isspace() for character in key):
                raise ProviderError("Set OPENAI_API_KEY and OPENAI_MODEL for the OpenAI provider.")
            headers["Authorization"] = f"Bearer {key}"
            body["model"] = model
        else:
            raise ProviderError("Set QA_MODEL_PROVIDER to gemma or openai.")
        return Request(url, data=json.dumps(body).encode(), headers=headers, method="POST")

    def complete(self, prompt):
        request = self._request(prompt)
        deadline = time.monotonic() + self.timeout
        for attempt in range(3):
            try:
                with self.transport(request, timeout=max(0.01, deadline - time.monotonic())) as response:
                    payload = response.read(256_001)
                if len(payload) > 256_000:
                    raise ProviderError("The model service returned an oversized response.")
                return self._content(payload)
            except HTTPError as error:
                status = error.code
                retry_after = error.headers.get("Retry-After") if error.headers else None
                ngrok_error = error.headers.get("ngrok-error-code") if error.headers else None
                error.close()
                if self.provider == "gemma" and ngrok_error == "ERR_NGROK_3200":
                    raise ProviderError("The developer's Gemma tunnel is offline.") from None
                if status != 429:
                    raise ProviderError(f"The model service returned HTTP {status}.") from None
                delay = max(3 * (2 ** attempt), self._retry_seconds(retry_after))
                if attempt == 2 or time.monotonic() + delay >= deadline:
                    raise ProviderError(f"The model service is rate-limited. Try again in {delay:.0f} seconds.") from None
                self.sleep(delay)
            except (OSError, URLError, ValueError):
                raise ProviderError("The model service is unreachable or timed out. Check the endpoint and tunnel.") from None

    @staticmethod
    def _content(payload):
        try:
            content = json.loads(payload)["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError):
            content = None
        if not isinstance(content, str) or not content.strip():
            raise ProviderError("The model service returned no usable reply.")
        return content.strip()

    @staticmethod
    def _retry_seconds(value):
        if not value:
            return 0
        if value.isdecimal():
            return int(value)
        try:
            after = parsedate_to_datetime(value)
            return max(0, (after - datetime.now(timezone.utc)).total_seconds())
        except (ValueError, TypeError, OverflowError):
            return 0
