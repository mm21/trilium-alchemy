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

# for diagrams in docs; needs Java, which is preinstalled on GitHub's Ubuntu runners, and
# the name of the .jar must match the one in doc/conf.py
PLANTUML_STEP = {
    "name": "Install PlantUML",
    "run": """\
dir="$RUNNER_TEMP/plantuml"
jar="$dir/plantuml-mit-1.2026.6.jar"
mkdir -p "$dir"
curl -fsSL --retry 3 -o "$jar" https://github.com/plantuml/plantuml/releases/download/v1.2026.6/plantuml-mit-1.2026.6.jar
echo "5814ab31dd569f3772747c3a0c1b52fd3bf2996b8132c62d17006d758c2d3fe3  $jar" | sha256sum --check
echo "$dir" >> "$GITHUB_PATH"
""",
    "shell": "bash",
}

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
        apt_packages=("graphviz",),
        setup_steps=(PLANTUML_STEP,),
        preflight_workflow=PreflightWorkflowConfig(),
        release_workflow=ReleaseWorkflowConfig(),
        docs_workflow=DocsWorkflowConfig(),
    ),
    process_readme=True,
)
