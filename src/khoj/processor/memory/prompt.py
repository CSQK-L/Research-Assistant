"""Explicit list-compatible transport for bounded topic-memory prompt data.

The list is deliberately empty: consumers cannot iterate ORM raw accidentally.
All current tool paths forward the same object to the shared prompt builder.
Legacy receives an ordinary list, preserving its original behavior.
"""

from .contracts import MemoryContext


class MemoryPrompt(list):
    def __init__(self, context: MemoryContext):
        super().__init__()
        self.context = context
