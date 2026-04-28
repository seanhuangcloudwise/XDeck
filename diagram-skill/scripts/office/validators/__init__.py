"""Validation modules for Office document processing.

Source: anthropics/skills/pptx (adapted - DOCX modules stubbed)
"""

from .base import BaseSchemaValidator
from .pptx import PPTXSchemaValidator

# DOCX-specific validators are stubbed since we only need PPTX
class DOCXSchemaValidator:
    """Stub for DOCX validation - not used in PPTX workflow."""
    def __init__(self, *args, **kwargs): pass
    def validate(self): return True
    def repair(self): return 0

class RedliningValidator:
    """Stub for redlining validation - not used in PPTX workflow."""
    def __init__(self, *args, **kwargs): pass
    def validate(self): return True
    def repair(self): return 0

__all__ = [
    "BaseSchemaValidator",
    "DOCXSchemaValidator",
    "PPTXSchemaValidator",
    "RedliningValidator",
]
