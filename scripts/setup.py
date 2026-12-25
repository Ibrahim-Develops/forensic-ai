"""Installs Forensic AI. Safe to run again: it only adds what is missing.

    setup.bat                          normal installation
    setup.bat --runtime D:\\ForensicAI  put the large downloads in another folder
    setup.bat --cpu                    no NVIDIA graphics card (very slow drawing)
    setup.bat --skip-models            do not download the AI models
    setup.bat --yes                    do not ask before downloading

Only the standard library is used here, because nothing else is installed yet.
"""

import argparse
import os
import re
import secrets
import shutil
import string
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENV_FILE = ROOT / ".env"

TORCH = "torch==2.14.1"
TORCH_INDEX = {"gpu": "https://download.pytorch.org/whl/cu130", "cpu": "https://download.pytorch.org/whl/cpu"}
SPACY_MODEL = ("https://github.com/explosion/spacy-models/releases/download/"
               "en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl")


def say(text: str) -> None:
    print(f"\n== {text}", flush=True)


def run(*command: str | Path, cwd: Path = ROOT, env: dict[str, str] | None = None) -> None:
    result = subprocess.run([str(c) for c in command], cwd=cwd, env={**os.environ, **(env or {})})
    if result.returncode:
        sys.exit(f"\nSetup stopped: this command failed.\n  {' '.join(map(str, command))}\n"
                 "Check the messages above, then run setup.bat again. It continues where it stopped.")


# --------------------------------------------------------------------------
# .env
# --------------------------------------------------------------------------
def read_env() -> dict[str, str]:
    values = {}
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                key, value = line.split("=", 1)
                values[key.strip()] = value.strip()
    return values


def set_env(key: str, value: str) -> None:
    text = ENV_FILE.read_text(encoding="utf-8")
    ENV_FILE.write_text(re.sub(rf"(?m)^{key}=.*$", lambda _: f"{key}={value}", text), encoding="utf-8")


def readable_password() -> str:
    letters = "".join(c for c in string.ascii_letters if c not in "lIO")
    return "".join(secrets.choice(letters) for _ in range(10)) + f"-{secrets.randbelow(9000) + 1000}"


def make_env(runtime: str | None) -> Path:
    """Create .env with fresh secrets and return the folder for the large downloads."""
    if not ENV_FILE.exists():
        shutil.copyfile(ROOT / ".env.example", ENV_FILE)
        set_env("JWT_SECRET", secrets.token_urlsafe(48))
        set_env("PG_PASSWORD", secrets.token_urlsafe(24))
        set_env("ADMIN_PASSWORD", readable_password())
        print("Created .env with new secrets. It holds the first administrator's password.")
    if runtime:
        set_env("RUNTIME_DIR", Path(runtime).resolve().as_posix())
    return Path(read_env().get("RUNTIME_DIR") or ROOT / "runtime")


# --------------------------------------------------------------------------
# Steps
# --------------------------------------------------------------------------
def has_nvidia_card() -> bool:
    if not shutil.which("nvidia-smi"):
        return False
    return subprocess.run(["nvidia-smi", "-L"], capture_output=True).returncode == 0


def venv_python(runtime: Path) -> Path:
    folder = runtime / "venv"
    return folder / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def has_package(python: Path, module: str) -> bool:
    check = f"import importlib.util, sys; sys.exit(importlib.util.find_spec({module!r}) is None)"
    return subprocess.run([str(python), "-c", check]).returncode == 0


def install_python_packages(runtime: Path, cpu: bool) -> Path:
    python = venv_python(runtime)
    if not python.exists():
        say("Creating the Python environment")
        runtime.mkdir(parents=True, exist_ok=True)
        run(sys.executable, "-m", "venv", runtime / "venv")
        run(python, "-m", "pip", "install", "--upgrade", "pip")

    # pip unpacks large files in the temporary folder, so keep that on the same drive
    tmp = runtime / "tmp"
    tmp.mkdir(exist_ok=True)
    env = {"TMP": str(tmp), "TEMP": str(tmp)}
    pip = (python, "-m", "pip", "install", "--no-cache-dir")
    if not has_package(python, "torch"):
        kind = "cpu" if cpu else "gpu"
        say(f"Installing PyTorch ({kind.upper()} build, {'0.3' if cpu else '3'} GB)")
        run(*pip, TORCH, "--index-url", TORCH_INDEX[kind], env=env)
    say("Installing the Python packages")
    run(*pip, "-r", ROOT / "backend" / "requirements.txt", env=env)
    if not has_package(python, "en_core_web_sm"):
        run(*pip, SPACY_MODEL, env=env)
    shutil.rmtree(tmp, ignore_errors=True)
    return python


def install_models(python: Path, ask: bool) -> None:
    script = ROOT / "scripts" / "download_models.py"
    if subprocess.run([str(python), str(script), "--check"], capture_output=True).returncode == 0:
        print("\nThe AI models are already downloaded.")
        return
    say("AI models")
    print("Stable Diffusion 1.5, DreamShaper 8 and ControlNet Scribble: about 5 GB from huggingface.co.\n"
          "Licence: CreativeML Open RAIL-M and OpenRAIL. They allow this use but forbid harmful uses,\n"
          "such as discriminating against people or groups.")
    if ask and input("Download them now? [Y/n] ").strip().lower() not in ("", "y", "yes"):
        print("Skipped. Run setup.bat again to download them.")
        return
    run(python, script)


def build_frontend() -> None:
    frontend = ROOT / "frontend"
    if (frontend / "dist" / "index.html").exists():
        print("The web interface is already built.")
        return
    npm = shutil.which("npm")
    if not npm:
        sys.exit("Node.js 22.22 or newer is needed to build the web interface. "
                 "Install it from https://nodejs.org and run setup.bat again.")
    say("Building the web interface")
    run(npm, "ci", cwd=frontend)
    run(npm, "run", "build", cwd=frontend)


def main() -> None:
    parser = argparse.ArgumentParser(description="Install Forensic AI")
    parser.add_argument("--runtime", help="folder for the Python environment and the AI models")
    parser.add_argument("--cpu", action="store_true", help="install without NVIDIA graphics card support")
    parser.add_argument("--skip-models", action="store_true", help="do not download the AI models")
    parser.add_argument("--yes", action="store_true", help="do not ask before downloading")
    options = parser.parse_args()

    if not (3, 11) <= sys.version_info[:2] <= (3, 13):
        sys.exit(f"Python 3.11, 3.12 or 3.13 is needed, but this is {sys.version.split()[0]}.")

    runtime = make_env(options.runtime)
    print(f"Large downloads go to: {runtime}")
    cpu = options.cpu or not has_nvidia_card()
    if cpu:
        print("No NVIDIA graphics card will be used. One sketch then takes many minutes.")

    python = install_python_packages(runtime, cpu)
    if not options.skip_models:
        install_models(python, ask=not options.yes)
    build_frontend()

    say("Finished")
    print("Start the system with start.bat. The first administrator's email and password are in the .env file\n"
          "(ADMIN_EMAIL and ADMIN_PASSWORD). You choose your own password at the first sign-in.")


if __name__ == "__main__":
    main()
