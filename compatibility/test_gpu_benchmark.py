import importlib.util
from pathlib import Path

MODULE_PATH = Path(__file__).with_name("gpu_benchmark.py")
SPEC = importlib.util.spec_from_file_location("gpu_benchmark", MODULE_PATH)
gpu = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(gpu)

def test_parse_vulkan_devices_keeps_actual_indices_and_labels():
    devices = gpu.parse_vulkan_devices(
        "Available devices:\n"
        "  Vulkan0: AMD Radeon RX 9060 XT (16304 MiB, 15419 MiB free)\n"
        "  Vulkan1: Intel(R) UHD Graphics 730 (12168 MiB, 11400 MiB free)\n"
    )
    assert [d["index"] for d in devices] == [0, 1]
    assert "AMD Radeon" in devices[0]["label"]
    assert "Intel" in devices[1]["label"]

def test_amd_plan_separates_rocm_and_vulkan():
    devices = [
        {"index": 0, "label": "AMD Radeon RX 9060 XT (16 GiB)"},
        {"index": 1, "label": "Intel(R) UHD Graphics 730 (12 GiB)"},
    ]
    plan = gpu.build_test_plan("amd", devices, True)
    assert [x["key"] for x in plan] == ["AMD_ROCm", "AMD_Vulkan"]
    assert plan[0]["env"]["OLLAMA_LLM_LIBRARY"] == "rocm_v7_1"
    assert plan[0]["env"]["OLLAMA_VULKAN"] == "0"
    assert plan[1]["env"]["OLLAMA_LLM_LIBRARY"] == "vulkan"
    assert plan[1]["env"]["GGML_VK_VISIBLE_DEVICES"] == "0"

def test_intel_plan_uses_only_intel_vulkan_index():
    devices = [
        {"index": 0, "label": "AMD Radeon RX 9060 XT (16 GiB)"},
        {"index": 1, "label": "Intel(R) UHD Graphics 730 (12 GiB)"},
    ]
    plan = gpu.build_test_plan("intel", devices, True)
    assert [x["key"] for x in plan] == ["Intel_Vulkan"]
    assert plan[0]["env"]["OLLAMA_LLM_LIBRARY"] == "vulkan"
    assert plan[0]["env"]["GGML_VK_VISIBLE_DEVICES"] == "1"
    assert plan[0]["env"]["OLLAMA_IGPU_ENABLE"] == "1"

def test_missing_rocm_does_not_prevent_amd_vulkan_test():
    devices = [{"index": 0, "label": "AMD Radeon RX 9060 XT"}]
    plan = gpu.build_test_plan("amd", devices, False)
    assert [x["key"] for x in plan] == ["AMD_Vulkan"]

def test_pass_requires_expected_backend_device_and_gpu_allocation():
    result = {
        "backend": "Vulkan",
        "expected_device": "Intel(R) UHD Graphics 730",
        "text": {},
        "vision": {},
        "ollama_ps": {"stdout": "qwen2.5:3b  2.2 GB  100% GPU"},
    }
    log = 'time=... level=INFO msg="inference compute" library=Vulkan description="Intel(R) UHD Graphics 730"'
    assert gpu.classify_test(result, log) == "PASS"

def test_cpu_fallback_is_not_reported_as_gpu_pass():
    result = {
        "backend": "Vulkan",
        "expected_device": "Intel(R) UHD Graphics 730",
        "text": {},
        "ollama_ps": {"stdout": "qwen2.5:3b  2.2 GB  100% CPU"},
    }
    log = 'time=... level=INFO msg="inference compute" library=Vulkan description="Intel(R) UHD Graphics 730"'
    assert gpu.classify_test(result, log) == "INCONCLUSIVE"

def test_wrong_gpu_is_not_reported_as_pass():
    result = {
        "backend": "Vulkan",
        "expected_device": "Intel(R) UHD Graphics 730",
        "text": {},
        "ollama_ps": {"stdout": "qwen2.5:3b  2.2 GB  100% GPU"},
    }
    log = 'time=... level=INFO msg="inference compute" library=ROCm description="AMD Radeon RX 9060 XT"'
    assert gpu.classify_test(result, log) == "INCONCLUSIVE"

def test_amd_rocm_remains_testable_without_vulkan_devices():
    plan = gpu.build_test_plan("amd", [], True)
    assert [x["key"] for x in plan] == ["AMD_ROCm"]

def test_text_only_success_cannot_pass_full_gpu_benchmark():
    result = {
        "backend": "Vulkan",
        "expected_device": "Intel(R) UHD Graphics 730",
        "text": {},
        "ollama_ps": {"stdout": "qwen2.5:3b  2.2 GB  100% GPU"},
    }
    log = 'time=... level=INFO msg="inference compute" library=Vulkan description="Intel(R) UHD Graphics 730"'
    assert gpu.classify_test(result, log) == "INCONCLUSIVE"
