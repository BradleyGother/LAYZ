from __future__ import annotations
import argparse, ctypes, json, os, platform, statistics, subprocess, sys, time, urllib.request
from datetime import datetime, timezone
from pathlib import Path

def get_json(url, timeout=10):
    req=urllib.request.Request(url,headers={"Accept":"application/json"})
    with urllib.request.urlopen(req,timeout=timeout) as res:
        return json.loads(res.read().decode("utf-8"))

def post_json(url,payload,timeout=180):
    req=urllib.request.Request(url,data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type":"application/json"},method="POST")
    with urllib.request.urlopen(req,timeout=timeout) as res:
        return json.loads(res.read().decode("utf-8"))

def python_version(exe):
    r=subprocess.run([str(exe),"-c","import sys; print(sys.version)"],
        capture_output=True,text=True,timeout=15)
    if r.returncode: raise RuntimeError(r.stderr)
    return r.stdout.strip().replace("\n"," ")

def system_metrics():
    data={}
    try:
        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_=[("dwLength",ctypes.c_ulong),("dwMemoryLoad",ctypes.c_ulong),
                ("ullTotalPhys",ctypes.c_ulonglong),("ullAvailPhys",ctypes.c_ulonglong),
                ("ullTotalPageFile",ctypes.c_ulonglong),("ullAvailPageFile",ctypes.c_ulonglong),
                ("ullTotalVirtual",ctypes.c_ulonglong),("ullAvailVirtual",ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual",ctypes.c_ulonglong)]
        state=MEMORYSTATUSEX(); state.dwLength=ctypes.sizeof(state)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(state)):
            data.update(system_ram_total_gb=round(state.ullTotalPhys/1024**3,2),
                system_ram_available_gb=round(state.ullAvailPhys/1024**3,2),
                system_ram_used_percent=int(state.dwMemoryLoad))
    except Exception: pass
    try:
        r=subprocess.run(["nvidia-smi","--query-gpu=name,utilization.gpu,memory.used,memory.total",
            "--format=csv,noheader"],capture_output=True,text=True,timeout=8)
        if r.returncode==0: data["nvidia_gpu_snapshot"]=r.stdout.strip().splitlines()
    except (FileNotFoundError,subprocess.TimeoutExpired): pass
    try:
        import psutil
        data["cpu_percent_snapshot"]=psutil.cpu_percent(interval=0.2)
    except Exception: pass
    return data

def ollama_snapshot():
    data={}
    for cmd,key in ((["ollama","list"],"ollama_models"),(["ollama","ps"],"ollama_loaded_models")):
        try:
            r=subprocess.run(cmd,capture_output=True,text=True,timeout=10)
            data[key]=(r.stdout or r.stderr).strip()
        except (FileNotFoundError,subprocess.TimeoutExpired):
            data[key]="Unavailable (CLI not on PATH or timed out)"
    return data

def measure(label,count,call):
    samples=[]; lengths=[]
    for i in range(count):
        start=time.perf_counter(); answer=call(); elapsed=time.perf_counter()-start
        samples.append(round(elapsed,3))
        value=answer.get("response","")
        lengths.append(len(value) if isinstance(value,str) else 0)
        print(f"  {label} {i+1}/{count}: {elapsed:.2f}s")
    return {"seconds":samples,"median_seconds":round(statistics.median(samples),3),
        "minimum_seconds":round(min(samples),3),"maximum_seconds":round(max(samples),3),
        "response_characters":lengths}

def main():
    p=argparse.ArgumentParser(description="Local LAZY text and screen-vision benchmark.")
    p.add_argument("--python",required=True,help="Full path to the Python interpreter used to run LAZY.")
    p.add_argument("--ollama-url",default="http://127.0.0.1:11434")
    p.add_argument("--text-model",default="qwen2.5:3b")
    p.add_argument("--vision-model",default="qwen2.5vl:3b")
    p.add_argument("--runs",type=int,default=3)
    p.add_argument("--skip-vision",action="store_true")
    p.add_argument("--label",default="baseline")
    p.add_argument("--output-dir",default="benchmark-results")
    a=p.parse_args()
    if not 1<=a.runs<=10: p.error("--runs must be between 1 and 10.")
    exe=Path(a.python).expanduser().resolve()
    if not exe.is_file(): p.error(f"Python executable not found: {exe}")
    app_dir=Path(__file__).resolve().parents[2]/"lazy"/"v5.4"
    runner=app_dir/"run_lazy.py"
    if not runner.is_file(): raise SystemExit(f"LAZY runner not found: {runner}")
    base="http://127.0.0.1:8765"
    try: get_json(base+"/health",2)
    except Exception: pass
    else: raise SystemExit("LAZY is already listening on port 8765. Close it before benchmarking.")
    ollama=a.ollama_url.rstrip("/")
    version=get_json(ollama+"/api/version")
    tags=get_json(ollama+"/api/tags")
    available=[m.get("name","") for m in tags.get("models",[])]
    for required in (a.text_model,a.vision_model):
        if required not in available:
            raise SystemExit(f"Exact model tag {required} not found at {ollama}. Available: {available}")
    env=os.environ.copy()
    env.update(OLLAMA_URL=ollama,OLLAMA_MODEL=a.text_model,VISION_MODEL=a.vision_model,PYTHONUNBUFFERED="1")
    out=Path(a.output_dir); out.mkdir(parents=True,exist_ok=True)
    log_path=out/f"lazy-{a.label}-server.log"; log=log_path.open("w",encoding="utf-8")
    proc=None
    try:
        proc=subprocess.Popen([str(exe),str(runner)],cwd=str(app_dir),env=env,stdout=log,stderr=subprocess.STDOUT)
        deadline=time.time()+60
        while time.time()<deadline:
            if proc.poll() is not None: raise RuntimeError(f"LAZY exited ({proc.returncode}); see {log_path}")
            try:
                health=get_json(base+"/health",2); break
            except Exception: time.sleep(1)
        else: raise RuntimeError(f"LAZY did not become ready; see {log_path}")
        print(f"LAZY: {health}; Python: {python_version(exe)}")
        print(f"Ollama: {version.get('version')} at {ollama}; models: {available}")
        print("Warming up text model (excluded from timings)...")
        post_json(base+"/api/chat",{"message":"Reply with exactly: LAZY benchmark ready."})
        text_result=measure("Text",a.runs,lambda:post_json(base+"/api/chat",{
            "message":"In one short sentence, explain what a local AI assistant does. Do not use a list."}))
        vision_result=None
        if not a.skip_vision:
            print("Vision captures your current primary screen and sends it only to the configured Ollama URL.")
            print("Warming up vision model (excluded from timings)...")
            post_json(base+"/api/desktop/ask-screen",{"question":"Briefly describe the main visible content."})
            vision_result=measure("Vision",a.runs,lambda:post_json(base+"/api/desktop/ask-screen",{
                "question":"Briefly describe the main visible content."}))
        metrics_before=system_metrics()
        metrics_after=system_metrics()
        result={
            "label":a.label,"timestamp_utc":datetime.now(timezone.utc).isoformat(),
            "host":{"os":platform.platform(),"windows_version":platform.version(),
                "computer":platform.machine(),"processor":platform.processor(),
                "logical_cpu_count":os.cpu_count(),
                "metrics_before":metrics_before,"metrics_after":metrics_after},
            "runtime":{"lazy_version":health.get("version"),"python_executable":str(exe),
                "python_version":python_version(exe),"ollama_url":ollama,
                "ollama_version":version.get("version"),"text_model":a.text_model,
                "vision_model":a.vision_model,"available_model_tags":available},
            "benchmark":{"runs_per_test":a.runs,"warmup_runs_excluded":1,
                "text_chat_api":text_result,"screen_vision_api":vision_result,
                "notes":["Times include LAZY HTTP API and Ollama inference.",
                    "Warm-up is excluded; compare medians.",
                    "Vision sends a screenshot only to the configured local Ollama URL.",
                    "GPU telemetry is recorded only when nvidia-smi is available."]},
            "ollama_cli":ollama_snapshot()}
        stamp=datetime.now().strftime("%Y%m%d-%H%M%S")
        result_path=out/f"lazy-benchmark-{a.label}-{stamp}.json"
        result_path.write_text(json.dumps(result,indent=2),encoding="utf-8")
        print(f"\nText median: {text_result['median_seconds']}s")
        if vision_result: print(f"Vision median: {vision_result['median_seconds']}s")
        print(f"Results: {result_path.resolve()}\nServer log: {log_path.resolve()}")
    finally:
        if proc is not None and proc.poll() is None:
            try: post_json(base+"/api/shutdown",{},5); proc.wait(timeout=8)
            except Exception:
                proc.terminate()
                try: proc.wait(timeout=5)
                except subprocess.TimeoutExpired: proc.kill()
        log.close()

if __name__=="__main__": main()
