"""Printer connectors. A new printer family is one module that registers a `PrintConnector`."""

from services.printing.base import CONNECTORS, PrintConnector, PrintQueue, register
from services.printing import epson, star  # noqa: F401 - importing registers them

__all__ = ["CONNECTORS", "PrintConnector", "PrintQueue", "register"]
