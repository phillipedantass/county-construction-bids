import subprocess, sys
from pathlib import Path
root = Path(__file__).resolve().parent.parent
p = subprocess.run([sys.executable, '-m', 'unittest', 'discover', '-s', 'tests', '-q'], cwd=root)
sys.exit(p.returncode)
