"""Small, predictable parser for mirror/leech command arguments.

Unlike the legacy generic parser, this parser treats negative Telegram chat IDs
as values and keeps positional URLs separate from option values.
"""
from re import fullmatch
from shlex import split as shlex_split


_BOOL_OPTIONS = {
    "-e", "-extract", "-uz", "-unzip",
    "-z", "-zip",
    "-s", "-select",
    "-j", "-join",
}

_OPTIONAL_VALUE_FLAGS = {"-d", "-seed", "-b", "-bulk"}
def parse_mirror_args(command_line, defaults):
    """Parse one /mirror or /leech command line into a fresh argument dict."""
    args = dict(defaults)
    tokens = shlex_split(command_line or "")
    if not tokens:
        return args

    known_options = set(args) - {"link"}
    positional = []
    index = 1  # Skip /mirror or /leech.

    while index < len(tokens):
        token = tokens[index]

        if token not in known_options:
            positional.append(token)
            index += 1
            continue

        if token in _BOOL_OPTIONS:
            args[token] = True
            index += 1
            continue

        if token in _OPTIONAL_VALUE_FLAGS:
            value = tokens[index + 1] if index + 1 < len(tokens) else ""
            if token in {"-d", "-seed"}:
                has_value = bool(
                    fullmatch(r"\d+(?:\.\d+)?(?::\d+(?:\.\d+)?)?", value)
                )
            else:
                has_value = bool(fullmatch(r"\d*(?::\d*)?", value))
            if has_value:
                args[token] = value
                index += 2
            else:
                args[token] = True
                index += 1
            continue

        # Each value option consumes exactly one token. Quote values containing
        # spaces; this prevents a following URL from being swallowed as an option.
        if index + 1 < len(tokens) and tokens[index + 1] not in known_options:
            args[token] = tokens[index + 1]
            index += 2
        else:
            args[token] = ""
            index += 1

    args["link"] = " ".join(positional)
    return args
