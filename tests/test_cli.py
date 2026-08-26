import os

import pytest

from pyra.cli import main

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXAMPLES = os.path.join(ROOT, "examples")


def test_run_subcommand(tmp_path, capsys):
    program = tmp_path / "p.pa"
    program.write_text('print("hi")\n')
    assert main(["run", str(program)]) == 0
    assert capsys.readouterr().out.strip() == "hi"


def test_bare_file_argument_implies_run(tmp_path, capsys):
    program = tmp_path / "p.pa"
    program.write_text('print("hi")\n')
    assert main([str(program)]) == 0
    assert capsys.readouterr().out.strip() == "hi"


def test_build_to_stdout(tmp_path, capsys):
    program = tmp_path / "p.pa"
    program.write_text("def f() { return 1 }\n")
    assert main(["build", str(program)]) == 0
    out = capsys.readouterr().out
    assert "def f():" in out
    assert out.startswith("# Generated from p.pa")


def test_build_to_file(tmp_path, capsys):
    program = tmp_path / "p.pa"
    program.write_text("def f() { return 1 }\n")
    target = tmp_path / "p.py"
    assert main(["build", str(program), "-o", str(target)]) == 0
    assert "def f():" in target.read_text()


def test_check_reports_errors(tmp_path, capsys):
    program = tmp_path / "p.pa"
    program.write_text("def f():\n    return 1\n")
    assert main(["check", str(program)]) == 1
    assert "does not end block headers with ':'" in capsys.readouterr().err


def test_check_accepts_valid_files(tmp_path, capsys):
    program = tmp_path / "p.pa"
    program.write_text("def f() { return 1 }\n")
    assert main(["check", str(program)]) == 0
    assert "1 file ok" in capsys.readouterr().out


def test_missing_file(capsys):
    assert main(["run", "does-not-exist.pa"]) == 2


def test_tokens_subcommand(tmp_path, capsys):
    program = tmp_path / "p.pa"
    program.write_text("if x { y() }\n")
    assert main(["tokens", str(program)]) == 0
    assert "block" in capsys.readouterr().out


@pytest.mark.parametrize(
    "name",
    ["hello.pa", "fizzbuzz.pa", "classes.pa", "collections.pa", "errors.pa"],
)
def test_shipped_examples_run(name, capsys):
    assert main(["run", os.path.join(EXAMPLES, name)]) == 0


def test_package_example_runs(capsys):
    assert main(["run", os.path.join(EXAMPLES, "package", "main.pa")]) == 0
    assert '"pi"' in capsys.readouterr().out
