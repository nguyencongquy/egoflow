import os
from pathlib import Path
import socket
import subprocess
import sys

root=Path(__file__).resolve().parent.parent
with socket.socket() as server:
    server.bind(("127.0.0.1",0))
    port=server.getsockname()[1]
command=[sys.executable,"-B","-m","n1_02b","serve","--host","127.0.0.1","--port",str(port),
    "--db",str(root/"db/browser-audit.sqlite3")]
with (root/"logs/browser-server.log").open("ab") as log:
    env=os.environ.copy()
    env["N1_RESEARCH_DATA"]=str(root.parent/"G05-EgoFlow-Research-Integrated/demo/scenarios")
    pid=subprocess.Popen(command,cwd=root/"A",env=env,stdin=subprocess.DEVNULL,stdout=log,stderr=log,start_new_session=True).pid
print(port,pid)
