"""The main input for in2lambda, defining both the CLT and main library function."""

# This commented block makes it run the local files rather than the pip library (I think, I don't understand it. Kevin wrote it.)
#
# import sys
# import os
# sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

import importlib
import importlib.resources
import importlib.util
import io
import logging
import os
import pkgutil
import subprocess
from types import ModuleType
from typing import Any, Optional

import panflute as pf
import rich_click as click

import in2lambda.filters
from in2lambda import defaults
from in2lambda.api.set import Set


def docx_to_md(docx_file: str) -> str:
    """Converts .docx files to markdown.

    Args:
        docx_file: A file path with the file extension included.

    Returns:
        the contents of the .docx file in markdown formatting
    """
    md_output = subprocess.check_output(["pandoc", docx_file, "-t", "markdown"])
    return md_output.decode("utf-8")


def file_type(file: str) -> str:
    """Determines which pandoc file format to use for a given file.

    See https://github.com/jgm/pandoc/blob/bad922a69236e22b20d51c4ec0b90c5a6c038433/src/Text/Pandoc/Format.hs#L171
    (or any newer commit) for pandoc's supported file extensions.

    Args:
        file: A file path with the file extension included.

    Returns:
        An option in `pandoc --list-input-formats` that matches the given file type

    Examples:
        >>> from in2lambda.main import file_type
        >>> file_type("example.tex")
        'latex'
        >>> file_type("/some/random/path/demo.md")
        'markdown'
        >>> file_type("no_extension")
        Traceback (most recent call last):
        RuntimeError: Unsupported file extension: .no_extension
        >>> file_type("demo.unknown_extension")
        Traceback (most recent call last):
        RuntimeError: Unsupported file extension: .unknown_extension
    """
    match (extension := file.split(".")[-1].lower()):
        case "tex" | "latex" | "ltx":
            return "latex"
        case (
            "md"
            | "rmd"
            | "markdown"
            | "mdown"
            | "mdwn"
            | "mkd"
            | "mkdn"
            | "text"
            | "txt"
        ):
            return "markdown"
        case "docx":
            return "docx"  # Pandoc doesn't seem to support .doc, and panflute doesn't like .docx.
    raise RuntimeError(f"Unsupported file extension: .{extension}")


def load_filter(chosen_filter: str) -> ModuleType:
    """Loads a built-in filter by name, or a filter file by its path.

    Args:
        chosen_filter: The name of a built-in filter, or a path ending in `.py`.

    Returns:
        The module that defines `pandoc_filter`.

    Examples:
        >>> from in2lambda.main import load_filter
        >>> load_filter("PartsSepSol").__name__
        'in2lambda.filters.PartsSepSol.filter'
    """
    if not chosen_filter.endswith(".py"):
        return importlib.import_module(f"in2lambda.filters.{chosen_filter}.filter")

    spec = importlib.util.spec_from_file_location("custom_filter", chosen_filter)
    assert spec and spec.loader  # Always set for a .py path
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def runner(
    question_file: str,
    chosen_filter: str,
    output_dir: Optional[str] = None,
    answer_file: Optional[str] = None,
) -> Set:
    r"""Takes in a TeX file for a given subject and outputs how it's broken down within Lambda Feedback.

    Args:
        question_file: The absolute path to a TeX question file.
        chosen_filter: The built-in filter chosen to parse the TeX file, or the path to your own `.py` filter.
        output_dir: An optional argument for where to output the Lambda Feedback compatible json/zip files.
        answer_file: The absolute path to a TeX answer file.

    Returns:
        A list of questions and how they would be broken down into different Lambda Feedback sections
        in a Python-readable format. If `output_dir` is specified, the corresponding json/zip files are
        produced.

    Examples:
        >>> import os
        >>> from in2lambda.main import runner
        >>> # Retrieve an example TeX file and run the given filter.
        >>> runner(f"{os.path.dirname(in2lambda.__file__)}/filters/PartsSepSol/example.tex", "PartsSepSol") # doctest: +ELLIPSIS
        Set(_name='set', _description='', _finalAnswerVisibility='OPEN_WITH_WARNINGS', _workedSolutionVisibility='OPEN_WITH_WARNINGS', _structuredTutorialVisibility='OPEN', _chatbotVisibility='OPEN', is_survey=False, released_at=None, hidden_at=None, manually_hidden=False, questions=[Question(title='', parts=[Part(content=..., response_areas=[], tutorial='', tutorial_branches=[], answer='', worked_solution='', worked_solution_branches=[]), ...], images=[], master_content='This is a sample question\n\n'), ...])
        >>> runner(f"{os.path.dirname(in2lambda.__file__)}/filters/PartsOneSol/example.tex", "PartsOneSol") # doctest: +ELLIPSIS
        Set(_name='set', _description='', _finalAnswerVisibility='OPEN_WITH_WARNINGS', _workedSolutionVisibility='OPEN_WITH_WARNINGS', _structuredTutorialVisibility='OPEN', _chatbotVisibility='OPEN', is_survey=False, released_at=None, hidden_at=None, manually_hidden=False, questions=[Question(title='', parts=[Part(content=..., response_areas=[], tutorial='', tutorial_branches=[], answer='', worked_solution='', worked_solution_branches=[]), ...], images=[], master_content='Here is some preliminary question information that might be useful.'), ...])
    """
    # The list of questions for Lambda Feedback as a Python API.
    set_obj = Set()

    # Record every change katex_convert makes to the LaTeX, for the author to check.
    # Each run replaces the previous run's handler, so lines never pile up.
    log = io.StringIO()
    katex_logger = logging.getLogger("in2lambda.katex_convert")
    katex_logger.setLevel(logging.INFO)
    katex_logger.handlers = [logging.StreamHandler(log)]

    filter_module = load_filter(chosen_filter)

    if file_type(question_file) == "docx":
        # Convert .docx to md using Pandoc and proceed
        text = docx_to_md(question_file)
        input_format = "markdown"
    else:
        with open(question_file, "r", encoding="utf-8") as file:
            text = file.read()

        input_format = file_type(question_file)

    # Parse the Pandoc AST using the relevant panflute filter.
    pf.run_filter(
        filter_module.pandoc_filter,
        doc=pf.convert_text(text, input_format=input_format, standalone=True),
        set=set_obj,
        tex_file=question_file,
        parsing_answers=False,
    )

    # If separate answer TeX file provided, parse that as well.
    if answer_file:

        if file_type(answer_file) == "docx":

            answer_text = docx_to_md(answer_file)
            answer_format = "markdown"
        else:
            with open(answer_file, "r", encoding="utf-8") as file:
                answer_text = file.read()
            answer_format = file_type(answer_file)

        pf.run_filter(
            filter_module.pandoc_filter,
            doc=pf.convert_text(
                answer_text, input_format=answer_format, standalone=True
            ),
            set=set_obj,
            tex_file=answer_file,
            parsing_answers=True,
        )

    # Read the Python API format and convert to JSON.
    if output_dir is not None:
        set_obj.to_json(output_dir)
        # Beside the zip, not inside it, and rewritten on each run.
        with open(
            os.path.join(output_dir, "in2lambda.log"), "w", encoding="utf-8"
        ) as file:
            file.write(log.getvalue())

    return set_obj


def guide() -> str:
    """Returns the rules for an agent building sets, as shipped in the package.

    Examples:
        >>> from in2lambda.main import guide
        >>> guide().startswith("# AGENTS.md")
        True
    """
    return (
        importlib.resources.files("in2lambda")
        .joinpath("AGENTS.md")
        .read_text(encoding="utf-8")
    )


def _print_guide(ctx: click.Context, _param: click.Parameter, value: bool) -> None:
    if not value or ctx.resilient_parsing:
        return
    click.echo(guide())
    ctx.exit()


BUILTIN_FILTERS = [
    i.name
    for i in pkgutil.iter_modules(in2lambda.filters.__path__)
    if i.name != "markdown"
]


class FilterType(click.Choice):
    """A built-in filter's name, or the path to a `.py` filter file."""

    def convert(
        self, value: Any, param: Optional[click.Parameter], ctx: Optional[click.Context]
    ) -> Any:
        """Checks that a `.py` file exists, and any other value against the names."""
        if value.endswith(".py"):
            path = click.Path(exists=True, dir_okay=False, resolve_path=True)
            return path.convert(value, param, ctx)
        return super().convert(value, param, ctx)


@click.command(
    no_args_is_help=True,
    epilog="See the docs at https://lambda-feedback.github.io/in2lambda/ for more details.",
)
@click.argument(  # Use resolve_path to get absolute path
    "question_file", type=click.Path(exists=True, readable=True, resolve_path=True)
)
@click.argument(
    "chosen_filter",
    type=FilterType(BUILTIN_FILTERS, case_sensitive=False),
    metavar=f"{{{'|'.join(BUILTIN_FILTERS)}|YOUR_FILTER.py}}",
)
@click.option(
    "--out",
    "-o",
    "output_dir",
    default="./out",
    show_default=True,
    help="Directory to output json/zip files to.",
    type=click.Path(resolve_path=True),
)
@click.option(
    "--answers",
    "-a",
    "answer_file",
    default=None,
    help="File containing solutions for QUESTION_FILE.",
    type=click.Path(resolve_path=True, exists=True, dir_okay=False),
)
@click.option(
    "--defaults",
    "defaults_file",
    default=None,
    help="TOML file overriding in2lambda's defaults.",
    type=click.Path(resolve_path=True, exists=True, dir_okay=False),
)
@click.option(
    "--guide",
    is_flag=True,
    is_eager=True,
    expose_value=False,
    callback=_print_guide,
    help="Print the rules an agent follows to build a set, then exit.",
)
def cli(
    question_file: str,
    chosen_filter: str,
    output_dir: str,
    answer_file: Optional[str],
    defaults_file: Optional[str],
) -> None:
    """Takes in a QUESTION_FILE for a given SUBJECT and produces Lambda Feedback compatible json/zip files.

    Agents: run `in2lambda --guide` and follow it before building a set.
    """
    if defaults_file:
        defaults.override(defaults_file)
    # main() is made separate from click() so that it can be easily imported as part of a library.
    try:
        set_obj = runner(question_file, chosen_filter, output_dir, answer_file)
    except ValueError as error:
        raise click.ClickException(str(error))

    parts = sum(len(question.parts) for question in set_obj.questions)
    log_path = os.path.join(output_dir, "in2lambda.log")
    with open(log_path, encoding="utf-8") as file:
        changes = len(file.read().splitlines())
    click.echo(
        f"Wrote {os.path.join(output_dir, set_obj._name)}.zip "
        f"(questions: {len(set_obj.questions)}, parts: {parts}). "
        f"LaTeX changes: {changes}, listed in {log_path}."
    )


if __name__ == "__main__":
    cli()
