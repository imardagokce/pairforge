"""Color themes. A theme only supplies defaults: explicit --*-color options win."""

THEMES = {
    "dark": dict(
        user_input_color="#32FF32",
        tool_error_color="#FF3333",
        tool_warning_color="#FFFF00",
        assistant_output_color="#00FFFF",
        code_theme="monokai",
    ),
    "light": dict(
        user_input_color="green",
        tool_error_color="red",
        tool_warning_color="#FFA500",
        assistant_output_color="blue",
        code_theme="default",
    ),
    # Pure, widely separated colors; errors and warnings avoid a red/green only contrast
    "high-contrast": dict(
        user_input_color="#FFFFFF",
        tool_output_color="#FFFFFF",
        tool_error_color="#FF00FF",
        tool_warning_color="#FFFF00",
        assistant_output_color="#00FFFF",
        code_theme="github-dark",
    ),
}
CHOICES = [*THEMES, "no-color"]


def apply_theme(args, parser):
    name = args.theme
    if not name:
        name = "light" if args.light_mode else "dark" if args.dark_mode else None
    if name == "no-color":
        args.pretty = False
        return
    for option, value in THEMES.get(name, {}).items():
        if getattr(args, option) == parser.get_default(option):
            setattr(args, option, value)
