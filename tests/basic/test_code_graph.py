import subprocess
import sysconfig
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from aider import code_graph

EXE = "C:/tools/graphify.exe"


def _completed(returncode=0, stdout=""):
    return subprocess.CompletedProcess(args=[], returncode=returncode, stdout=stdout, stderr="")


class TestCodeGraph(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def _write_graph(self):
        out = self.root / "graphify-out"
        out.mkdir(parents=True, exist_ok=True)
        (out / "graph.json").write_text("{}", encoding="utf-8")

    def test_graph_path(self):
        self.assertEqual(
            code_graph.graph_path(self.root), self.root / "graphify-out" / "graph.json"
        )

    def test_is_available_requires_executable_and_graph(self):
        with patch("aider.code_graph.shutil.which", return_value=EXE):
            self.assertFalse(code_graph.is_available(self.root))
            self._write_graph()
            self.assertTrue(code_graph.is_available(self.root))

    def test_is_available_false_without_executable(self):
        self._write_graph()
        with patch("aider.code_graph.shutil.which", return_value=None):
            self.assertFalse(code_graph.is_available(self.root))

    def test_query_returns_none_without_executable(self):
        self._write_graph()
        with (
            patch("aider.code_graph.shutil.which", return_value=None),
            patch("aider.code_graph.subprocess.run") as run,
        ):
            self.assertIsNone(code_graph.query(self.root, "what calls foo"))
            run.assert_not_called()

    def test_query_returns_none_without_graph(self):
        with (
            patch("aider.code_graph.shutil.which", return_value=EXE),
            patch("aider.code_graph.subprocess.run") as run,
        ):
            self.assertIsNone(code_graph.query(self.root, "what calls foo"))
            run.assert_not_called()

    def test_query_success_strips_output_and_uses_expected_call(self):
        self._write_graph()
        with (
            patch("aider.code_graph.shutil.which", return_value=EXE),
            patch(
                "aider.code_graph.subprocess.run", return_value=_completed(0, "  answer text \n")
            ) as run,
        ):
            result = code_graph.query(self.root, "what calls foo")
        self.assertEqual(result, "answer text")
        run.assert_called_once()
        args, kwargs = run.call_args
        self.assertEqual(args[0], [EXE, "query", "what calls foo", "--budget", "1500"])
        self.assertEqual(kwargs["cwd"], self.root)
        self.assertTrue(kwargs["capture_output"])
        self.assertTrue(kwargs["text"])
        self.assertEqual(kwargs["encoding"], "utf-8")
        self.assertEqual(kwargs["errors"], "replace")
        self.assertEqual(kwargs["timeout"], 60)
        self.assertFalse(kwargs.get("shell", False))

    def test_query_custom_budget(self):
        self._write_graph()
        with (
            patch("aider.code_graph.shutil.which", return_value=EXE),
            patch("aider.code_graph.subprocess.run", return_value=_completed(0, "ok")) as run,
        ):
            code_graph.query(self.root, "q", budget=300)
        self.assertEqual(run.call_args[0][0], [EXE, "query", "q", "--budget", "300"])

    def test_query_nonzero_exit_returns_none(self):
        self._write_graph()
        with (
            patch("aider.code_graph.shutil.which", return_value=EXE),
            patch("aider.code_graph.subprocess.run", return_value=_completed(2, "bad")),
        ):
            self.assertIsNone(code_graph.query(self.root, "q"))

    def test_query_empty_output_returns_none(self):
        self._write_graph()
        with (
            patch("aider.code_graph.shutil.which", return_value=EXE),
            patch("aider.code_graph.subprocess.run", return_value=_completed(0, "  \n")),
        ):
            self.assertIsNone(code_graph.query(self.root, "q"))

    def test_query_oserror_returns_none(self):
        self._write_graph()
        with (
            patch("aider.code_graph.shutil.which", return_value=EXE),
            patch("aider.code_graph.subprocess.run", side_effect=OSError("boom")),
        ):
            self.assertIsNone(code_graph.query(self.root, "q"))

    def test_query_timeout_returns_none(self):
        self._write_graph()
        with (
            patch("aider.code_graph.shutil.which", return_value=EXE),
            patch(
                "aider.code_graph.subprocess.run",
                side_effect=subprocess.TimeoutExpired(cmd="graphify", timeout=60),
            ),
        ):
            self.assertIsNone(code_graph.query(self.root, "q"))

    def test_query_question_starting_with_dash_returns_none(self):
        self._write_graph()
        with (
            patch("aider.code_graph.shutil.which", return_value=EXE),
            patch("aider.code_graph.subprocess.run", return_value=_completed(0, "ok")) as run,
        ):
            self.assertIsNone(code_graph.query(self.root, "--help"))
            run.assert_not_called()

    def test_explain_success_and_call(self):
        self._write_graph()
        with (
            patch("aider.code_graph.shutil.which", return_value=EXE),
            patch(
                "aider.code_graph.subprocess.run", return_value=_completed(0, "Foo is a class.\n")
            ) as run,
        ):
            result = code_graph.explain(self.root, "Foo")
        self.assertEqual(result, "Foo is a class.")
        args, kwargs = run.call_args
        self.assertEqual(args[0], [EXE, "explain", "Foo"])
        self.assertEqual(kwargs["cwd"], self.root)
        self.assertEqual(kwargs["timeout"], 60)

    def test_explain_unavailable_returns_none(self):
        with (
            patch("aider.code_graph.shutil.which", return_value=EXE),
            patch("aider.code_graph.subprocess.run") as run,
        ):
            self.assertIsNone(code_graph.explain(self.root, "Foo"))
            run.assert_not_called()

    def test_explain_failure_modes_return_none(self):
        self._write_graph()
        with patch("aider.code_graph.shutil.which", return_value=EXE):
            with patch("aider.code_graph.subprocess.run", return_value=_completed(1, "x")):
                self.assertIsNone(code_graph.explain(self.root, "Foo"))
            with patch("aider.code_graph.subprocess.run", return_value=_completed(0, "")):
                self.assertIsNone(code_graph.explain(self.root, "Foo"))
            with patch(
                "aider.code_graph.subprocess.run",
                side_effect=subprocess.TimeoutExpired(cmd="graphify", timeout=60),
            ):
                self.assertIsNone(code_graph.explain(self.root, "Foo"))
            with patch("aider.code_graph.subprocess.run") as run:
                self.assertIsNone(code_graph.explain(self.root, "-x"))
                run.assert_not_called()


if __name__ == "__main__":
    unittest.main()


def test_finds_graphify_installed_next_to_pairforge():
    with patch("aider.code_graph.shutil.which", return_value="x") as which:
        assert code_graph.executable() == "x"
    assert which.call_args.kwargs["path"].startswith(sysconfig.get_path("scripts"))
