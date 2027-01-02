# Example: Template notes

A number of helper classes are provided for facilitating development of extensions. See {obj}`trilium_alchemy.lib.extension_types` for a full list.

For example, to create a template called `Task`:

<!-- pyprojkit-example-start test="test/examples/test_docs.py::test_template" show="code" -->
```python
class Task(BaseTemplateNote):
    icon = "bx bx-task"
```
<!-- pyprojkit-example-end -->

This is equivalent to:

<!-- pyprojkit-example-start test="test/examples/test_docs.py::test_template_equivalent" show="code" -->
```python
@label("template")
@label("iconClass", "bx bx-task")
class Task(BaseDeclarativeNote):
    pass
```
<!-- pyprojkit-example-end -->
