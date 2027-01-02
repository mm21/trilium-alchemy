# Developer guide

Contributions are welcome, but please reach out first so work can be coordinated. This guide will walk you through setting up your environment and running tests.

## Setup

Ensure that [uv](https://docs.astral.sh/uv/) is installed before proceeding. On macOS and Linux:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

On Windows:

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

See the [installation docs](https://docs.astral.sh/uv/getting-started/installation/) for other methods.

### Installation

First, clone the repository:

```bash
git clone https://github.com/mm21/trilium-alchemy.git
cd trilium-alchemy
```

Install the dependencies (the `dev` dependency group is included by default):

```bash
uv sync
```

This creates a virtual environment in `.venv`. Either activate it:

```bash
source .venv/bin/activate
```

or prefix commands with `uv run` (e.g. `uv run pytest`, `uv run doit`) to run them in the environment without activating it.

### Environment

Tests need a Trilium server. By default, a disposable instance is started using [docker](https://docs.docker.com/get-started/get-docker/) and removed afterward, so no setup is needed besides installing docker.

To use your own instance instead, copy `.env.example` to `.env` in the root folder and fill in all of the variables. `test_db` restarts the instance using `docker compose`, so it's expected to be the one from `docker-compose.yaml`.

## Command-line targets

There are a number of `doit` tasks to facilitate development workflows. Targets are generated in a corresponding folder under the top-level `__out__` folder (e.g. `__out__/doc/html`).

Simply run `doit` with the corresponding task name:

- `sync`: Updates files generated from `pyprojconf.py`, such as parts of `pyproject.toml` and `README.md`
- `format`: Runs formatters: `ruff`, `docfmt`, `toml-sort`
- `examples`: Updates examples in `README.md` and documentation from testcases in `test/examples/test_docs.py`
- `doc`: Builds HTML documentation; requires Graphviz, Java, and the PlantUML `.jar` named in `doc/conf.py` on the `PATH`
- `analysis`: Runs `mypy` and `pyright`
- `test`: Runs tests and generates coverage reports (HTML, XML, `.coverage`)
- `badges`: Parses test reports and updates coverage badge
- `preflight`: Runs all of the above, and tests with each supported Python version

For example, to run all tests and generate reports, run `doit test`.

## Running tests

```{warning}
If using your own Trilium instance, please use a separate, "disposable" one to run the tests. Running the full suite creates and deletes 100+ notes within a short amount of time, cluttering your database. Additionally there is the potential to expose bugs (in either TriliumAlchemy or Trilium itself), however unlikely, which could corrupt your data.

The runner will detect existing notes and require you to pass `--clobber` if you want it to proceed running tests, acknowledging existing data may be inadvertently deleted if e.g. there is such a bug.
```

Run `pytest` followed by an optional path/test filter, e.g.:

```bash
pytest test/note/test_note.py::test_create
```

## Developing tests

### Fixtures

To get a new {obj}`Session` and a new {obj}`Note` for testing, simply create a test (function starting with `test`) which takes arguments called `session` and `note` respectively. For example:

```python
def test_create(session: Session, note: Note): ...
```

Here a new {obj}`Session` will be created, along with a new {obj}`Note`. The note is automatically deleted after the test exits.

Fixtures use ETAPI requests directly to avoid relying on the code under test.

### Markers

Markers are useful to configure certain things about the created {obj}`Note` under test, e.g. which attributes it has. For example, `test/attribute/test_accessors.py::test_index_del` uses such a marker to create an attribute in order to test deleting it.

```python
@mark.attribute("label1")
def test_index_del(session: Session, note: Note):
    assert note["label1"] == ""
    ...
```
