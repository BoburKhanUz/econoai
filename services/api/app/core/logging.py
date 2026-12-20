"""Logging for the api and the worker: one format, a request id on every line, no secrets in the output.

- Every record carries `request_id` (set per HTTP request by `app.core.request_id`; "-" outside requests).
- httpx/httpcore request logs are silenced: httpx logs full URLs at INFO, and some connectors put
  credentials or contact addresses in the query string (OpenAlex `api_key`, Crossref `mailto`).
- A redaction filter on the root handlers masks such values if they still reach a log line.
"""

import contextvars
import logging
import re

request_id_var: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="-")

LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s [%(request_id)s]: %(message)s"
QUIET_LOGGERS = ("httpx", "httpcore")

_SECRET_PARAM = re.compile(
    r"(?i)\b(api_key|apikey|access_token|token|insttoken|mailto|password|secret)=([^&\s\"'<>]+)"
)
_BEARER = re.compile(r"(?i)\b(bearer\s+)[A-Za-z0-9._~+/=-]{8,}")
_factory_installed = False


def redact(text: str) -> str:
    return _BEARER.sub(r"\1***", _SECRET_PARAM.sub(r"\1=***", text))


class RedactSecretsFilter(logging.Filter):
    """Masks credential-like query parameters and bearer tokens in the formatted message."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = record.getMessage()
        except Exception:  # noqa: BLE001 - a broken format string is logging's problem, not ours
            return True
        cleaned = redact(message)
        if cleaned != message:
            record.msg, record.args = cleaned, None
        return True


def _install_record_factory() -> None:
    """Every record gets `request_id`, so LOG_FORMAT works for records from any logger."""
    global _factory_installed
    if _factory_installed:
        return
    base = logging.getLogRecordFactory()

    def factory(*args, **kwargs) -> logging.LogRecord:
        record = base(*args, **kwargs)
        record.request_id = request_id_var.get()
        return record

    logging.setLogRecordFactory(factory)
    _factory_installed = True


def setup_logging(level: str) -> None:
    _install_record_factory()
    logging.basicConfig(level=level.upper(), format=LOG_FORMAT)
    for name in QUIET_LOGGERS:
        logging.getLogger(name).setLevel(logging.WARNING)
    for handler in logging.getLogger().handlers:
        if not any(isinstance(f, RedactSecretsFilter) for f in handler.filters):
            handler.addFilter(RedactSecretsFilter())
