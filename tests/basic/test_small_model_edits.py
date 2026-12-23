import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import git
from prompt_toolkit.input import DummyInput
from prompt_toolkit.output import DummyOutput

from aider.coders import Coder
from aider.commands import SwitchCoder
from aider.io import InputOutput
from aider.main import main, run_message
from aider.models import Model
from aider.utils import GitTemporaryDirectory


def _make_coder(model_name, **kwargs):
    return Coder.create(
        main_model=Model(model_name),
        io=InputOutput(yes=True, pretty=False),
        **kwargs,
    )


class TestRepoMapScalesForLocalModels(unittest.TestCase):
    def _repo_map_tokens(self, model_name, **kwargs):
        with GitTemporaryDirectory():
            repo = git.Repo()
            fname = Path("added.txt")
            fname.touch()
            repo.git.add(str(fname))
            repo.git.commit("-m", "init")

            # map_tokens=None is what a caller passes to get the model-based default.
            kwargs.setdefault("map_tokens", None)
            coder = _make_coder(model_name, fnames=[str(fname)], **kwargs)
            self.assertIsNotNone(coder.repo_map)
            return coder.repo_map.max_map_tokens

    def test_local_model_with_32k_window_gets_5_percent(self):
        self.assertEqual(self._repo_map_tokens("ollama_chat/qwen2.5-coder:7b"), 1638)

    def test_small_local_window_is_clamped_to_512(self):
        self.assertEqual(self._repo_map_tokens("ollama_chat/llama3:8b"), 512)

    def test_cloud_model_keeps_1024(self):
        self.assertEqual(self._repo_map_tokens("gpt-4o"), 1024)

    def test_explicit_map_tokens_is_respected(self):
        model = "ollama_chat/qwen2.5-coder:7b"
        self.assertEqual(self._repo_map_tokens(model, map_tokens=2048), 2048)


def _fallback_coder(model_name="ollama_chat/qwen2.5-coder:14b", edit_format="diff", **kwargs):
    return Coder.create(
        main_model=Model(model_name),
        edit_format=edit_format,
        io=InputOutput(yes=True, pretty=False),
        **kwargs,
    )


class TestMalformedEditFallback(unittest.TestCase):
    def failing_run(self, coder, allow=True):
        def fake_send(msg):
            coder.apply_updates()
            yield from ()

        coder.allow_format_fallback = allow
        with patch.object(coder, "get_edits", side_effect=ValueError("bad edit")):
            with patch.object(coder, "send_message", side_effect=fake_send):
                coder.run_one("fix it", False)

    def test_second_malformed_edit_switches_to_whole(self):
        with self.assertRaises(SwitchCoder) as cm:
            self.failing_run(_fallback_coder())
        self.assertEqual(cm.exception.kwargs["edit_format"], "whole")
        self.assertEqual(cm.exception.retry_message, "fix it")

    def test_partial_edits_are_committed_and_failed_replies_dropped(self):
        with GitTemporaryDirectory():
            repo = git.Repo()
            fname = Path("a.txt")
            fname.write_text("one\ntwo\n")
            repo.git.add(str(fname))
            repo.git.commit("-m", "init")

            coder = _fallback_coder(fnames=[str(fname)])
            coder.allow_format_fallback = True
            earlier = [dict(role="user", content="q"), dict(role="assistant", content="a")]
            coder.done_messages = list(earlier)
            replies = [("one\n", "ONE\n"), ("two\n", "TWO\n")]

            def fake_send(msg):
                old, new = replies.pop(0)
                coder.cur_messages += [dict(role="user", content=msg)]
                coder.cur_messages += [dict(role="assistant", content="failed reply")]
                edits = [("a.txt", old, new), ("a.txt", "missing\n", "x\n")]
                with patch.object(coder, "get_edits", return_value=edits):
                    edited = coder.apply_updates()
                if edited:
                    coder.repo.commit(fnames=edited, message="partial", aider_edits=True)
                yield from ()

            with patch.object(coder, "send_message", side_effect=fake_send):
                with self.assertRaises(SwitchCoder):
                    coder.run_one("fix it", False)

            self.assertEqual(fname.read_text(), "ONE\nTWO\n")
            self.assertFalse(repo.is_dirty())
            self.assertEqual(coder.done_messages, earlier)
            self.assertEqual(coder.cur_messages, [])

    def test_interactive_loop_retries_once(self):
        calls = []

        def fake_run(coder, with_message=None, preproc=True):
            calls.append((coder.edit_format, coder.allow_format_fallback, with_message))
            if len(calls) == 1:
                raise SwitchCoder(edit_format="whole", retry_message="fix it")

        with GitTemporaryDirectory():
            with patch.object(Coder, "run", autospec=True, side_effect=fake_run):
                main(
                    ["--model", "ollama_chat/qwen2.5-coder:14b", "--no-show-model-warnings"],
                    input=DummyInput(),
                    output=DummyOutput(),
                )

        self.assertEqual(calls[1], ("whole", False, "fix it"))
        self.assertEqual(calls[2], ("whole", False, None))

    def test_off_by_default(self):
        self.failing_run(_fallback_coder(), allow=False)

    def test_cloud_model_never_switches(self):
        self.failing_run(_fallback_coder("gpt-4o"))

    def test_whole_format_never_switches(self):
        self.failing_run(_fallback_coder(edit_format="whole"))

    def test_run_message_retries_with_the_new_coder(self):
        coder, retry = _fallback_coder(), MagicMock()
        switch = SwitchCoder(edit_format="whole", retry_message="fix it")
        with patch.object(coder, "run", side_effect=switch):
            with patch("aider.main.Coder.create", return_value=retry):
                run_message(coder, coder.io, "fix it")
        retry.run.assert_called_once_with(with_message="fix it")


if __name__ == "__main__":
    unittest.main()


class TestRepoMapTokensFromCli(unittest.TestCase):
    """main.py takes map_tokens from Model.get_repo_map_tokens(), so the rule must live there."""

    def test_local_models_use_five_percent_of_window(self):
        from aider.models import Model

        self.assertEqual(Model("ollama_chat/qwen2.5-coder:7b").get_repo_map_tokens(), 1638)
        self.assertEqual(Model("ollama_chat/llama3:8b").get_repo_map_tokens(), 512)

    def test_cloud_models_keep_upstream_rule(self):
        from aider.models import Model

        model = Model("gpt-4o")
        window = model.info.get("max_input_tokens")
        expected = min(max(window / 8, 1024), 4096) if window else 1024
        self.assertEqual(model.get_repo_map_tokens(), expected)
