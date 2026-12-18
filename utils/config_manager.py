"""Update one variable in the env file the app actually loads.

Writes go through utils.env_store, which validates the key and the value and
replaces the file atomically. Before, this module wrote the file line by line
in place, so a value containing a newline could add a second variable of its
own, and an interrupted write could truncate a file that holds every
integration credential.
"""


def update_env_variable(key, value, file_path=None):
    """Sets one variable in the env file and in this process's environment."""
    from utils.env_store import env_path, write_values

    return write_values({key: value}, path=file_path or env_path())
