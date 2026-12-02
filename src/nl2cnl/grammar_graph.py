import re
from typing import Any

import networkx as nx

# Keys a construct may have. "target" is accepted but not used by this application
ALLOWED_KEYS = frozenset({"name", "syntax", "concat", "operators", "description", "target"})
# CNLWizard features this builder does not support yet
UNSUPPORTED_CONSTRUCTS = frozenset({"config", "import"})

class UnexpectedFormatError(Exception):
    pass

class _GrammarGraphBuilder:
    def __init__(self):
        self.graph = nx.DiGraph()
        
    def build_graph(self, specification: dict[str, Any]) -> nx.DiGraph:
        """Add proper description""" # TODO
        # --- PHASE 0
        # Creates terminal nodes (generic primitives like string and number)
        self._create_terminals()
        
        # --- PHASE 1
        # Creates non-terminal nodes
        for name, value in specification.items():
            self._choose_node_type(name, value)
            
        # --- PHASE 2
        # Creates connections between nodes
        for node in list(self.graph):
            self._create_connections(node)
        
        # --- PHASE 3
        # Validates graph
        
        return self.graph
    
    def _create_terminals(self) -> None:
        """Creates the primitives that CNLWizard adds to every grammar (see CNLWizard's cnl.py).

        True terminals match a Lark token ("pattern") and don't expand into other symbols, so their syntax is empty.
        The pattern is kept out of "syntax" on purpose, otherwise PHASE 2 would read e.g. CNAME as a node name.
        word and number are built from the terminals, so they get a syntax like normal nodes.
        """
        # name: (Lark token, description)
        terminals = {
            "string": ("CNAME", "A single word made of letters, digits and underscores, not starting with a digit"),
            "l_case": ("LCASE_LETTER", "A single lowercase letter"),
            "signed_number": ("SIGNED_NUMBER", "A number with an optional sign"),
            "int": ("INT", "An unsigned integer"),
            "float": ("FLOAT", "An unsigned decimal number"),
        }
        for name, (pattern, description) in terminals.items():
            self._add_node(name, syntax=[], pattern=pattern, description=description)

        self._add_node("word", syntax=["l_case string"], description="A lowercase letter followed by a word")
        self._add_node("number", syntax=["int", "float"], description="An unsigned number, integer or decimal")

    
    def _choose_node_type(self, name, value):
        """Nodes can either be normal or masters""" # TODO: Explain better
        
        if name in UNSUPPORTED_CONSTRUCTS or name.isupper():
            raise UnexpectedFormatError(f"Construct '{name}': this CNLWizard feature is not supported.")
        
        if isinstance(value, list) and value and all(isinstance(x, dict) for x in value):
            self._create_master_node(name, value)
        elif isinstance(value, dict):
            self._create_normal_node(name, value)
        else:
            raise UnexpectedFormatError(f"Construct {name} doesn't follow expected format.")

    def _add_node(self, name: str, **attributes: Any) -> None:
        """Adds a node, refusing names that already exist (add_node would silently merge them)."""
        if name in self.graph:
            raise UnexpectedFormatError(f"Construct '{name}' defined more than once.")
        self.graph.add_node(name, **attributes)

    def _create_normal_node(self, name: str, value: dict) -> None:
        unknown = set(value) - ALLOWED_KEYS
        if unknown:
            raise UnexpectedFormatError(f"Construct '{name}': unknown key(s) {sorted(unknown)}.")

        syntax = value.get("syntax")
        if isinstance(syntax, str):
            syntax = [syntax]

        if not isinstance(syntax, list) or not syntax or not all(isinstance(s, str) for s in syntax):
            raise UnexpectedFormatError(
                f"Construct '{name}': 'syntax' must be a string or a non-empty list of strings, got {syntax!r}."
            )
            
        syntax = [s.strip() for s in syntax]
        
        # CONCATENATION LOGIC
        # Adds a production {name} -> {name} ({concat} {name})*
        # eg. or_relation -> or_relation ("or that" or_relation)*
        if "concat" in value:
            concat = value["concat"]
            if not isinstance(concat, str):
                raise UnexpectedFormatError(f"Construct '{name}': 'concat' must be a string, got {concat!r}.")
            syntax.append(f"{name} ({concat} {name})*")
        
        # OPERATOR LOGIC
        # Operators are defined as "{name}_operator", and defined as dictionaries in the .yaml
        # Here we treat them as independent nodes with the keys as their syntax
        #
        # eg. operators: {"at least" : >, ...} -> {name}_operator, with syntax = ["at least", ...]
        if "operators" in value:
            operators = value["operators"]
            if not isinstance(operators, dict) or not operators:
                raise UnexpectedFormatError(f"Construct '{name}': 'operators' must be a non-empty mapping, got {operators!r}.")

            self._add_node(
                f"{name}_operator",
                syntax=[f'"{key}"' for key in operators]  # We need the f'"{key}"' part for PHASE 2
            )
                
        attributes: dict[str, Any] = {"syntax" : syntax}
        
        description: str | None = value.get("description")
        if description is not None:
            attributes["description"] = description
        
        self._add_node(name, **attributes)

    def _create_master_node(self, name: str, nodes: list[dict]) -> None:
        """Master nodes only have alternatives defined in the 'nodes' list.
        Their syntax is thus defined as the names of the subnodes, and subnodes are created one at a time"""
        
        master_syntax: list[str] = []
        
        for node in nodes:
            sub_name = node.get("name")
            if not isinstance(sub_name, str):
                raise UnexpectedFormatError(f"Construct '{name}': every alternative needs a 'name', got {node!r}.")

            self._create_normal_node(sub_name, node)
            master_syntax.append(sub_name)
                    
        # If a subnode has the same name as the master, the rule is to not create the master
        if name in master_syntax:
            return
        
        master_value = {
            "syntax" : master_syntax
        }
        self._create_normal_node(name, master_value)


    def _create_connections(self, node: str) -> None:
        """Important note: nodes with 'concat' will have an edge to themselves, thus making the graph cyclic"""
        symbols: set[str] = set()

        # We process each syntax to search for words outside "" quotes, which represent other nodes
        for syn in self.graph.nodes[node]["syntax"]:
            # Removes constants between ""
            no_constants = re.sub(r'"(?:\\.|[^"\\])*"', ' ', syn)
            # Extracts names of remained words, ignoring (, ), |, ?, * and \n
            symbols.update(re.findall(r'\b[a-zA-Z_]\w*\b', no_constants))

        undefined = sorted(s for s in symbols if s not in self.graph)
        if undefined:
            raise UnexpectedFormatError(f"Construct '{node}' uses undefined symbol(s) {undefined}.")

        # NOTE: terminal nodes do not add edges since they have no syntax
        self.graph.add_edges_from((node, symbol) for symbol in symbols)

    def _validate_graph(self):
        # TODO
        # This needs to check whether there is a START node, whether all nodes are reachable from it
        # and other stuff I still need to think
        pass
    

def create_grammar_graph(specification: dict[str, Any]) -> nx.DiGraph:
    """Entry point"""
    
    return _GrammarGraphBuilder().build_graph(specification)