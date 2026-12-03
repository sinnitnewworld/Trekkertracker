"""All tables. Importing this module registers every model on Base.metadata."""
from . import operations, people, platform, site_config  # noqa: F401
from .base import SCHEMAS, Base

__all__ = ["Base", "SCHEMAS"]

from ..sync import capture as _capture  # noqa: E402,F401  (registers the outbox hook, T-SYNC-1)
