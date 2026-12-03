"""Builds the system prompt sent to the LLM.

There is a single strategy, whose parts are switched on and off by StrategyOptions
(spec_mode, example_mode), so that the contribution of each part can be measured.
"""
from nl2cnl.strategies.base import (
    ExampleMode,
    SpecMode,
    StrategyOptions,
    SystemPromptStrategy,
)

__all__ = ["ExampleMode", "SpecMode", "StrategyOptions", "SystemPromptStrategy"]
