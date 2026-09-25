from .base import CRMAdapter, CRMError, Contact
from .sqlite_crm import SQLiteCRM

__all__ = ["CRMAdapter", "CRMError", "Contact", "SQLiteCRM"]
