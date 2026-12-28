#!/usr/bin/env python3
"""Local, read-only LAZY/Ollama performance benchmark. Python standard library only."""
from __future__ import annotations
import argparse, base64, datetime, json, os, platform, shutil, statistics
import subprocess, sys, time, urllib.error, urllib.request
from pathlib import Path

API = os.environ.get("LAZY_OLLAMA_API", "http://127.0.0.1:11434").rstrip("/")
TEXT_PROMPT = "In one concise paragraph, explain why measuring latency and throughput separately is useful when evaluating a local AI assistant."

def command(args):
    try:
        p = subprocess.run(args, capture_output=True, text=True, timeout=15, shell=False)
        return (p.stdout or p.stderr).strip()
    except Exception as exc:
        return f"unavailable: {exc}"

def powershell(script):
    return command(["powershell", "-NoProfile", "-NonInteractive", "-Command", script])

def api_get(path):
    try:
        with urllib.request.urlopen(API+path,timeout=10) as response:
            return json.loads(response.read().decode("utf-8"))
    except Exception as exc:
        return {"error": f"{type(exc).__name__}: {exc}"}

def system_info():
    info = {
        "os": platform.platform(), "windows_version": platform.version(),
        "python": sys.version, "cpu": platform.processor(),
        "logical_cpu_count": os.cpu_count(),
        "ollama_server_version": api_get("/api/version"),
        "ollama_models": api_get("/api/tags"),
        "ollama_processes_before": api_get("/api/ps"),
    }
    ps = r"Get-CimInstance Win32_ComputerSystem | Select-Object Manufacturer,Model,@{N='RAM_GB';E={[math]::Round($_.TotalPhysicalMemory/1GB,1)}} | ConvertTo-Json -Compress"
    cpu = r"Get-CimInstance Win32_Processor | Select-Object Name,Manufacturer,NumberOfCores,NumberOfLogicalProcessors,MaxClockSpeed | ConvertTo-Json -Compress"
    gpu = r"Get-CimInstance Win32_VideoController | Select-Object Name,VideoProcessor,DriverVersion,AdapterRAM,PNPDeviceID,VideoModeDescription | ConvertTo-Json -Compress"
    info["computer"] = powershell(ps)
    info["processors"] = powershell(cpu)
    info["graphics_adapters"] = powershell(gpu)
    return info

def png_rgb(width=256, height=256):
    import struct, zlib
    rows=[]
    for y in range(height):
        row=bytearray([0])
        for x in range(width):
            row.extend((230,30,30) if 48 <= x < 208 and 48 <= y < 208 else (235,235,235))
        rows.append(bytes(row))
    def chunk(kind, data):
        body=kind+data
        return struct.pack(">I",len(data))+body+struct.pack(">I",zlib.crc32(body)&0xffffffff)
    return (b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">2I5B",width,height,8,2,0,0,0))
            +chunk(b"IDAT",zlib.compress(b"".join(rows)))+chunk(b"IEND",b""))

def post_chat(model, prompt, image_b64=None, compute_mode="auto"):
    message={"role":"user","content":prompt}
    if image_b64: message["images"]=[image_b64]
    payload={"model":model,"messages":[message],"stream":False,"keep_alive":"5m","options":{"temperature":0, **({"num_gpu":0} if compute_mode == "cpu" else {})}}
    req=urllib.request.Request(API+"/api/chat",data=json.dumps(payload).encode(),
        headers={"Content-Type":"application/json"},method="POST")
    started=time.perf_counter()
    with urllib.request.urlopen(req,timeout=600) as response:
        result=json.loads(response.read().decode("utf-8"))
    wall=time.perf_counter()-started
    eval_count=result.get("eval_count",0) or 0
    eval_ns=result.get("eval_duration",0) or 0
    prompt_count=result.get("prompt_eval_count",0) or 0
    prompt_ns=result.get("prompt_eval_duration",0) or 0
    load_ns=result.get("load_duration",0) or 0
    return {
        "wall_seconds":round(wall,3),
        "load_seconds":round(load_ns/1e9,3),
        "prompt_tokens":prompt_count,"generated_tokens":eval_count,
        "generation_tokens_per_second":round(eval_count/(eval_ns/1e9),2) if eval_ns else None,
        "prompt_processing_tokens_per_second":round(prompt_count/(prompt_ns/1e9),2) if prompt_ns else None,
        "total_server_seconds":round((result.get("total_duration",0) or 0)/1e9,3),
        "compute_mode_requested":compute_mode,
        "response":(result.get("message") or {}).get("content","").strip()[:1000]
    }

def run_suite(label, model, prompt, runs, image_b64=None, compute_mode="auto"):
    print(f"\n[{label}] model={model}; warm-up + {runs} measured runs")
    print("Warm-up (excluded from averages)...")
    post_chat(model,prompt,image_b64,compute_mode)
    results=[]
    for i in range(runs):
        print(f"  Run {i+1}/{runs}...",flush=True)
        row=post_chat(model,prompt,image_b64,compute_mode)
        results.append(row)
        print(f"    wall={row['wall_seconds']}s; generation={row['generation_tokens_per_second']} tokens/s")
    speeds=[x["generation_tokens_per_second"] for x in results if x["generation_tokens_per_second"] is not None]
    walls=[x["wall_seconds"] for x in results]
    return {"model":model,"compute_mode_requested":compute_mode,"runs":results,"average_wall_seconds":round(statistics.mean(walls),3),
        "median_wall_seconds":round(statistics.median(walls),3),
        "average_generation_tokens_per_second":round(statistics.mean(speeds),2) if speeds else None}

def main():
    ap=argparse.ArgumentParser(description="Measure local Ollama text and vision performance without changing installed software.")
    ap.add_argument("--text-model",default="qwen2.5:3b")
    ap.add_argument("--vision-model",default="qwen2.5vl:3b")
    ap.add_argument("--runs",type=int,default=3,choices=range(1,11))
    ap.add_argument("--output-dir",default="benchmark-results")
    args=ap.parse_args()
    print("LAZY local benchmark — no models are downloaded and no configuration is changed.")
    try:
        with urllib.request.urlopen(API+"/api/version",timeout=5) as r:
            version=json.loads(r.read().decode())
    except Exception as exc:
        print(f"ERROR: Ollama API is not reachable at {API}: {exc}",file=sys.stderr)
        print("Start Ollama normally and confirm both configured models are installed.",file=sys.stderr)
        return 2
    report={"benchmark":"LAZY local text and vision baseline","created_utc":datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "ollama_api_version":version.get("version"),"settings":{"runs_per_model":args.runs,"warmups_per_model":1,
        "text_model":args.text_model,"vision_model":args.vision_model,"api":API},"system":system_info()}
    try:
        vision_prompt="Describe this image in one concise sentence. Identify the central shape, its colour, and how it is positioned relative to the background."
        image_data=base64.b64encode(png_rgb()).decode()
        report["tests"]={}
        for mode in ("cpu","auto"):
            mode_label="CPU-only (Ollama num_gpu=0)" if mode=="cpu" else "Automatic acceleration (Ollama default)"
            print(f"\n========== {mode_label} ==========")
            report["tests"][mode]={
                "text":run_suite(f"TEXT / {mode}",args.text_model,TEXT_PROMPT,args.runs,compute_mode=mode),
                "vision":run_suite(f"VISION / {mode}",args.vision_model,vision_prompt,args.runs,image_data,compute_mode=mode),
                "ollama_processes_after":api_get("/api/ps")
            }
    except Exception as exc:
        report["error"]=f"{type(exc).__name__}: {exc}"
        print(f"\nBenchmark stopped: {report['error']}",file=sys.stderr)
    report["system"]["ollama_processes_after"]=api_get("/api/ps")
    out=Path(args.output_dir); out.mkdir(parents=True,exist_ok=True)
    stamp=datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    path=out/f"lazy-benchmark-{stamp}.json"
    path.write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding="utf-8")
    print(f"\nReport saved: {path.resolve()}")
    print("Share the JSON report for analysis; it contains hardware specifications and benchmark timings.")
    if "error" in report: return 1
    print("\nSummary (CPU-only versus automatic acceleration):")
    for mode in ("cpu","auto"):
        for kind in ("text","vision"):
            item=report["tests"][mode][kind]
            print(f"  {mode.upper()} {kind}: {item['average_wall_seconds']}s; {item['average_generation_tokens_per_second']} tokens/s")
    print("Review each server's /api/ps data and GPU diagnostic logs to confirm the actual backend and GPU/CPU split.")
    return 0

if __name__=="__main__":
    raise SystemExit(main())
