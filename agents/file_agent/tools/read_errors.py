"""The sentence the file screens show when a table could not be read.

A pandas error quotes the cell or the column it choked on, which is the user's
own data, so the exception's text never reaches the page or the log. The user
fixes a broken CSV by hand, so the sentence still has to say what to look at:
a missing column by name, values that are not numbers, or a file that moved.
"""
import re

READ_FAILED = (
    "The file could not be read as a table. "
    "Check that it is a valid CSV or Excel file."
)

FILE_MOVED = "The file is no longer at that path."

# A column name worth naming back to the user: one short token, no spaces.
_PLAIN_KEY = re.compile(r"^[A-Za-z0-9_\-]{1,30}$")


def read_failure_sentence(error: Exception) -> str:
    """A short sentence the user can act on, in our own words."""
    if isinstance(error, FileNotFoundError):
        return FILE_MOVED
    if isinstance(error, KeyError):
        key = error.args[0] if error.args else ""
        if isinstance(key, str) and _PLAIN_KEY.match(key):
            return f"The file has no column named {key}."
        return READ_FAILED
    if isinstance(error, ValueError):
        return "Some values could not be read as numbers."
    return READ_FAILED
