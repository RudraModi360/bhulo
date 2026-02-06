import subprocess
import sys
import os
import time

log_file = r"C:\Users\rudra\.nanobot\logs\gateway.log"
print(f"Opening log file: {log_file}")
log_fd = open(log_file, "a", encoding="utf-8")

cmd = [sys.executable, "-m", "nanobot_core.cli", "gateway"]
print(f"Running command: {' '.join(cmd)}")

proc = subprocess.Popen(
    cmd,
    stdout=log_fd,
    stderr=log_fd,
    stdin=subprocess.DEVNULL,
    cwd=os.getcwd(),
    env=os.environ.copy()
)

print(f"Process started with PID: {proc.pid}")
time.sleep(5)
ret = proc.poll()
if ret is not None:
    print(f"Process exited immediately with code: {ret}")
else:
    print("Process still running after 5 seconds.")
    proc.terminate()
