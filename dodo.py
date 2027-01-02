import pyprojkit

__all__ = [
    # pyprojkit-all-start
    "task_sync",
    "task_init",
    "task_format",
    "task_analysis",
    "task_examples",
    "task_doc",
    "task_test",
    "task_badges",
    "task_preflight",
    "task_publish",
    "task_release",
    # pyprojkit-all-end
]

# pyprojkit-tasks-start
factory = pyprojkit.TaskFactory()
task_sync = factory.create_sync_task()
task_init = factory.create_init_task()
task_format = factory.create_format_task()
task_analysis = factory.create_analysis_task()
task_examples = factory.create_examples_task()
task_doc = factory.create_doc_task()
task_test = factory.create_test_task()
task_badges = factory.create_badges_task()
task_preflight = factory.create_preflight_task()
task_publish = factory.create_publish_task()
task_release = factory.create_release_task()
# pyprojkit-tasks-end
