import subprocess
import sys
from pathlib import Path


project_dir = Path(__file__).resolve().parent
report_path = project_dir / "data/private/review_report.json"

scripts = ["observe.py", "planner.py", "execute.py"]

for script in scripts:
    if script == "planner.py":
        report_path.unlink(missing_ok=True)

    print(f"\nRunning {script}...", flush=True)

    subprocess.run(
        [sys.executable, str(project_dir / script)],
        cwd=project_dir,
        check=True
    )

    if script == "planner.py" and not report_path.exists():
        raise RuntimeError(
            "The planner did not create a new review report."
        )

print("\nWorkflow completed.")