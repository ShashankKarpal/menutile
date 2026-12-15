"""Tests for the interpreter lookup in scripts/install.sh: the installer asks
uv for a uv-managed Python 3.14 only (`uv python find 3.14 --managed-python
--system`), never a Homebrew or system one that `uv python find` may also
return, and never an active virtual environment: that one uv returns even with
--managed-python, unless --system is there too.

Runs the real installer with a fake `uv` first on PATH that records its
arguments and finds nothing, and with HOME in a temp dir, so the installer
stops at "no uv-managed Python 3.14" before it touches anything. Standard
library only.

    ~/.menutile-venv/bin/python3 -m unittest discover -s tests -v
"""
import os
import subprocess
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(REPO, "scripts", "install.sh")

FAKE_UV = """#!/bin/bash
printf '%s\\n' "$*" >> "$UV_ARGS_LOG"
if [ "$*" = "python find --help" ]; then
  echo "      --managed-python       Require use of uv-managed Python versions"
  exit 0
fi
exit 1
"""

# A uv from before --managed-python existed: its help lacks the flag and it
# rejects the flag as an unknown argument.
OLD_UV = """#!/bin/bash
printf '%s\\n' "$*" >> "$UV_ARGS_LOG"
if [ "$*" = "python find --help" ]; then
  echo "      --python-preference <PYTHON_PREFERENCE>"
  exit 0
fi
case " $* " in *" --managed-python "*) echo "error: unexpected argument '--managed-python' found" >&2; exit 2 ;; esac
exit 1
"""


# Answers as uv 0.13.15 does when VIRTUAL_ENV is set: the environment's own
# python, unless --system asks for an installed one. Here none is installed,
# so the installer still stops before it touches anything.
VENV_UV = """#!/bin/bash
printf '%s\\n' "$*" >> "$UV_ARGS_LOG"
if [ "$*" = "python find --help" ]; then
  echo "      --managed-python       Require use of uv-managed Python versions"
  exit 0
fi
case " $* " in
  *" --system "*) exit 2 ;;
  *" python find "*) [ -z "$VIRTUAL_ENV" ] || { echo "$VIRTUAL_ENV/bin/python"; exit 0; } ;;
esac
exit 1
"""


class InstallerPython(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = os.path.join(self.tmp.name, "home")
        self.bin = os.path.join(self.tmp.name, "bin")
        os.mkdir(self.home)
        os.mkdir(self.bin)
        self.log = os.path.join(self.tmp.name, "uv-args.log")
        # Should a run ever get past the lookup, it must not reach launchd.
        self._stub("launchctl", "#!/bin/bash\nexit 1\n")
        self._fake_uv(FAKE_UV)
        self.tile = os.path.join(self.tmp.name, "tile.sh")
        with open(self.tile, "w") as f:
            f.write("#!/bin/sh\necho ok\n")
        os.chmod(self.tile, 0o755)

    def _stub(self, name, text):
        path = os.path.join(self.bin, name)
        with open(path, "w") as f:
            f.write(text)
        os.chmod(path, 0o755)

    def _fake_uv(self, text):
        self._stub("uv", text)

    def _run(self, **extra):
        env = {k: v for k, v in os.environ.items()
               if not k.startswith("UV_")
               and k not in ("PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV")}
        env.update(HOME=self.home, PATH=self.bin + ":/usr/bin:/bin", UV_ARGS_LOG=self.log,
                   **extra)
        return subprocess.run(["/bin/bash", SCRIPT, "--name", "Lookup Test",
                               "--script", self.tile],
                              capture_output=True, text=True, env=env,
                              cwd=self.tmp.name, timeout=60)

    def test_asks_uv_for_a_managed_python_only(self):
        out = self._run()
        self.assertEqual(out.returncode, 1, out.stdout + out.stderr)
        self.assertIn("no uv-managed Python 3.14", out.stderr)
        with open(self.log) as f:
            finds = [line.split() for line in f
                     if line.startswith("python find") and "--help" not in line]
        self.assertEqual(len(finds), 1, finds)
        self.assertEqual(finds[0][:3], ["python", "find", "3.14"])
        self.assertIn("--managed-python", finds[0])
        self.assertIn("--system", finds[0])

    def test_an_active_virtual_environment_is_not_the_interpreter(self):
        self._fake_uv(VENV_UV)
        venv = os.path.join(self.tmp.name, "venv")
        os.makedirs(os.path.join(venv, "bin"))
        python = os.path.join(venv, "bin", "python")
        with open(python, "w") as f:
            f.write("#!/bin/bash\nexit 1\n")
        os.chmod(python, 0o755)
        out = self._run(VIRTUAL_ENV=venv)
        self.assertEqual(out.returncode, 1, out.stdout + out.stderr)
        self.assertIn("no uv-managed Python 3.14", out.stderr)
        self.assertNotIn(venv, out.stdout + out.stderr)
        self.assertEqual(os.listdir(self.home), [])

    def test_a_uv_too_old_for_the_flag_is_named(self):
        self._fake_uv(OLD_UV)
        out = self._run()
        self.assertEqual(out.returncode, 1, out.stdout + out.stderr)
        self.assertIn("upgrade uv", out.stderr)
        self.assertNotIn("uv python install 3.14", out.stderr)
        self.assertEqual(os.listdir(self.home), [])

    def test_stops_before_touching_home(self):
        self._run()
        self.assertEqual(os.listdir(self.home), [])


if __name__ == "__main__":
    unittest.main()
