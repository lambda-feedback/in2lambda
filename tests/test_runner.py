"""End-to-end tests for :func:`in2lambda.main.runner` across the built-in filters.

Each built-in filter ships a self-contained ``example.tex`` that exercises the
document structure it targets. These tests run every filter over its own example
and check both the in-memory :class:`~in2lambda.api.set.Set` and the JSON/ZIP
files written to disk.
"""

import json
import os
import shutil

import pytest
from click.testing import CliRunner

from in2lambda.api.set import Set
from in2lambda.main import cli, runner

BUILTIN_FILTERS = ["PartsSepSol", "PartsOneSol", "PartPartSolSol", "PartSolPartSol"]


@pytest.mark.parametrize("filter_name", BUILTIN_FILTERS)
def test_runner_returns_populated_set(filter_name: str, filters_dir: str) -> None:
    """Every filter turns its example into a Set with at least one usable question."""
    result = runner(os.path.join(filters_dir, filter_name, "example.tex"), filter_name)

    assert isinstance(result, Set)
    assert result.questions, f"{filter_name} produced no questions"
    for question in result.questions:
        # A question is only useful if it has top-level text or at least one part.
        assert question.master_content or question.parts


@pytest.mark.parametrize("filter_name", BUILTIN_FILTERS)
def test_runner_writes_importable_json(
    filter_name: str, filters_dir: str, tmp_path
) -> None:
    """Passing an output directory produces the Lambda Feedback set/ dir and zip."""
    out_dir = tmp_path / "out"
    result = runner(
        os.path.join(filters_dir, filter_name, "example.tex"),
        filter_name,
        str(out_dir),
    )

    set_dir = out_dir / "set"
    assert set_dir.is_dir()
    assert (out_dir / "set.zip").is_file()

    set_json = json.loads((set_dir / "set_set.json").read_text())
    assert set_json["name"] == "set"

    question_files = sorted(set_dir.glob("question_*.json"))
    assert len(question_files) == len(result.questions)
    for question_file in question_files:
        question_json = json.loads(question_file.read_text())
        assert question_json["title"]
        assert "masterContent" in question_json
        assert "parts" in question_json


def test_runner_keeps_other_files_in_output_dir(filters_dir: str, tmp_path) -> None:
    """Writing a set replaces only its own files, not the rest of the output folder."""
    (tmp_path / "keep.txt").write_text("mine")
    (tmp_path / "set").mkdir()
    (tmp_path / "set" / "stale.json").write_text("{}")

    runner(
        os.path.join(filters_dir, "PartsSepSol", "example.tex"),
        "PartsSepSol",
        str(tmp_path),
    )

    assert (tmp_path / "keep.txt").read_text() == "mine"
    assert not (tmp_path / "set" / "stale.json").exists()


def test_runner_writes_log_to_output_dir(
    filters_dir: str, tmp_path, monkeypatch
) -> None:
    """The log of LaTeX changes goes beside the zip, not into the working folder."""
    monkeypatch.chdir(tmp_path)
    out_dir = tmp_path / "out"

    runner(
        os.path.join(filters_dir, "PartsSepSol", "example.tex"),
        "PartsSepSol",
        str(out_dir),
    )

    assert (out_dir / "in2lambda.log").exists()
    assert not (tmp_path / "log").exists()


def test_custom_filter_file(filters_dir: str, tmp_path) -> None:
    """A filter file outside the package gives the same set as the built-in one."""
    example = os.path.join(filters_dir, "PartsSepSol", "example.tex")
    my_filter = tmp_path / "my_filter.py"
    shutil.copy(os.path.join(filters_dir, "PartsSepSol", "filter.py"), my_filter)

    custom, builtin = runner(example, str(my_filter)), runner(example, "PartsSepSol")
    assert custom.questions == builtin.questions

    out_dir = tmp_path / "out"
    result = CliRunner().invoke(cli, [example, str(my_filter), "-o", str(out_dir)])
    assert result.exit_code == 0, result.output
    assert (out_dir / "set.zip").is_file()


def test_to_json_refuses_empty_set(tmp_path) -> None:
    """A set with no questions is an error, not an empty zip."""
    with pytest.raises(ValueError, match="no questions"):
        Set().to_json(str(tmp_path))
