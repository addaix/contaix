"""
General utilities for contaix

This module provides core utility functions used throughout the contaix package, including:
- File path handling (fullpath)
- URL detection and content retrieval (is_url, url_to_contents)
- File saving utilities (save_to_file_and_return_file)
- Basic helper functions (identity)

``is_url`` and ``save_to_file_and_return_file`` are those of ``dn.util``, imported on first
use: importing ``dn`` loads the notebook tooling, which takes seconds.
"""

import os
import functools
import inspect
from typing import Optional
import requests

# Re-export selected names from scraped at the contaix namespace level.
# These are loaded lazily because scraped pulls in hubcap, which raises
# OSError at import time when GITHUB_TOKEN is unset. Lazy resolution lets
# `import contaix` succeed without a token; the OSError surfaces only when
# a caller actually touches one of these functions.
_SCRAPED_REEXPORTS = (
    "markdown_of_site",
    "download_site",
    "scrape_multiple_sites",
    "acquire_content",
)
_DN_REEXPORTS = ("is_url", "save_to_file_and_return_file")


def __getattr__(name):
    if name in _DN_REEXPORTS:
        import dn.util

        return getattr(dn.util, name)
    if name in _SCRAPED_REEXPORTS:
        import scraped

        return getattr(scraped, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__():
    return sorted([*globals(), *_DN_REEXPORTS, *_SCRAPED_REEXPORTS])


def identity(x):
    """
    Returns the input unchanged.

    Args:
        x: Any input

    Returns:
        The input unchanged
    """
    return x


def fullpath(path: str) -> str:
    """
    Returns the full path of the given path.

    Args:
        path (str): The path to convert to a full path.

    Returns:
        str: The full path.

    Example:

    >>> fullpath('~/Downloads')  # doctest: +SKIP
    '/home/user/Downloads'

    >>> fullpath('.')  # doctest: +SKIP
    '/home/user/python_projects/aix/aix'

    """
    return os.path.abspath(os.path.expanduser(path))


DFLT_URL_TO_CONTENTS_KIND = "binary"
DFLT_URL_TO_CONTENTS_TIMEOUT = 10  # seconds


def url_to_contents(
    url: str,
    *,
    kind=DFLT_URL_TO_CONTENTS_KIND,
    timeout: int = DFLT_URL_TO_CONTENTS_TIMEOUT,
) -> Optional[bytes]:
    """
    Fetch the content from a URL.

    Args:
        url (str): The URL to fetch.
        kind (str): The kind of content to fetch ('text', 'binary', or 'response'). Defaults to 'binary'.
        timeout (int): Timeout for the request in seconds. Default is 10 seconds.

    Returns:
        Optional[bytes]: The content of the URL if successful, None otherwise.
    """
    response = requests.get(url, timeout=timeout)
    response.raise_for_status()  # Raise an error for bad responses
    if kind in {"text", "str"}:
        return response.text
    elif kind in {"binary", "bytes"}:
        return response.content
    elif kind == "response":
        return response
    else:
        raise ValueError("Invalid kind. Use 'text', 'binary', or 'response'.")


def source_first_arg_from_clipboard_if_none(func):
    """Decorator that sources a `string` argument from the clipboard when it's
    None and copies the function's return value back to the clipboard when the
    keyword argument `copy_to_clipboard` is truthy.

    The wrapped function must accept a parameter named `string`. It may also
    accept a keyword-only parameter named `copy_to_clipboard` (default True).
    """

    sig = inspect.signature(func)

    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        bound = sig.bind_partial(*args, **kwargs)

        # If the function declares a `string` parameter and it is None,
        # attempt to paste from the clipboard. Let ImportError propagate for
        # the paste operation to match previous behavior.
        if "string" in sig.parameters:
            if bound.arguments.get("string") is None:
                import pyperclip

                bound.arguments["string"] = pyperclip.paste()

        # Call the original function with the bound arguments
        result = func(**bound.arguments)

        # Determine whether to copy result to clipboard. Prefer the provided
        # argument, else fall back to the function's default if available.
        if "copy_to_clipboard" in sig.parameters:
            copy = bound.arguments.get(
                "copy_to_clipboard", sig.parameters["copy_to_clipboard"].default
            )
        else:
            copy = True

        if copy:
            try:
                import pyperclip

                pyperclip.copy(result)
            except ImportError:
                print(
                    "pyperclip module not found (pip install pyperclip) so can't copy to clipboard"
                )

        return result

    return wrapper


@source_first_arg_from_clipboard_if_none
def remove_improperly_double_newlines(
    string: str | None,
    *,
    copy_to_clipboard=True,  # Note: Yes, it's used, but obfuscated by the decorator
) -> str:
    r"""Remove improperly double newlines from a string.

    Delegates to ``dn.repair.remove_improperly_double_newlines`` for the pure
    transform, adding clipboard integration via the decorator.

    Args:
        string (str): The input string.

    Returns:
        str: The string with improperly double newlines removed.

    Example:

    >>> text = "This is a test.\n\nThis should be one newline.\n  \nThis too."
    >>> result = remove_improperly_double_newlines(text, copy_to_clipboard=False)
    >>> assert result == 'This is a test.\n\nThis should be one newline.\nThis too.'

    """
    from dn.repair import remove_improperly_double_newlines as _pure_remove

    return _pure_remove(string)
