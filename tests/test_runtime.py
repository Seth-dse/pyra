import os
import subprocess
import sys
import textwrap

import pytest

from pyra.errors import PyraSyntaxError
from pyra.runtime import compile_pyra, format_pyra_exception, run_path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_compile_and_execute():
    code = compile_pyra("def f(x) { return x * 2 }", "u.pa")
    namespace = {}
    exec(code, namespace)
    assert namespace["f"](21) == 42


def test_backend_syntax_error_is_reported_at_the_pyra_line():
    with pytest.raises(PyraSyntaxError) as info:
        compile_pyra("a = 1\nb = = 2\n", "u.pa")
    assert info.value.line == 2


def test_traceback_reports_pyra_line_numbers():
    source = textwrap.dedent(
        """
        def inner() {
            raise ValueError("boom")
        }

        def outer() {
            inner()
        }
        """
    ).lstrip()
    code = compile_pyra(source, "trace.pa")
    namespace = {}
    exec(code, namespace)
    try:
        namespace["outer"]()
    except ValueError:
        rendered = format_pyra_exception(*sys.exc_info())
    assert 'File "trace.pa", line 2, in inner' in rendered
    assert 'File "trace.pa", line 6, in outer' in rendered
    assert 'raise ValueError("boom")' in rendered
    assert "ValueError: boom" in rendered


def test_run_path_returns_exit_code(tmp_path):
    program = tmp_path / "prog.pa"
    program.write_text("import sys\nsys.exit(3)\n")
    assert run_path(str(program)) == 3


def test_run_path_passes_argv(tmp_path, capsys):
    program = tmp_path / "argv.pa"
    program.write_text("import sys\nprint(sys.argv[1:])\n")
    assert run_path(str(program), ["a", "b"]) == 0
    assert capsys.readouterr().out.strip() == "['a', 'b']"


def test_run_path_reports_failure(tmp_path, capsys):
    program = tmp_path / "fail.pa"
    program.write_text('def f() {\n    raise RuntimeError("nope")\n}\nf()\n')
    assert run_path(str(program)) == 1
    assert "RuntimeError: nope" in capsys.readouterr().err


def test_pa_modules_are_importable(tmp_path):
    (tmp_path / "helper.pa").write_text("def double(x) { return x * 2 }\nVALUE = 7\n")
    (tmp_path / "app.pa").write_text(
        "from helper import VALUE, double\nprint(double(VALUE))\n"
    )
    env = dict(os.environ, PYTHONPATH=os.path.join(ROOT, "src"))
    result = subprocess.run(
        [sys.executable, "-m", "pyra", "run", str(tmp_path / "app.pa")],
        capture_output=True, text=True, env=env,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "14"


def test_pa_packages_are_importable(tmp_path):
    package = tmp_path / "shapes"
    package.mkdir()
    (package / "__init__.pa").write_text("from .area import square\n")
    (package / "area.pa").write_text("def square(n) { return n * n }\n")
    (tmp_path / "app.pa").write_text("import shapes\nprint(shapes.square(9))\n")
    env = dict(os.environ, PYTHONPATH=os.path.join(ROOT, "src"))
    result = subprocess.run(
        [sys.executable, "-m", "pyra", "run", str(tmp_path / "app.pa")],
        capture_output=True, text=True, env=env,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "81"
