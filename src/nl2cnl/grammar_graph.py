import re
from typing import Any

import networkx as nx


class UnexpectedFormatError(Exception):
    pass


class _GrammarGraphBuilder:
    def __init__(self):
        self.graph = nx.DiGraph()
        
    def build_graph(self, specification: dict[str, Any]) -> nx.DiGraph:
        """Add proper description""" # TODO
        # --- PHASE 0
        # Creates terminal nodes (primitives like string and number)
        
        # --- PHASE 1
        # Creates non-terminal nodes
        for name, value in specification.items():
            self._choose_node_type(name, value)
            
        # --- PHASE 2
        # Creates connections between nodes
        
        
        # --- PHASE 3
        # Validates graph
        
        return self.graph
    
    def _choose_node_type(self, name, value):
        """Nodes can either be normal """
        if isinstance(value, list) and value and all(isinstance(x, dict) for x in value):
            self._create_master_node(name, value)
        elif isinstance(value, dict):
            self._create_normal_node(name, value)
        else:
            raise UnexpectedFormatError("Specification doesn't follow expected format.")

    def _create_normal_node(self, name: str, value: dict) -> None:
        if name in self.graph.nodes:
            raise UnexpectedFormatError(f"Construct '{name}' defined more than once.")

        try:
            syntax: str | list[str] = value["syntax"]
        except KeyError:
            raise UnexpectedFormatError(f"Construct {name} has no syntax.")
        
        if isinstance(syntax, str):
            syntax = [syntax]
            
        syntax = [s.strip() for s in syntax]
        
        # CONCATENATION LOGIC
        # Adds a production {name} -> {name} ({concat} {name})*
        # eg. or_relation -> or_relation ("or that" or_relation)*
        if "concat" in value:
            concat = value["concat"]
            syntax.append(f"{name} ({concat} {name})*")
        
        # OPERATOR LOGIC
        # Operators are defined as "{name}_operator", and defined as dictionaries in the .yaml
        # Here we treat them as independent nodes with the keys as their syntax
        #
        # eg. operators: {"at least" : >, ...} -> {name}_operator, with syntax = ["at least", ...]
        if value.get("operators"):
            self.graph.add_node(
                node_for_adding=f"{name}_operator",
                syntax=[f'"{key}"' for key in value["operators"]] # We need the f'"{key}"' part for PHASE 2
            )
        
        attributes: dict[str, Any] = {"syntax" : syntax}
        
        description: str | None = value.get("description")
        if description is not None:
            attributes["description"] = description
        
        self.graph.add_node(node_for_adding=name, **attributes)

    def _create_master_node(self, name: str, nodes: list[dict]) -> None:
        """Master nodes only have alternatives defined in the 'nodes' list.
        Their syntax is thus defined as the names of the subnodes, and subnodes are created one at a time"""
        
        master_syntax: list[str] = []
        
        for node in nodes:
            self._create_normal_node(node["name"], node)
            master_syntax.append(node["name"])
        
        master_value = {
            "syntax" : master_syntax
        }
        self._create_normal_node(name, master_value)

    """
    def _create_connections(self, node: str):
        Here we process syntax[i] to create the connections based on words not wrapped in "".
        We first find each subnode that appears in at least one of the syntaxes of 'node', and then create the connections.
        
        subnodes: set[str] = set()

        # We process each syntax to search for words outside "" quotes, which represent subnodes
        for syn in self.graph.nodes[node]["syntax"]:
            # Removes constants between ""
            no_constants = re.sub(r'"(?:\\.|[^"\\])*"', ' ', syn)
            # Extracts names of remained words, ignoring (, ), |, ? and \n
            subs = re.findall(r'\b[a-zA-Z_]\w*\b', no_constants)

            subnodes.update(subs)

        self.graph.add_edges_from((node, sub) for sub in subnodes)
    """

    def _validate_graph(self):
        # TODO
        # This needs to check whether there is a START node, whether all nodes are reachable from it
        # and other stuff I still need to think
        pass
    

def create_grammar_graph(specification: dict[str, Any]) -> nx.DiGraph:
    """Entry point"""
    
    return _GrammarGraphBuilder().build_graph(specification)
        
    # TODO: Phase 0, create terminal nodes (string, number)

    # --- PHASE 1
    # Create all nodes

    # Phase 2, create all connections between nodes
    for node in list(graph):
        _create_connections(graph, node)