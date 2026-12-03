import sys
from argparse import Namespace
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any

from litellm import get_llm_provider, validate_environment
from yaml import YAMLError

from nl2cnl.loaders import load_yaml
from nl2cnl.strategies.base import ExampleMode, SpecMode
from nl2cnl.ui import CliUI

LOCAL_PROVIDERS = {"ollama", "ollama_chat", "lm_studio", "llamacpp", "vllm"}
INPUT_KEYS = ("text", "input", "benchmark")
ALLOWED_CONFIG_KEYS = {
    "model",
    "specification",
    "text",
    "input",
    "benchmark",
    "examples",
    "spec_mode",
    "example_mode",
    "no_output",
    "grammar",
    "top_k",
}

DEFAULT_GRAMMAR = "grammar.lark"
DEFAULT_TOP_K = 10


class InvalidArgumentError(Exception):
    pass


@dataclass(frozen=True, slots=True)
class AppConfig:
    model: str
    specification: Path
    text: str | None
    input: Path | None
    benchmark: Path | None
    examples: Path | None
    spec_mode: SpecMode
    example_mode: ExampleMode
    no_output: bool
    grammar: Path | None  # Lark grammar used by the benchmark (None when not benchmarking)
    top_k: int


def check_file_existence(path_str: str | Path) -> Path:
    path = Path(path_str)
    if not path.is_file():
        raise InvalidArgumentError(f"File not found: '{path_str}'")
    return path


def check_file_suffix(file: Path, expected_suffix: str) -> None:
    if file.suffix != expected_suffix:
        raise InvalidArgumentError(f"File '{file.name}' has wrong suffix '{file.suffix}': expected {expected_suffix}.")


def check_model_availability(model: str) -> None:
    if not isinstance(model, str) or not model.strip():
        raise InvalidArgumentError("Model identifier cannot be empty.")

    try:
        _, provider, _, _ = get_llm_provider(model=model)
    except Exception as e:
        raise InvalidArgumentError(
            f"Unrecognized provider in '{model}'. Use '<provider>/<model>' "
            "(e.g., 'ollama_chat/qwen3.5:4b', 'groq/qwen/qwen3-32b')."
        ) from e

    if provider in LOCAL_PROVIDERS:
        return

    env_check = validate_environment(model=model)
    if not env_check.get("keys_in_environment", False):
        missing = ", ".join(env_check.get("missing_keys", [])) or f"{provider.upper()}_API_KEY"
        raise InvalidArgumentError(f"Missing API key(s) in .env for provider '{provider}': {missing}")


def parse_mode[E: StrEnum](enum_cls: type[E], value: Any, key: str) -> E:
    """Converts a value read from the CLI or the config file into the enum <enum_cls>."""
    try:
        return enum_cls(value)
    except ValueError:
        raise InvalidArgumentError(
            f"Invalid {key} '{value}'. Allowed choices: {', '.join(enum_cls)}."
        ) from None

# Extracts configs from args
# If provided, it first extracts them from config.yaml, and then overrides those that where
# explicitly provided by the user.
def extract_raw_config(args: Namespace) -> dict[str, Any]:
    raw: dict[str, Any] = {}

    if args.config is not None:
        cfg_path = check_file_existence(args.config)
        check_file_suffix(cfg_path, ".yaml")

        try:
            loaded = load_yaml(cfg_path) or {}  # An empty file gives None
        except YAMLError as e:
            raise InvalidArgumentError(f"Invalid YAML syntax in '{cfg_path.name}': {e}") from e

        if not isinstance(loaded, dict):
            raise InvalidArgumentError(f"Configuration file '{cfg_path.name}' must define a key-value mapping.")

        unknown_keys = set(loaded.keys()) - ALLOWED_CONFIG_KEYS
        if unknown_keys:
            raise InvalidArgumentError(f"Unknown key(s) in '{cfg_path.name}': {', '.join(sorted(unknown_keys))}")

        raw.update(loaded)

    # Maps CLI flags to AppConfig
    cli_overrides = {
        "model": args.model,
        "specification": args.yaml,
        "text": args.text,
        "input": args.input,
        "benchmark": args.benchmark,
        "examples": args.examples,
        "spec_mode": args.spec_mode,
        "example_mode": args.example_mode,
        "no_output": args.no_output,
        "grammar": args.grammar,
        "top_k": args.top_k,
    }

    # Overrides input modality if user provided it
    if any(cli_overrides[k] is not None for k in INPUT_KEYS):
        for k in INPUT_KEYS:
            raw[k] = None

    for key, value in cli_overrides.items():
        if value is not None:
            raw[key] = value

    # Default values
    raw.setdefault("spec_mode", SpecMode.RAW)
    raw.setdefault("example_mode", ExampleMode.NONE)
    raw.setdefault("no_output", False)
    raw.setdefault("top_k", DEFAULT_TOP_K)

    return raw

# Validates extracted arguments
def validate_and_build(raw: dict[str, Any]) -> AppConfig:
    # Required parameters
    if not raw.get("model"):
        raise InvalidArgumentError("Missing required parameter: 'model' (-m / --model).")
    if not raw.get("specification"):
        raise InvalidArgumentError("Missing required parameter: 'specification' (-y / --yaml).")

    check_model_availability(raw["model"])

    spec_path = check_file_existence(raw["specification"])
    check_file_suffix(spec_path, ".yaml")

    # Checks whether exactly one input modality has been provided 
    provided_inputs = [k for k in INPUT_KEYS if raw.get(k) is not None]
    if len(provided_inputs) == 0:
        raise InvalidArgumentError("No input source provided. Specify one of: 'text' (-t), 'input' (-i), or 'benchmark' (-b).")
    if len(provided_inputs) > 1:
        raise InvalidArgumentError(f"Mutually exclusive inputs specified together: {', '.join(provided_inputs)}.")

    text_val: str | None = None
    input_path: Path | None = None
    benchmark_path: Path | None = None

    if raw.get("text") is not None:
        if not isinstance(raw["text"], str) or not raw["text"].strip():
            raise InvalidArgumentError("Provided prompt 'text' (-t) cannot be empty.")
        text_val = raw["text"].strip()

    elif raw.get("input") is not None:
        input_path = check_file_existence(raw["input"])
        check_file_suffix(input_path, ".txt")

    elif raw.get("benchmark") is not None:
        benchmark_path = check_file_existence(raw["benchmark"])
        check_file_suffix(benchmark_path, ".json")

    # Optionals parameters
    spec_mode = parse_mode(SpecMode, raw["spec_mode"], "spec_mode")
    example_mode = parse_mode(ExampleMode, raw["example_mode"], "example_mode")

    examples_path: Path | None = None
    if raw.get("examples") is not None:
        examples_path = check_file_existence(raw["examples"])
        check_file_suffix(examples_path, ".json")

    # Examples given with example_mode "none" are simply not used: this way the config file can always
    # keep their path, and an ablation run only changes --example-mode
    if example_mode is not ExampleMode.NONE and examples_path is None:
        raise InvalidArgumentError(
            f"Example mode '{example_mode}' requires examples to be provided (-e, --examples)."
        )

    top_k = raw["top_k"]
    if not isinstance(top_k, int) or isinstance(top_k, bool) or top_k < 1:
        raise InvalidArgumentError(f"'top_k' (-k) must be a positive integer, got '{top_k}'.")

    # The grammar is needed only to check the syntax of benchmark outputs
    grammar_path: Path | None = None
    if benchmark_path is not None:
        grammar_path = check_file_existence(raw.get("grammar") or DEFAULT_GRAMMAR)
        check_file_suffix(grammar_path, ".lark")

    return AppConfig(
        model=raw["model"],
        specification=spec_path,
        text=text_val,
        input=input_path,
        benchmark=benchmark_path,
        examples=examples_path,
        spec_mode=spec_mode,
        example_mode=example_mode,
        no_output=raw["no_output"],
        grammar=grammar_path,
        top_k=top_k,
    )


def build_config(args: Namespace) -> AppConfig:
    try:
        raw = extract_raw_config(args)
        return validate_and_build(raw)
    except InvalidArgumentError as e:
        CliUI().error(str(e))
        sys.exit(2)