"""Windows 本地入口。依赖放在临时目录，避免改动其他项目。"""
from pathlib import Path
import subprocess
import sys
import tempfile
import venv

root = Path(__file__).resolve().parent
env = Path(tempfile.gettempdir()) / "sxai-photo-lab"
python = env / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
if not python.exists():
    venv.create(env, with_pip=True)
probe = "import importlib.metadata as m; assert all(m.version(k) == v for k,v in (s.strip().split('==') for s in open('requirements.txt') if s.strip()))"
if subprocess.run([python, "-c", probe], cwd=root, stderr=subprocess.DEVNULL).returncode:
    subprocess.run([python, "-m", "pip", "install", "-r", "requirements.txt"], cwd=root, check=True)
try:
    sys.exit(subprocess.call([python, "demo.py", *sys.argv[1:]], cwd=root))
except KeyboardInterrupt:
    pass
