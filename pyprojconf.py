from dataclasses import replace

from pyprojkit import (
    DocsWorkflowConfig,
    GitHubConfig,
    PreflightWorkflowConfig,
    ProjectConfig,
    PythonVersions,
    ReleaseWorkflowConfig,
    RequiresPython,
    SphinxConfig,
    TestConfig,
    create_recommended_tools,
)

config = ProjectConfig(
    packages="trilium_alchemy",
    description="Python SDK and CLI toolkit for Trilium Notes",
    requires_python=RequiresPython((3, 12)),
    pinned_python=PythonVersions(3, (12, 14)),
    tools=replace(
        create_recommended_tools(),
        sphinx=SphinxConfig.create_recommended(),
        # tests share a Trilium server and delete its notes
        test=replace(TestConfig.create_recommended(), parallel_safe=False),
    ),
    typed=True,
    python_version_file=True,
    uv_build_backend=True,
    github=GitHubConfig(
        repo="mm21/trilium-alchemy",
        preflight_workflow=PreflightWorkflowConfig(),
        release_workflow=ReleaseWorkflowConfig(),
        docs_workflow=DocsWorkflowConfig(),
    ),
    process_readme=True,
)
