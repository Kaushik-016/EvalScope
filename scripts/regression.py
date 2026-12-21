"""CLI: evaluate a baseline and candidate against support-v1; exit 1 on regression."""
import argparse
import json
import os
import urllib.request

parser=argparse.ArgumentParser()
parser.add_argument("--url",default="http://127.0.0.1:8000")
parser.add_argument("--baseline",default="fixture-baseline")
parser.add_argument("--candidate",default="fixture-candidate")
parser.add_argument("--max-pass-drop",type=float,default=.05)
args=parser.parse_args()

def create_run(name,provider,baseline_id=None):
    body={"name":name,"provider":provider,"baseline_id":baseline_id,"max_pass_drop":args.max_pass_drop}
    req=urllib.request.Request(args.url.rstrip("/")+"/api/runs",data=json.dumps(body).encode(),
        headers={"Content-Type":"application/json","X-API-Key":os.getenv("EVAL_API_KEY","")},method="POST")
    with urllib.request.urlopen(req,timeout=660) as response:
        return json.load(response)

baseline=create_run("CLI baseline",args.baseline)
candidate=create_run("CLI candidate",args.candidate,baseline["id"])
print(json.dumps({"baseline":baseline["summary"],"candidate":candidate["summary"],"comparison":candidate["comparison"]},indent=2))
raise SystemExit(0 if candidate["comparison"]["gate_passed"] else 1)
