import re
from typing import Any

import networkx as nx


class UnexpectedFormatError(Exception):
    pass


def _create_connections(graph: nx.DiGraph, node: str):
    """Here we process syntax[i] to create the connections based on words not wrapped in "".
    We first find each subnode that appears in at least one of the syntaxes of 'node', and then create the connections.
    """
    subnodes: set[str] = set()

    # We process each syntax to search for words outside "" quotes, which represent subnodes
    for syn in graph.nodes[node]["syntax"]:
        # Removes constants between ""
        no_constants = re.sub(r'"(?:\\.|[^"\\])*"', ' ', syn)
        # Extracts names of remained words, ignoring (, ), |, ? and \n
        subs = re.findall(r'\b[a-zA-Z_]\w*\b', no_constants)

        subnodes.update(subs)

    graph.add_edges_from((node, sub) for sub in subnodes)

# TODO: Change this ugly name
def _create_node_and_subnodes(graph: nx.DiGraph, name: str, subnodes: list[dict[str, str]]) -> None:
    # subnodes = [{'name': ..., 'syntax': ...}, ...]
    syn = []

    # Creates a node for each subnode
    for n in subnodes:
        sub_name = n["name"]
        sub_syn = n["syntax"]
            
        syn.append(sub_name)

            # IMPORTANT: This doesn't handle the case where a subnode would need to be created with this method
            # and it might cause some problems in the future
        _create_node(graph, sub_name, {"syntax" : sub_syn})

        # Creates the node with syntax consisting of only the names of the sub_nodes
    _create_node(graph, name, syn)


def _create_node(graph: nx.DiGraph, name: str, syntax: dict) -> None:
    # Wraps syntax in a list in passed as plain str
    syn = [syntax] if isinstance(syntax, str) else syntax
        
    graph.add_node(name, syntax=syn)



def create_grammar_graph(specification: dict[str, Any]):
    """Entry point"""
    
    graph = nx.DiGraph()

    # Phase 1, create all nodes
    for name, value in specification.items():
        if isinstance(value, list) and value and all(isinstance(x, dict) for x in value):
            _create_node_and_subnodes(graph, name, value)
        elif isinstance(value, dict):
            _create_node(graph, name, value)
        else:
            raise UnexpectedFormatError("Unexpected format") # TODO: Write this better

        # Phase 2, create all connections between nodes
    for node in list(graph):
        _create_connections(graph, node)