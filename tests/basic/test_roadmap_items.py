from pathlib import Path
from unittest import mock

import git
import requests

from aider import local_models
from aider.args import get_parser
from aider.commands import Commands
from aider.history import ChatSummary
from aider.io import InputOutput
from aider.models import Model
from aider.themes import THEMES, apply_theme
from aider.utils import GitTemporaryDirectory


def count(msg):
    if isinstance(msg, list):
        return sum(count(m) for m in msg)
    return len(msg["content"].split())


def turns(n, words=30):
    messages = []
    for i in range(n):
        messages.append(dict(role="user", content=f"ask{i} " + "u " * words))
        messages.append(dict(role="assistant", content=f"edit{i} " + "a " * words))
    return messages


def summarizer(max_tokens):
    model = mock.Mock()
    model.name = "m"
    model.token_count = count
    model.info = {"max_input_tokens": 4096}
    model.simple_send_with_retries.return_value = "short summary"
    return ChatSummary(model, max_tokens=max_tokens)


def test_summarize_keeps_recent_turns_verbatim():
    messages = turns(8)
    result = summarizer(200).summarize(messages)
    assert result[-4:] == messages[-4:]
    assert "short summary" in result[0]["content"]
    assert count(result) <= 200


def test_compact_summarizes_only_older_turns():
    messages = turns(3)
    result = summarizer(10_000).compact(messages)
    assert result[-4:] == messages[-4:]
    assert len(result) == 6


def test_oversized_recent_turns_are_summarized_too():
    result = summarizer(40).summarize(turns(3, words=100))
    assert count(result) <= 40


def test_server_down_message(monkeypatch):
    monkeypatch.delenv("OLLAMA_API_BASE", raising=False)
    with mock.patch.object(local_models.requests, "get", side_effect=requests.ConnectionError):
        message = local_models.server_down_message("ollama_chat/qwen3:14b")
    assert "ollama serve" in message and "127.0.0.1:11434" in message
    with mock.patch.object(local_models.requests, "get"):
        assert local_models.server_down_message("ollama_chat/qwen3:14b") is None
    assert local_models.server_down_message("gpt-4o") is None


def test_effort_override_lasts_one_message():
    model = Model("ollama_chat/qwen3:14b")
    model.set_reasoning_effort("auto")
    with model.one_off_reasoning_effort("low") as supported:
        assert supported
        model.apply_auto_reasoning_effort("redesign the whole architecture")
        assert model.get_reasoning_effort() == "low"
    assert model.get_reasoning_effort() == "auto"


def test_effort_command_rejects_bad_usage():
    io = InputOutput(pretty=False, yes=True)
    io.tool_error = mock.Mock()
    coder = mock.Mock()
    Commands(io, coder).cmd_effort("extreme do it")
    io.tool_error.assert_called_once()
    coder.run.assert_not_called()


def themed(*argv):
    parser = get_parser([], None)
    args = parser.parse_args(list(argv))
    apply_theme(args, parser)
    return args


def test_theme_supplies_defaults_only():
    args = themed("--theme", "high-contrast", "--tool-error-color", "#123456")
    assert args.tool_error_color == "#123456"
    assert args.user_input_color == "#FFFFFF"
    assert themed("--dark-mode").code_theme == "monokai"
    assert themed("--theme", "no-color").pretty is False
    explicit = themed("--theme", "dark", "--tool-error-color", "#FF2222")
    assert explicit.tool_error_color == "#FF2222"


def test_pretty_diff_shows_summary_then_highlighted_diff():
    with GitTemporaryDirectory():
        repo = git.Repo()
        Path("m.py").write_text("a = 1\n")
        repo.git.add("m.py")
        repo.git.commit("-m", "init")
        before = repo.head.commit.hexsha
        Path("m.py").write_text("a = 2\n")
        repo.git.commit("-am", "change")

        io = InputOutput(pretty=False, yes=True)
        io.print = mock.Mock()
        io.console = mock.Mock()
        coder = mock.Mock(pretty=True, commit_before_message=[before, None])
        coder.repo.repo = repo
        coder.repo.get_head_commit_sha.return_value = repo.head.commit.hexsha
        Commands(io, coder).raw_cmd_diff()

        assert "1 file changed" in io.print.call_args.args[0]
        assert "+a = 2" in io.console.print.call_args.args[0].code


def test_every_theme_sets_every_message_style():
    styles = {
        "user_input_color",
        "assistant_output_color",
        "tool_output_color",
        "tool_warning_color",
        "tool_error_color",
        "code_theme",
        "completion_menu_color",
        "completion_menu_bg_color",
        "completion_menu_current_color",
        "completion_menu_current_bg_color",
    }
    for name, theme in THEMES.items():
        assert set(theme) == styles, name


def test_typed_mode_flag_beats_configured_theme(monkeypatch, tmp_path):
    config = tmp_path / "conf.yml"
    config.write_text("theme: light")
    parser = get_parser([str(config)], None)
    args = parser.parse_args(["--dark-mode"])
    apply_theme(args, parser)
    assert args.code_theme == "monokai"
