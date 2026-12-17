"""Python library and command line tool that builds Lambda Feedback sets (JSON/ZIP) from LaTeX, Markdown or Word files, or directly from Python.

Agents: run `in2lambda --guide`, or call `in2lambda.main.guide()`, and follow it before building a set.
"""

import beartype
import click
import panflute
import rich_click
from beartype.claw import beartype_this_package
from rich.traceback import install

beartype_this_package()
# TODO: Automate suppresion list for third party modules
# See: https://rich.readthedocs.io/en/stable/traceback.html#suppressing-frames
install(show_locals=True, suppress=[panflute, click, rich_click, beartype])
