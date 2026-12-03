from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from nl2cnl.grammar_graph import build_grammar_graph, render_grammar_graph
from nl2cnl.loaders import load_examples, load_text, load_yaml

import networkx as nx

type Example = dict[str, str]  # {"nl_input": "...", "cnl_output": "..."}

class UnexpectedMode(Exception):
    pass

class GrammarMode(Enum):
    NONE = 0 # No grammar specification given
    RAW = 1 # Raw .yaml file
    FORMATTED = 2 # EBNF with Lark operators
    FORMATTED_SUBGRAPH = 3 # Subgraph of grammar, formatted
    
class ExampleMode(Enum):
    NONE = 0 # No example given
    ALL = 1 # All example
    RAG = 2 # Top-K examples

@dataclass(frozen=True, slots=True)
class StrategyOptions:
    """Settings shared by all strategies. Each strategy reads only the ones it needs."""
    top_k: int = 10  # Number of examples retrieved by "example", if example_mode = RAG
    grammar_mode: GrammarMode = GrammarMode.NONE
    example_mode: ExampleMode = ExampleMode.NONE


class SystemPromptStrategy:
    def __init__(self, options: StrategyOptions):
        self.options = options
        self.specification = ""
        self.grammar_graph = nx.DiGraph()
        self.examples: list[Example] = []
        
            
    def _load_specification(self, specification_path: Path) -> None:
        if self.options.grammar_mode is GrammarMode.NONE:
            return
        
        if self.options.grammar_mode is GrammarMode.RAW:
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
