"""Exercise a real local Uvicorn server and regression CLI without external services."""
import json, os, subprocess, sys, tempfile, time, urllib.request, socket
from pathlib import Path

with tempfile.TemporaryDirectory() as tmp:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0))
        port=sock.getsockname()[1]
    env={**os.environ,"EVAL_DB":str(Path(tmp)/"test.db"),"EVAL_SEED_DEMO":"1","EVAL_API_KEY":""}
    url=f"http://127.0.0.1:{port}"
    server=subprocess.Popen([sys.executable,"-m","uvicorn","evalscope.main:app","--host","127.0.0.1","--port",str(port)],env=env)
    try:
        for attempt in range(50):
            try:
                with urllib.request.urlopen(url+"/health",timeout=1) as r:
                    assert json.load(r)["status"]=="ok"
                break
            except OSError:
                time.sleep(.1)
        else: raise RuntimeError("Server not ready")
        for endpoint in ("/","/static/style.css","/static/app.js","/openapi.json","/api/runs","/api/observability"):
            with urllib.request.urlopen(url+endpoint) as r:
                assert r.status==200 and r.read()
        subprocess.run([sys.executable,"scripts/regression.py","--url",url],env=env,check=True)
        reverse=subprocess.run([sys.executable,"scripts/regression.py","--url",url,"--baseline","fixture-candidate","--candidate","fixture-baseline"],env=env,capture_output=True)
        assert reverse.returncode==1,reverse.stderr
        print("HTTP smoke passed; regression CLI returns 0 on improvement and 1 on regression.")
    finally:
        server.terminate()
        server.wait(timeout=10)
