from pathlib import Path

import networkx as nx
import re

from nl2cnl.loaders import load_yaml
from nl2cnl.strategies.base import SystemPromptStrategy


class UnexpectedFormatError(Exception):
    pass


class SubgrammarRAGStrategy(SystemPromptStrategy):
    def __init__(self, options):
        super().__init__(options)
        self._grammar_graph = nx.DiGraph()
        self._connections: list[tuple] = []

    def _create_connections(self, node: str):
        """Here we process syntax[i] to create the connections based on words not wrapped in "".
        We first find each subnode that appears in at least one of the syntaxes of 'node', and then create the connections.
        """
        subnodes: set[str] = set()

        # We process each syntax to search for words outside "" quotes, which represent subnodes
        for syn in self._grammar_graph[node]["syntax"]:
            # Removes constants between ""
            no_constants = re.sub(r'"(?:\\.|[^"\\])*"', ' ', syn)
            # Extracts names of remained words, ignoring (, ), |, ? and \n
            subs = re.findall(r'\b[a-zA-Z_]\w*\b', no_constants)

            subnodes.update(subs)

        self._grammar_graph.add_edges_from((node, sub) for sub in subnodes)

    # TODO: Change this ugly name
    def _create_node_and_subnodes(self, name: str, subnodes: list[dict[str, str]]) -> None:
        # subnodes = [{'name': ..., 'syntax': ...}, ...]
        syn = []

        # Creates a node for each subnode
        for n in subnodes:
            sub_name = n["name"]
            sub_syn = n["syntax"]
            
            syn.append(sub_name)

            self._create_node(sub_name, sub_syn)

        # Creates the node with syntax consisting of only the names of the sub_nodes
        self._create_node(name, syn)


    def _create_node(self, name: str, syntax: str | list[str]) -> None:
        # Wraps syntax in a list in passed as plain str
        syn = [syntax] if isinstance(syntax, str) else syntax
        
        self._grammar_graph.add_node(name, syntax=syn)

    def _load_specification(self, specification_path: Path) -> None:
        spec_data = load_yaml(specification_path)

        # Phase 1, create all nodes
        for construct in spec_data:
            c_data = spec_data[construct]

            if isinstance(c_data, list[dict[str, str]]):
                self._create_node_and_subnodes(construct, c_data)
            elif isinstance(c_data, (str, list[str])):
                self._create_node(construct, c_data)
            else:
                raise UnexpectedFormatError("Unexpected format") # TODO: Write this better

        # Phase 2, create all connections between nodes
        for node in list(self._grammar_graph):
            self._create_connections(node)



    def _load_examples(self, examples_path):
        super()._load_examples(examples_path)

    def setup(self, specification_path, examples_path):
        super().setup(specification_path, examples_path)

    def get_system_prompt(self, user_prompt):
        return "ciao"