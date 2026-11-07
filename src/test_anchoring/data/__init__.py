"""Data contracts; importing this package never executes stored implementations."""

from .contracts import DataTask, load_task, validate_disjoint

__all__ = ["DataTask", "load_task", "validate_disjoint"]
