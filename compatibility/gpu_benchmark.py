#!/usr/bin/env python3
"""Isolated per-Vulkan-device Ollama benchmark for Windows; does not edit system settings."""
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

def main():
    if os.name != "nt": print("This diagnostic is designed for Windows.",file=sys.stderr); return 2
    ap=argparse.ArgumentParser(description="Isolate and benchmark each Vulkan GPU exposed to Ollama.")
    ap.add_argument("--runs",type=int,default=3,choices=range(1,11))
    ap.add_argument("--text-model",default=TEXT_MODEL); ap.add_argument("--vision-model",default=VISION_MODEL)
    ap.add_argument("--output-dir",default="benchmark-results")
    args=ap.parse_args()
    ollama=shutil.which("ollama")
    if not ollama: print("ERROR: ollama.exe is not on PATH. No settings were changed.",file=sys.stderr); return 2
    ollama_path=Path(ollama).resolve(); install=ollama_path.parent
    server=install/"ollama.exe"; llama=install/"lib"/"ollama"/"llama-server.exe"
    vulkan=install/"lib"/"ollama"/"vulkan"/"ggml-vulkan.dll"
    report={"benchmark":"LAZY isolated per-GPU benchmark","created_utc":datetime.datetime.now(datetime.timezone.utc).isoformat(),
      "ollama_executable":str(ollama_path),"ollama_version":run_cmd([str(server),"--version"]),
      "system":{"os":platform.platform(),"python":sys.version,
       "computer":powershell(r"Get-CimInstance Win32_ComputerSystem | Select-Object Manufacturer,Model,@{N='RAM_GB';E={[math]::Round($_.TotalPhysicalMemory/1GB,1)}} | ConvertTo-Json -Compress"),
       "processors":powershell(r"Get-CimInstance Win32_Processor | Select-Object Name,Manufacturer,NumberOfCores,NumberOfLogicalProcessors,MaxClockSpeed | ConvertTo-Json -Compress"),
       "graphics_adapters":powershell(r"Get-CimInstance Win32_VideoController | Select-Object Name,VideoProcessor,DriverVersion,AdapterRAM,PNPDeviceID | ConvertTo-Json -Compress"),
       "ollama_list":run_cmd([str(server),"list"]),"ollama_ps_original":run_cmd([str(server),"ps"]),
       "vulkan_backend_exists":vulkan.exists(),"llama_server_exists":llama.exists(),
       "vulkaninfo":run_cmd(["vulkaninfo","--summary"],timeout=45) if shutil.which("vulkaninfo") else "vulkaninfo not found on PATH",
       "rocminfo":run_cmd(["rocminfo"],timeout=45) if shutil.which("rocminfo") else "rocminfo not found on PATH"},
      "vulkan_device_listing":None,"device_tests":{}}
    if not llama.exists() or not vulkan.exists():
        report["diagnostic_error"]="This Ollama installation does not contain the expected Vulkan llama-server backend files. No GPU benchmark was started."
    else:
        env0=os.environ.copy(); env0["GGML_BACKEND_PATH"]=str(vulkan); env0["OLLAMA_VULKAN"]="1"; env0["OLLAMA_IGPU_ENABLE"]="1"
        listing=run_cmd([str(llama),"--list-devices"],env=env0,timeout=45)
        report["vulkan_device_listing"]=listing
        text=listing.get("stdout","")+"\n"+listing.get("stderr","")
        devices=[]
        for m in re.finditer(r"Vulkan\s*(\d+)\s*[:=]\s*([^\r\n]+)",text,re.I):
            devices.append({"index":int(m.group(1)),"label":m.group(2).strip()})
        report["vulkan_devices_parsed"]=devices
        if not devices:
            report["diagnostic_error"]="No Vulkan devices could be parsed from llama-server --list-devices. Review the full listing and server/backend files before attempting GPU tests."
        else:
            model_dir=os.environ.get("OLLAMA_MODELS") or str(Path.home()/".ollama"/"models")
            if not Path(model_dir).exists():
                report["diagnostic_error"]=f"Existing Ollama model directory was not found: {model_dir}. No isolated server was started."
            else:
                image_b64=base64.b64encode(png_rgb()).decode()
                for dev in devices:
                    idx=dev["index"]; label=dev["label"]
                    print(f"\n=== Vulkan{idx}: {label} ===")
                    port=free_port(); base=f"http://127.0.0.1:{port}"
                    env=os.environ.copy(); env.update({"OLLAMA_HOST":f"127.0.0.1:{port}","OLLAMA_MODELS":model_dir,
                      "OLLAMA_VULKAN":"1","OLLAMA_IGPU_ENABLE":"1","GGML_VK_VISIBLE_DEVICES":str(idx),
                      "GGML_BACKEND_PATH":str(vulkan),"OLLAMA_DEBUG":"2","OLLAMA_NOPRUNE":"1","OLLAMA_NOHISTORY":"1"})
                    log_path=Path(args.output_dir)/f"ollama-vulkan-{idx}.log"; log_path.parent.mkdir(parents=True,exist_ok=True)
                    result={"device_index":idx,"device_label":label,"env":{"OLLAMA_VULKAN":"1","OLLAMA_IGPU_ENABLE":"1","GGML_VK_VISIBLE_DEVICES":str(idx)},"server_log":str(log_path)}
                    proc=None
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
                                except Exception as exc: result["test_error"]=f"{type(exc).__name__}: {exc}"
                    except Exception as exc: result["server_error"]=f"{type(exc).__name__}: {exc}"
                    finally:
                        if proc is not None and proc.poll() is None:
                            proc.terminate()
                            try: proc.wait(timeout=15)
                            except subprocess.TimeoutExpired: proc.kill(); proc.wait(timeout=10)
                    try:
                        logtext=log_path.read_text(encoding="utf-8",errors="replace")
                        result["compute_log_lines"]=[ln for ln in logtext.splitlines() if "inference compute" in ln.lower() or "vulkan" in ln.lower() or "error" in ln.lower() or "failed" in ln.lower() or "integrated" in ln.lower() or "dropping" in ln.lower()][-100:]
                    except Exception as exc: result["log_read_error"]=str(exc)
                    report["device_tests"][f"Vulkan{idx}"]=result
    out=Path(args.output_dir); out.mkdir(parents=True,exist_ok=True)
    dest=out/f"lazy-gpu-benchmark-{datetime.datetime.now().strftime('%Y%m%d-%H%M%S')}.json"
    dest.write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding="utf-8")
    print(f"\nGPU diagnostic report saved: {dest.resolve()}")
    print("No installed versions, drivers, environment settings, LAZY files, or existing Ollama server were changed.")
    return 0 if any("text" in item or "vision" in item for item in report.get("device_tests", {}).values()) else 1

if __name__=="__main__": raise SystemExit(main())
