"""Compatibility alias for the old import path.

The document parsers live in agents.file_agent.tools.libs, but older code
imports them as agents.file_agent.libs.* (missing "tools"). Setting __path__
on this module makes Python resolve its subpackages from the real directory.
"""
import os as _os

__path__ = [_os.path.join(_os.path.dirname(__file__), "tools", "libs")]
