#!/usr/bin/env python3
"""Isolated Windows Ollama tests for AMD and Intel GPUs using explicit backend selection."""
from __future__ import annotations
import argparse, base64, datetime, json, os, platform, re, shutil, socket, statistics, subprocess, sys, time, urllib.request
from pathlib import Path

TEXT_MODEL = "qwen2.5:3b"
VISION_MODEL = "qwen2.5vl:3b"
TEXT_PROMPT = "In one concise paragraph, explain why measuring latency and throughput separately is useful when evaluating a local AI assistant."

def run_cmd(args, env=None, timeout=25):
    try:
        p = subprocess.run(args, capture_output=True, text=True, timeout=timeout, shell=False, env=env)
        return {"returncode": p.returncode, "stdout": p.stdout.strip(), "stderr": p.stderr.strip()}
    except Exception as exc:
        return {"error": f"{type(exc).__name__}: {exc}"}

def powershell(script):
    r = run_cmd(["powershell", "-NoProfile", "-NonInteractive", "-Command", script])
    return r.get("stdout") or r.get("stderr") or r.get("error", "unavailable")

def png_rgb():
    import struct, zlib
    rows=[]
    for y in range(256):
        row=bytearray([0])
        for x in range(256): row.extend((230,30,30) if 48 <= x < 208 and 48 <= y < 208 else (235,235,235))
        rows.append(bytes(row))
    def chunk(k,d):
        b=k+d
        return struct.pack(">I",len(d))+b+struct.pack(">I",zlib.crc32(b)&0xffffffff)
    return b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">2I5B",256,256,8,2,0,0,0))+chunk(b"IDAT",zlib.compress(b"".join(rows)))+chunk(b"IEND",b"")

def get_json(url, timeout=10):
    with urllib.request.urlopen(url, timeout=timeout) as r: return json.loads(r.read().decode("utf-8"))

def post_chat(base, model, prompt, image_b64=None):
    message={"role":"user","content":prompt}
    if image_b64: message["images"]=[image_b64]
    payload={"model":model,"messages":[message],"stream":False,"keep_alive":"5m","options":{"temperature":0}}
    req=urllib.request.Request(base+"/api/chat",data=json.dumps(payload).encode(),headers={"Content-Type":"application/json"},method="POST")
    started=time.perf_counter()
    with urllib.request.urlopen(req,timeout=600) as r: data=json.loads(r.read().decode("utf-8"))
    wall=time.perf_counter()-started
    ev=data.get("eval_count") or 0; ens=data.get("eval_duration") or 0
    pv=data.get("prompt_eval_count") or 0; pns=data.get("prompt_eval_duration") or 0
    return {"wall_seconds":round(wall,3),"load_seconds":round((data.get("load_duration") or 0)/1e9,3),
            "prompt_tokens":pv,"generated_tokens":ev,
            "generation_tokens_per_second":round(ev/(ens/1e9),2) if ens else None,
            "prompt_processing_tokens_per_second":round(pv/(pns/1e9),2) if pns else None,
            "response":((data.get("message") or {}).get("content") or "").strip()[:500]}

def summarize(model, prompt, runs, base, image_b64=None):
    post_chat(base,model,prompt,image_b64)
    rows=[]
    for n in range(runs):
        print(f"      {model}: run {n+1}/{runs}",flush=True)
        rows.append(post_chat(base,model,prompt,image_b64))
    speeds=[x["generation_tokens_per_second"] for x in rows if x["generation_tokens_per_second"] is not None]
    walls=[x["wall_seconds"] for x in rows]
    return {"model":model,"runs":rows,"average_wall_seconds":round(statistics.mean(walls),3),
            "median_wall_seconds":round(statistics.median(walls),3),
            "average_generation_tokens_per_second":round(statistics.mean(speeds),2) if speeds else None}

def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1",0)); return s.getsockname()[1]

def parse_vulkan_devices(text):
    return [{"index":int(m.group(1)),"label":m.group(2).strip()}
            for m in re.finditer(r"Vulkan\s*(\d+)\s*[:=]\s*([^\r\n]+)",text,re.I)]

def build_test_plan(gpu, devices, rocm_available):
    plan=[]
    amd=next((d for d in devices if re.search(r"amd|radeon",d["label"],re.I)),None)
    intel=next((d for d in devices if re.search(r"intel|uhd",d["label"],re.I)),None)
    if gpu in ("all","amd"):
        if rocm_available:
            plan.append({"key":"AMD_ROCm","adapter":"AMD Radeon RX 9060 XT","backend":"ROCm",
                "library":"rocm_v7_1","expected_device":"AMD Radeon RX 9060 XT",
                "env":{"OLLAMA_VULKAN":"0","OLLAMA_IGPU_ENABLE":"0","OLLAMA_LLM_LIBRARY":"rocm_v7_1",
                       "HIP_VISIBLE_DEVICES":"0","ROCR_VISIBLE_DEVICES":"0","GPU_DEVICE_ORDINAL":"0"}})
        if amd:
            plan.append({"key":"AMD_Vulkan","adapter":amd["label"],"backend":"Vulkan",
                "library":"vulkan","expected_device":amd["label"].split(" (")[0],
                "env":{"OLLAMA_VULKAN":"1","OLLAMA_IGPU_ENABLE":"1","OLLAMA_LLM_LIBRARY":"vulkan",
                       "GGML_VK_VISIBLE_DEVICES":str(amd["index"])}})
    if gpu in ("all","intel"):
        if intel:
            plan.append({"key":"Intel_Vulkan","adapter":intel["label"],"backend":"Vulkan",
                "library":"vulkan","expected_device":intel["label"].split(" (")[0],
                "env":{"OLLAMA_VULKAN":"1","OLLAMA_IGPU_ENABLE":"1","OLLAMA_LLM_LIBRARY":"vulkan",
                       "GGML_VK_VISIBLE_DEVICES":str(intel["index"])}})
    return plan

def classify_test(result, log_text):
    ps=((result.get("ollama_ps") or {}).get("stdout") or "")
    compute=[line for line in log_text.splitlines() if "inference compute" in line.lower()]
    result["inference_compute_evidence"]=compute[-20:]
    expected_backend=result.get("backend","")
    expected_device=result.get("expected_device","")
    matched=[line for line in compute if f"library={expected_backend}" in line and expected_device.lower() in line.lower()]
    result["selected_device_evidence"]=matched
    gpu_usage=bool(re.search(r"\b\d+\s*%\s*GPU\b",ps,re.I))
    result["ollama_reports_gpu"]=gpu_usage
    if result.get("test_error") or result.get("server_error") or result.get("server_start_error"):
        return "FAIL"
    if matched and gpu_usage and "text" in result and "vision" in result:
        return "PASS"
    if "text" in result or "vision" in result:
        return "INCONCLUSIVE"
    return "FAIL"

def run_device_test(test, args, server, install, model_dir, image_b64):
    port=free_port(); base=f"http://127.0.0.1:{port}"
    env=os.environ.copy()
    env.update({"OLLAMA_HOST":f"127.0.0.1:{port}","OLLAMA_MODELS":model_dir,
        "OLLAMA_DEBUG":"2","OLLAMA_NOPRUNE":"1","OLLAMA_NOHISTORY":"1","OLLAMA_KEEP_ALIVE":"5m"})
    env.update(test["env"])
    log_path=Path(args.output_dir)/f"ollama-{test['key'].lower()}.log"
    log_path.parent.mkdir(parents=True,exist_ok=True)
    result={**test,"server_log":str(log_path),"status":"NOT_RUN"}
    proc=None
    print(f"\n=== {test['key']}: {test['adapter']} via {test['backend']} ===",flush=True)
    try:
        with log_path.open("w",encoding="utf-8",errors="replace") as log:
            proc=subprocess.Popen([str(server),"serve"],stdout=log,stderr=subprocess.STDOUT,env=env,cwd=str(install),creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
            ready=False
            for _ in range(90):
                if proc.poll() is not None: break
                try: get_json(base+"/api/version",timeout=1); ready=True; break
                except Exception: time.sleep(1)
            if not ready:
                result["server_start_error"]="Isolated Ollama server did not become ready within 90 seconds."
            else:
                result["server_version"]=get_json(base+"/api/version")
                try:
                    result["text"]=summarize(args.text_model,TEXT_PROMPT,args.runs,base)
                    result["vision"]=summarize(args.vision_model,"Look at this simple test image. What is the dominant colour of the large central square? Answer with just the colour.",args.runs,base,image_b64)
                    result["ollama_ps"]=run_cmd([str(server),"ps"],env=env)
                except Exception as exc:
                    result["test_error"]=f"{type(exc).__name__}: {exc}"
    except Exception as exc:
        result["server_error"]=f"{type(exc).__name__}: {exc}"
    finally:
        if proc is not None and proc.poll() is None:
            proc.terminate()
            try: proc.wait(timeout=15)
            except subprocess.TimeoutExpired: proc.kill(); proc.wait(timeout=10)
    try:
        logtext=log_path.read_text(encoding="utf-8",errors="replace")
        result["compute_log_lines"]=[ln for ln in logtext.splitlines() if any(k in ln.lower() for k in ("inference compute","selecting single gpu","vulkan","rocm","error","failed","tensile"))][-120:]
        result["status"]=classify_test(result,logtext)
    except Exception as exc:
        result["log_read_error"]=str(exc)
        result["status"]="FAIL"
    print(f"      Result: {result['status']}",flush=True)
    return result

def main():
    if os.name != "nt":
        print("This diagnostic is designed for Windows.",file=sys.stderr); return 2
    ap=argparse.ArgumentParser(description="Test AMD and Intel GPUs separately with explicit Ollama backend selection.")
    ap.add_argument("--gpu",choices=("all","amd","intel"),default="all",help="Test AMD backends, Intel Vulkan, or both.")
    ap.add_argument("--runs",type=int,default=3,choices=range(1,11))
    ap.add_argument("--text-model",default=TEXT_MODEL); ap.add_argument("--vision-model",default=VISION_MODEL)
    ap.add_argument("--output-dir",default="benchmark-results")
    args=ap.parse_args()
    ollama=shutil.which("ollama")
    if not ollama:
        print("ERROR: ollama.exe is not on PATH. No settings were changed.",file=sys.stderr); return 2
    ollama_path=Path(ollama).resolve(); install=ollama_path.parent
    server=install/"ollama.exe"; llama=install/"lib"/"ollama"/"llama-server.exe"
    vulkan=install/"lib"/"ollama"/"vulkan"/"ggml-vulkan.dll"
    rocm_dir=install/"lib"/"ollama"/"rocm_v7_1"
    rocm_available=rocm_dir.exists() and any(rocm_dir.glob("ggml-rocm.*"))
    model_dir=os.environ.get("OLLAMA_MODELS") or str(Path.home()/".ollama"/"models")
    report={"benchmark":"LAZY isolated AMD and Intel GPU benchmark","created_utc":datetime.datetime.now(datetime.timezone.utc).isoformat(),
      "requested_gpu":args.gpu,"ollama_executable":str(ollama_path),"ollama_version":run_cmd([str(server),"--version"]),
      "system":{"os":platform.platform(),"python":sys.version,
       "computer":powershell(r"Get-CimInstance Win32_ComputerSystem | Select-Object Manufacturer,Model,@{N='RAM_GB';E={[math]::Round($_.TotalPhysicalMemory/1GB,1)}} | ConvertTo-Json -Compress"),
       "processors":powershell(r"Get-CimInstance Win32_Processor | Select-Object Name,Manufacturer,NumberOfCores,NumberOfLogicalProcessors,MaxClockSpeed | ConvertTo-Json -Compress"),
       "graphics_adapters":powershell(r"Get-CimInstance Win32_VideoController | Select-Object Name,VideoProcessor,DriverVersion,AdapterRAM,PNPDeviceID | ConvertTo-Json -Compress"),
       "ollama_list":run_cmd([str(server),"list"]),"ollama_ps_original":run_cmd([str(server),"ps"]),
       "vulkan_backend_exists":vulkan.exists(),"rocm_backend_exists":rocm_available,
       "llama_server_exists":llama.exists(),
       "vulkaninfo":run_cmd(["vulkaninfo","--summary"],timeout=45) if shutil.which("vulkaninfo") else "vulkaninfo not found on PATH",
       "rocminfo":run_cmd(["rocminfo"],timeout=45) if shutil.which("rocminfo") else "rocminfo not found on PATH"},
      "vulkan_device_listing":None,"test_plan":[],"device_tests":{},"skipped_tests":[]}
    if not llama.exists():
        report["diagnostic_error"]="Ollama llama-server is missing. No GPU benchmark was started."
    elif not Path(model_dir).exists():
        report["diagnostic_error"]=f"Existing Ollama model directory was not found: {model_dir}. No isolated server was started."
    else:
        devices=[]
        if vulkan.exists():
            env0=os.environ.copy(); env0["GGML_BACKEND_PATH"]=str(vulkan); env0["OLLAMA_VULKAN"]="1"; env0["OLLAMA_IGPU_ENABLE"]="1"
            listing=run_cmd([str(llama),"--list-devices"],env=env0,timeout=45)
            report["vulkan_device_listing"]=listing
            devices=parse_vulkan_devices((listing.get("stdout") or "")+"\n"+(listing.get("stderr") or ""))
        plan=build_test_plan(args.gpu,devices,rocm_available)
        report["test_plan"]=plan
        if args.gpu in ("all","amd") and not rocm_available:
            report["skipped_tests"].append("AMD_ROCm: Ollama rocm_v7_1 backend directory was not found.")
        if args.gpu in ("all","amd") and not any(re.search(r"amd|radeon",d["label"],re.I) for d in devices):
            report["skipped_tests"].append("AMD_Vulkan: AMD adapter was not listed by the Vulkan backend.")
        if args.gpu in ("all","intel") and not any(re.search(r"intel|uhd",d["label"],re.I) for d in devices):
            report["skipped_tests"].append("Intel_Vulkan: Intel adapter was not listed by the Vulkan backend.")
        if not plan:
            report["diagnostic_error"]="No requested GPU/backend combination could be identified from this Ollama installation."
        else:
            image_b64=base64.b64encode(png_rgb()).decode()
            for test in plan:
                result=run_device_test(test,args,server,install,model_dir,image_b64)
                report["device_tests"][test["key"]]=result
        report["summary"]={k:v.get("status") for k,v in report["device_tests"].items()}
    out=Path(args.output_dir); out.mkdir(parents=True,exist_ok=True)
    dest=out/f"lazy-gpu-benchmark-{args.gpu}-{datetime.datetime.now().strftime('%Y%m%d-%H%M%S')}.json"
    dest.write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding="utf-8")
    print(f"\nGPU diagnostic report saved: {dest.resolve()}")
    print("No installed versions, drivers, persistent environment settings, LAZY files, or existing Ollama server were changed.")
    print("Read each PASS/INCONCLUSIVE/FAIL result and its backend/device evidence in the JSON report.")
    return 0 if report.get("device_tests") else 1

if __name__=="__main__": raise SystemExit(main())
