"""The app's logger: one line per event, to stdout."""

import logging
import sys


def setup_logging() -> logging.Logger:
    """Create the `attic` logger with a timestamped stdout handler (once).

    Returns:
        logging.Logger: The configured logger.
    """
    log = logging.getLogger("attic")
    log.setLevel(logging.INFO)
    if not log.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"))
        log.addHandler(handler)
    return log


logger = setup_logging()
"""Shared logger; import it rather than calling `logging.getLogger`."""
