"""Shared GoF Command Pattern Abstractions (Pure Python — Zero Framework Dependencies)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Generic, TypeVar

TResult = TypeVar("TResult")


class ICommand(ABC, Generic[TResult]):
    """GoF Command Pattern interface encapsulating an executable operation."""

    @abstractmethod
    def execute(self) -> TResult:
        """Execute the encapsulated command and return its result."""


class CommandInvoker:
    """GoF Invoker that dispatches ICommand instances and records execution count."""

    def __init__(self) -> None:
        self._executed_count: int = 0

    @property
    def executed_count(self) -> int:
        return self._executed_count

    def dispatch(self, command: ICommand[TResult]) -> TResult:
        """Execute a command uniformly through the ICommand contract."""
        self._executed_count += 1
        return command.execute()
