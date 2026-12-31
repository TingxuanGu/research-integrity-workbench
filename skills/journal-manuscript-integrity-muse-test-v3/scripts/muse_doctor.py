"""Check the local toolchain. The optional server check has no manuscript input."""
import argparse
from importlib import metadata
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


def local():
    errors = []
    if sys.version_info[:2] != (3, 12):
        errors.append("Use the tested Python 3.12 interpreter")
    if os.name != "posix":
        errors.append("Use a POSIX workspace with owner-only permissions")
    for line in (HERE.parent / "requirements.txt").read_text().splitlines():
        if "==" not in line or line.startswith("#"):
            continue
        name, version = line.strip().split("==")
        try:
            if metadata.version(name) != version:
                errors.append("Expected " + line)
        except metadata.PackageNotFoundError:
            errors.append("Missing " + line)
    for prog in ("pdftotext", "tesseract"):
        if not shutil.which(prog):
            errors.append("Missing " + prog)
    if shutil.which("tesseract"):
        try:
            langs = subprocess.run(["tesseract", "--list-langs"], capture_output=True,
                                   text=True, timeout=15, check=True).stdout.split()
            if "eng" not in langs:
                errors.append("Missing Tesseract English (eng) data")
            if "chi_sim" not in langs:
                print("Optional chi_sim missing. Review Chinese labels manually.")
        except (OSError, subprocess.SubprocessError):
            errors.append("Cannot list Tesseract languages")
    return errors


def server():
    from muse_run import server_command, target
    hints = {
        "platform": "Use a Linux server",
        "device": "Check nvidia-smi and MUSE_GPU_INDEX",
        "capacity": "Selected GPU reports less than 70 GiB",
        "temperature": "Wait for the selected GPU to cool below 53 C",
        "busy": "Selected GPU in use. Wait for an idle device",
        "binary": "Check MUSE_OLLAMA_BIN and execute permission",
        "models": "Check MUSE_MODELS_DIR and read permission",
        "resident": "Resident service has loaded models. Wait for it to become idle",
        "service": "Cannot verify local Ollama service on port 11434",
        "shm": "Private temporary directory unavailable in /dev/shm",
    }
    try:
        result = subprocess.run(server_command("doctor", target()), timeout=40,
                                capture_output=True, text=True, stdin=subprocess.DEVNULL)
        event = json.loads(result.stdout)
        if result.returncode == 0 and event.get("event") == "available":
            print("Server prerequisites ready. Model loading requires the synthetic run.")
            return []
        return [hints.get(event.get("reason"), "Server verification failed")]
    except (ValueError, OSError, subprocess.SubprocessError):
        return ["Check local SSH configuration, host identity, server Python and GPU settings"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--server", action="store_true", help="Explicit SSH probe without loading a model")
    args = parser.parse_args()
    errors = local()
    if not errors:
        print("Local prerequisites ready. Run the offline integration tests next.")
        if args.server:
            errors.extend(server())
    for error in errors:
        print(error, file=sys.stderr)
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
