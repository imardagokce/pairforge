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
    # Options that took their default: not given on the command line, env or a config file
    defaulted = parser.get_source_to_settings_dict().get("defaults", {})
    for option, value in THEMES.get(name, {}).items():
        default = parser.get_default(option)
        flag = "--" + option.replace("_", "-")
        if getattr(args, option) == default and (default is None or flag in defaulted):
            setattr(args, option, value)
