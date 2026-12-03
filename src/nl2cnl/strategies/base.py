from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from nl2cnl.grammar_graph import build_grammar_graph, render_grammar_graph
from nl2cnl.loaders import load_examples, load_text, load_yaml

import networkx as nx

type Example = dict[str, str]  # {"nl_input": "...", "cnl_output": "..."}

class UnexpectedMode(Exception):
    pass

class SpecMode(StrEnum):
    NONE = "none"            # No grammar specification
    RAW = "raw"              # .yaml file as is
    FORMATTED = "formatted"  # EBNF with Lark operators
    SUBGRAPH = "subgraph"    # Only the relevant part of the grammar, formatted

class ExampleMode(StrEnum):
    NONE = "none"  # No examples
    ALL = "all"    # Every example
    RAG = "rag"    # Top-k most similar examples

@dataclass(frozen=True, slots=True)
class StrategyOptions:
    spec_mode: SpecMode = SpecMode.RAW
    example_mode: ExampleMode = ExampleMode.NONE
    top_k: int = 10  # Used only when example_mode is RAG

    @property
    def label(self) -> str:
        """Readable summary of the options, e.g. "spec: formatted, examples: rag (k=10)"."""
        examples = f"rag (k={self.top_k})" if self.example_mode is ExampleMode.RAG else self.example_mode
        return f"spec: {self.spec_mode}, examples: {examples}"


class SystemPromptStrategy:
    def __init__(self, options: StrategyOptions):
        self.options = options
        self.specification = ""
        self.grammar_graph = nx.DiGraph()
        self.examples: list[Example] = []
        
            
    def _load_specification(self, specification_path: Path) -> None:
        if self.options.spec_mode is SpecMode.NONE:
            return
        
        if self.options.spec_mode is SpecMode.RAW:
            self.specification = load_text(specification_path)
            return
        
        # FORMATTED outputs
        spec = load_yaml(specification_path)
        self.grammar_graph = build_grammar_graph(spec)

        
    def _load_examples(self, examples_path: Path) -> None:
        self.examples = load_examples(examples_path)
        
        if self.options.example_mode is ExampleMode.RAG:
            # Lazy loading for performance reasons
            from nl2cnl.embedder import create_embedding
            
            self.example_embedding = create_embedding([example["nl_input"] for example in self.examples])


    def setup(self, specification_path: Path | None = None, examples_path: Path | None = None) -> None:
        """Gives the strategy the grammar specification and the examples (already loaded).
        Must be called before get_system_prompt().
        """
        self._load_specification(specification_path)
        if examples_path is not None:
            self._load_examples(examples_path)
            

    def get_system_prompt(self, user_prompt: str) -> str:
        """Returns the system prompt. Some strategies use user_prompt to adapt it."""
        return ""

    def _format_examples(self, examples: list[Example]) -> str:
        """Converts examples into a printable block of the type
            Input: example[nl_input]
            Output: example[cnl_output]
            Constructs used: example[construct]
        The order is reversed, so the most relevant example ends up closest to the user prompt.
        """
        if not examples:
            return ""

        blocks = [ # \nConstructs used: {ex['construct']}
            f"Input: {ex['nl_input']}\nConstructs used: {ex['construct']}\nOutput: {ex['cnl_output']}"
            for ex in reversed(examples)
        ]
        return "EXAMPLES:\n\n" + "\n\n".join(blocks) + "\n"
