from pathlib import Path

from nl2cnl.prompts import IN_CONTEXT_SYSTEM_PROMPT
from nl2cnl.strategies.base import SystemPromptStrategy


# TODO: THIS SHOULD USE THE GRAMMAR GRAPH REPRESENTATION, AND A NEW BASELINE JUST
# PUTS THE RAW FILE. REMEMBER!!!
class InContextStrategy(SystemPromptStrategy):
    """This strategy simply copy and pastes the content of the grammar specifications and examples
    directly into the system prompt, without processing any of them.
    As such, once both are provided the system prompt remains the same no matter what the user prompt is.
    """

    def _load_specification(self, specification_path):
        super()._load_specification(specification_path)

    def _load_examples(self, examples_path):
        super()._load_examples(examples_path)

    def setup(self, specification_path: Path, examples_path: Path | None) -> None:
        super().setup(specification_path, examples_path)

    def get_system_prompt(self, user_prompt: str) -> str:
        # user_prompt is unused
        return IN_CONTEXT_SYSTEM_PROMPT.format(
            examples=self._format_examples(self.examples),
            specification=self.specification,
        )
