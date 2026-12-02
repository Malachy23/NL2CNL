from pathlib import Path

from nl2cnl.embedder import create_embedding, get_top_k
from nl2cnl.prompts import EXAMPLE_RAG_SYSTEM_PROMPT
from nl2cnl.strategies.base import Example, StrategyOptions, SystemPromptStrategy

EMBEDDING_MODEL = "paraphrase-multilingual-MiniLM-L12-v2"


class ExampleRAGStrategy(SystemPromptStrategy):
    """This strategy leaves the grammar specification untouched, but produces an embedding of the provided examples
    that are then compared to the user prompt in order to retrieve the top_k most relevant ones to augment the system prompt.
    Providing examples is mandatory to use this strategy.
    """

    def __init__(self, options: StrategyOptions):
        super().__init__(options)

    def _load_specification(self, specification_path):
        super()._load_specification(specification_path)

    def _load_examples(self, examples_path):
        super()._load_examples(examples_path)

        self.example_embedding = create_embedding([example["nl_input"] for example in self.examples])

    def setup(self, specification_path: Path, examples_path: Path | None) -> None:
        super().setup(specification_path, examples_path)

    def get_system_prompt(self, user_prompt: str) -> str:
        chosen_examples: list[Example] = []

        if self.examples:
            best_idx = get_top_k(
                self.example_embedding,
                create_embedding([user_prompt])[0],
                self.options.top_k
            )
            
            chosen_examples = [self.examples[idx] for idx in best_idx]

        return EXAMPLE_RAG_SYSTEM_PROMPT.format(
            specification=self.specification,
            examples=self._format_examples(chosen_examples),
        )
