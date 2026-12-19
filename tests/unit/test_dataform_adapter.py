import subprocess
from pathlib import Path
from unittest.mock import patch

from odcs_control.adapters.dataform_adapter import DataformAdapter


def test_repository_dataform_cli_is_used_when_not_on_path(tmp_path: Path) -> None:
    project_dir = tmp_path / "dataform"
    project_dir.mkdir()
    executable = tmp_path / "node_modules" / ".bin" / "dataform"
    executable.parent.mkdir(parents=True)
    executable.touch()
    completed = subprocess.CompletedProcess(("dataform", "compile"), 0, "compiled", "")

    with (
        patch("odcs_control.adapters.dataform_adapter.shutil.which", return_value=None),
        patch(
            "odcs_control.adapters.dataform_adapter.subprocess.run", return_value=completed
        ) as run,
    ):
        result = DataformAdapter(project_dir).compile()

    assert result.succeeded
    assert run.call_args.args[0] == (str(executable), "compile")
    assert run.call_args.kwargs["cwd"] == project_dir
