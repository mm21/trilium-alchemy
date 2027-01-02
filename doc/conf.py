"""
Configuration file for the Sphinx documentation builder.

See: https://www.sphinx-doc.org/en/master/usage/configuration.html
"""

import importlib
import os
import shutil
import tomllib
from pathlib import Path

from autodoc2.sphinx.utils import get_database
from sphinx.application import Sphinx

ROOT_PATH = Path(__file__).resolve().parents[1]

PLANTUML_JAR = "plantuml-mit-1.2026.6.jar"

# -- Project information -------------------------------------------------------

project = "TriliumAlchemy"
copyright = "2023-2024, mm21"
author = "mm21"
release = tomllib.loads((ROOT_PATH / "pyproject.toml").read_text())["project"][
    "version"
]

# -- General configuration -----------------------------------------------------

# pyprojkit-general-start
default_role = "any"
toc_object_entries_show_parents = "hide"
# pyprojkit-general-end

keep_warnings = True

extensions = [
    # pyprojkit-extensions-start
    "myst_parser",
    "pyprojkit.sphinx",
    "sphinx.ext.githubpages",
    "sphinx.ext.intersphinx",
    "sphinx_better_fieldlist",
    "sphinx_copybutton",
    # pyprojkit-extensions-end
    "sphinx.ext.todo",
    "sphinxcontrib.plantuml",
    "sphinxcontrib.typer",
]

myst_enable_extensions = [
    # pyprojkit-myst-extensions-start
    "attrs_inline",
    "colon_fence",
    "fieldlist",
    # pyprojkit-myst-extensions-end
]

suppress_warnings = ["myst.header"]

todo_include_todos = True
todo_link_only = True

# pyprojkit-autodoc2-start
autodoc2_packages = [
    "../src/trilium_alchemy",
]
autodoc2_render_plugin = "pyprojkit.sphinx.MystRenderer"
autodoc2_output_dir = "api"
autodoc2_index_template = None
autodoc2_skip_module_regexes = [r".*\._.*"]
autodoc2_hidden_objects = ["dunder", "private"]
autodoc2_class_inheritance = True
autodoc2_docstrings = "all"
# pyprojkit-autodoc2-end

intersphinx_mapping = {
    "python": ("https://docs.python.org/3", None),
}

plantuml_jar = shutil.which(PLANTUML_JAR, os.F_OK | os.R_OK)
graphvizdot = shutil.which("dot")
assert plantuml_jar is not None, f"{PLANTUML_JAR} not found on PATH"
assert graphvizdot is not None, "dot (Graphviz) not found on PATH"

plantuml = f'java -jar "{plantuml_jar}" -graphvizdot "{graphvizdot}"'
plantuml_output_format = "svg_img"

# -- Options for HTML output ---------------------------------------------------

# pyprojkit-html-start
html_baseurl = "https://mm21.github.io/trilium-alchemy/"
html_theme = "furo"
html_title = f"{project} {release}"
html_static_path = ["_static"]
# pyprojkit-html-end

html_theme_options = {
    "light_logo": "logo-light.svg",
    "dark_logo": "logo-dark.svg",
}

# -- Custom config -------------------------------------------------------------


def add_decorator_docs(app: Sphinx):
    """
    Append descriptions of attributes and children added by decorators, such as
    `@label`, to the docstrings of declarative notes. These are only known at runtime,
    so they can't be found by autodoc2's static analysis.
    """
    heading = "*Added by decorators:*"
    db = get_database(app.env)

    for module in db.get_by_type("module"):
        for item in db.get_children(module["full_name"], {"class"}):
            name = item["full_name"].rpartition(".")[2]
            if name.startswith("_") or heading in item["doc"]:
                continue
            cls = getattr(importlib.import_module(module["full_name"]), name)
            if descriptions := getattr(cls, "_decorator_doc", None):
                item["doc"] += "\n\n".join(["", heading, "\n".join(descriptions)])


def setup(app: Sphinx):
    # run after autodoc2 has analyzed the package
    app.connect("builder-inited", add_decorator_docs, priority=900)
