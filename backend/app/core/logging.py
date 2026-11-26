"""Logging setup with a defensive redaction filter.

The application never logs request bodies. This filter is a second line of defence that
masks any run of 8 digits (the Tunisian CIN format) if one ever reaches a log record.
"""
import logging
import re

_CIN_LIKE = re.compile(r"(?<!\d)\d{8}(?!\d)")


class RedactSensitiveFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        try:
            msg = record.getMessage()
        except Exception:
            return True
        redacted = _CIN_LIKE.sub("[REDACTED]", msg)
        if redacted != msg:
            record.msg = redacted
            record.args = ()
        return True


def configure_logging() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    flt = RedactSensitiveFilter()
    for name in ("", "app", "uvicorn", "uvicorn.access", "uvicorn.error"):
        logging.getLogger(name).addFilter(flt)
    for h in logging.getLogger().handlers:
        h.addFilter(flt)
