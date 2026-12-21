import json
import os
import secrets
import threading
from pathlib import Path
from fastapi import FastAPI, Depends, HTTPException, Header, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from .models import Dataset, RunRequest, TraceInput
from .providers import available
from .storage import Store
from .service import execute, compare, uid, now
from .metrics import aggregate

ROOT = Path(__file__).parent

def create_app(db_path=None, seed=None, api_key=None):
    store = Store(db_path or os.getenv("EVAL_DB", "data/evalscope.db"))
    key = os.getenv("EVAL_API_KEY", "") if api_key is None else api_key
    lock = threading.Lock()
    builtin = json.loads((ROOT/"data/support.json").read_text())
    Dataset.model_validate({k:v for k,v in builtin.items() if k!="id"})
    store.put_dataset(builtin, ignore=True)
    if seed is None:
        seed = os.getenv("EVAL_SEED_DEMO","1") == "1"
    if seed and not store.list("runs",1):
        baseline = execute(store,RunRequest(name="Support baseline",provider="fixture-baseline"),builtin)
        execute(store,RunRequest(name="Support candidate",baseline_id=baseline["id"]),builtin,baseline)
    app = FastAPI(title="EvalScope",version="0.1.0",description="LLM evaluation, regression checks and trace analytics.")
    app.state.store = store
    def auth(x_api_key: str = Header(default="")):
        if key and not secrets.compare_digest(x_api_key.encode(),key.encode()):
            raise HTTPException(401,"API key required")
    api = [Depends(auth)]
    def require(table,id):
        item = store.get(table,id)
        if not item:
            raise HTTPException(404,f"{table[:-1].capitalize()} not found")
        return item

    @app.get("/health")
    def health():
        with store.connect() as db:
            db.execute("SELECT 1").fetchone()
        return {"status":"ok"}

    @app.get("/api/config",dependencies=api)
    def config():
        return {"providers":available(),"fixture_dataset_id":"support-v1","auth_enabled":bool(key)}

    @app.get("/api/datasets",dependencies=api)
    def datasets(limit:int=Query(100,ge=1,le=100),offset:int=Query(0,ge=0)):
        return [{**{k:v for k,v in d.items() if k!="cases"},"case_count":len(d["cases"])} for d in store.list("datasets",limit,offset)]

    @app.get("/api/datasets/{id}",dependencies=api)
    def dataset(id:str):
        return require("datasets",id)

    @app.post("/api/datasets",status_code=201,dependencies=api)
    def create_dataset(body:Dataset):
        d={"id":uid(),**body.model_dump()}
        store.put_dataset(d)
        return d

    @app.get("/api/runs",dependencies=api)
    def runs(limit:int=Query(100,ge=1,le=100),offset:int=Query(0,ge=0)):
        return store.list("runs",limit,offset)

    @app.get("/api/runs/{id}",dependencies=api)
    def run(id:str):
        return require("runs",id)

    @app.post("/api/runs",status_code=201,dependencies=api)
    def new_run(body:RunRequest):
        dataset=require("datasets",body.dataset_id)
        if body.provider not in available():
            raise HTTPException(400,"Provider not configured")
        if body.provider.startswith("fixture-") and dataset["id"]!="support-v1":
            raise HTTPException(400,"Fixtures support only the bundled benchmark")
        if body.provider=="compatible" and len(dataset["cases"])>20:
            raise HTTPException(400,"Live runs are limited to 20 cases")
        baseline=require("runs",body.baseline_id) if body.baseline_id else None
        if baseline and (baseline["dataset_id"]!=dataset["id"] or baseline["pass_threshold"]!=body.pass_threshold):
            raise HTTPException(400,"Baseline must use the same dataset and threshold")
        if not lock.acquire(blocking=False):
            raise HTTPException(429,"Another evaluation is running")
        try:
            return execute(store,body,dataset,baseline)
        finally:
            lock.release()

    @app.get("/api/compare",dependencies=api)
    def comparison(baseline_id:str,candidate_id:str,max_pass_drop:float=Query(.05,ge=0,le=1)):
        try:
            return compare(require("runs",baseline_id),require("runs",candidate_id),max_pass_drop)
        except ValueError as e:
            raise HTTPException(400,str(e))

    @app.get("/api/traces",dependencies=api)
    def traces(run_id:str|None=None,limit:int=Query(100,ge=1,le=100),offset:int=Query(0,ge=0)):
        if run_id: require("runs",run_id)
        return store.list("traces",limit,offset,run_id)

    @app.get("/api/traces/{id}",dependencies=api)
    def trace(id:str):
        return require("traces",id)

    @app.post("/api/traces",status_code=201,dependencies=api)
    def ingest(body:TraceInput):
        t=dict(id=uid(),run_id=None,created_at=now(),**body.model_dump(),provider="external",
               scores=None,usage_source="reported")
        store.save_trace(t)
        return t

    @app.get("/api/observability",dependencies=api)
    def observability(limit:int=Query(1000,ge=1,le=10000)):
        ts=store.list("traces",limit)
        return {"window":f"latest {len(ts)} traces (fixtures included)","summary":aggregate(ts),
                "by_model":[{"model":model,"summary":aggregate([t for t in ts if t["model"]==model])}
                            for model in sorted({t["model"] for t in ts})]}

    app.mount("/static",StaticFiles(directory=ROOT/"static"),name="static")
    @app.get("/",include_in_schema=False)
    def index():
        return FileResponse(ROOT/"static/index.html",headers={"Cache-Control":"no-store",
            "Content-Security-Policy":"default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'"})
    return app

app=create_app()
