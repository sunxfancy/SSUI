"""Drama 3 Q4 placement estimates based on measured llama.cpp Vulkan peaks."""
import os
import re
import subprocess


def choose_layers(free_mib):
    # Reserve headroom for transient decoder allocations and desktop use.
    for required, count in ((30000, 0), (28000, 4), (26000, 8),
                            (22500, 16), (15500, 32), (11500, "all")):
        if free_mib >= required:
            return count
    return None


def auto_args(executable):
    def probe(command):
        return subprocess.check_output(command, timeout=12, stderr=subprocess.STDOUT,
                                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                                       text=True, errors="replace")

    try:
        devices = re.findall(r"^\s*([\w.-]+): .*?\((\d+) MiB, (\d+) MiB free\)",
                             probe([executable, "--list-devices"]), re.M)
        if not devices:
            raise ValueError("no GPU memory report")
        device, total, free = devices[0]
        free = int(free)
        if os.name == "nt":
            # Vulkan may report this process's budget even when other jobs occupy VRAM.
            used = probe(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                          "$ErrorActionPreference='Stop'; (Get-CimInstance "
                          "Win32_PerfFormattedData_GPUPerformanceCounters_GPUAdapterMemory | "
                          "Measure-Object DedicatedUsage -Maximum).Maximum"])
            free = min(free, int(total) - int(used.strip()) // 1048576)
        count = choose_layers(free)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        raise RuntimeError("Drama 3 cannot measure free VRAM. Select manual placement.") from exc
    if count is None:
        raise RuntimeError(f"Drama 3 auto: {free} MiB available. Free VRAM or select manual placement.")
    print(f"Drama 3 auto: {device}, {free} MiB available, CPU expert layers={count}", flush=True)
    return ["--device", device, "-ngl", "99", "-nr"] + (
        ["-cmoe"] if count == "all" else ["-ncmoe", str(count)])
