from pathlib import Path

from nl2cnl.config import AppConfig
from nl2cnl.formatter import format_input
from nl2cnl.strategies import ExampleMode, SpecMode, StrategyOptions


def make_config(**overrides) -> AppConfig:
    values = dict(
        model="ollama_chat/test", specification=Path("data/specifications/bioquery.yaml"),
        text=None, input=None, benchmark=None, examples=None,
        spec_mode=SpecMode.RAW, example_mode=ExampleMode.NONE, no_output=False, grammar=None, top_k=10,
    )
    values.update(overrides)
    return AppConfig(**values)


def test_format_text():
    [item] = format_input(make_config(text="approved drugs"))
    assert (item.id, item.nl_input, item.expected_cnl) == ("cli_01", "approved drugs", None)


def test_format_input_file_skips_blank_lines_and_keeps_line_numbers(tmp_path):
    queries = tmp_path / "queries.txt"
    queries.write_text("first\n\n  second  \n", encoding="utf-8")

    items = format_input(make_config(input=queries))
    assert [(i.id, i.nl_input) for i in items] == [("in_0", "first"), ("in_2", "second")]


def test_format_benchmark():
    items = format_input(make_config(benchmark=Path("data/tests/test_cases.json")))
    assert items and all(item.expected_cnl for item in items)


def test_options_label():
    assert StrategyOptions().label == "spec: raw, examples: none"
    options = StrategyOptions(spec_mode=SpecMode.FORMATTED, example_mode=ExampleMode.RAG, top_k=5)
    assert options.label == "spec: formatted, examples: rag (k=5)"
