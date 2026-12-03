import re
from typing import Any

import networkx as nx

# Keys a construct may have. "target" is accepted but not used by this application
ALLOWED_KEYS = frozenset({"name", "syntax", "concat", "operators", "description", "target"})
# CNLWizard features this builder does not support yet
UNSUPPORTED_CONSTRUCTS = frozenset({"config", "import"})
# Root construct of every grammar
START = "start"
# Names Lark accepts for rules: they are also the only ones PHASE 3 can recognise as references
_VALID_NAME = re.compile(r"[a-z_][a-z0-9_]*")
# Closing bracket -> opening bracket
_BRACKETS = {")": "(", "]": "["}


class UnexpectedFormatError(Exception):
    pass


def _syntax_problem(syntax: str) -> str | None:
    """Returns what is wrong with how <syntax> is written, or None if its quotes and brackets are balanced.
    Brackets inside quotes are constants, so they are not counted.
    """
    open_brackets: list[str] = []
    in_quotes = False
    escaped = False

    for char in syntax:
        if in_quotes:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_quotes = False
        elif char == '"':
            in_quotes = True
        elif char in "([":
            open_brackets.append(char)
        elif char in _BRACKETS:
            if not open_brackets or open_brackets.pop() != _BRACKETS[char]:
                return f"unexpected '{char}'"

    if in_quotes:
        return "unclosed quote"
    if open_brackets:
        return f"unclosed '{open_brackets[-1]}'"
    return None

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
        # Validates graph. It runs before the connections: a malformed syntax or name would otherwise
        # make PHASE 3 fail with a misleading "undefined symbol" error, or silently miss some edges
        self._validate_graph()

        # --- PHASE 3
        # Creates connections between nodes
        for node in list(self.graph):
            self._create_connections(node)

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
            attributes["description"] = description.strip()
        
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

    def _validate_graph(self) -> None:
        """Checks what the previous phases cannot: the root construct, the names and how each syntax is written.
        Unreachable or non-productive constructs are the user's responsibility and are not checked.
        """
        if START not in self.graph:
            raise UnexpectedFormatError(f"The specification has no '{START}' construct.")

        for name, data in self.graph.nodes(data=True):
            if not _VALID_NAME.fullmatch(name):
                raise UnexpectedFormatError(
                    f"Construct '{name}': names may only contain lowercase letters, digits and '_', "
                    "and must not start with a digit."
                )

            for syntax in data["syntax"]:
                problem = _syntax_problem(syntax)
                if problem:
                    raise UnexpectedFormatError(f"Construct '{name}': {problem} in syntax {syntax!r}.")


def create_grammar_graph(specification: dict[str, Any]) -> nx.DiGraph:
    """Entry point""" # TODO: Explain better
    
    return _GrammarGraphBuilder().build_graph(specification)

def render_grammar_graph(graph: nx.DiGraph) -> str:
    """Takes a grammar graph as input and returns it in EBNF format with Lark operators"""
    blocks: list[str] = []

    # Nodes are extracted in BFS
    # the method bfs_edges already handles repetition of nodes (eg. nodes with concat or nodes already rendered)
    nodes = [START] + [child for _, child in nx.bfs_edges(graph, source=START)]

    # The format of the rendering is the following, with one alternative per line:
    #
    # # <description>
    # <node> ::= <alternative 1>
    #          | <alternative 2>
    for node in nodes:
        data = graph.nodes[node]
        lines: list[str] = []

        # Groups and operators have no description, so the comment is simply omitted.
        # Every line gets its own "#", so multi-line YAML descriptions stay comments
        description = data.get("description")
        if description:
            lines += [f"# {line.strip()}" for line in description.strip().splitlines() if line.strip()]

        # Terminals have no syntax: they are shown as a placeholder, and the description says what they match.
        # Their Lark token (e.g. CNAME) is left out, since it means nothing to an LLM
        alternatives = data["syntax"] or ["<terminal>"]

        # Top-level alternatives go on separate lines, with "|" aligned under "::="
        separator = "\n" + " " * (len(node) + 1) + "| "
        lines.append(f"{node} ::= " + separator.join(alternatives))

        blocks.append("\n".join(lines))

    return "\n\n".join(blocks) + "\n"