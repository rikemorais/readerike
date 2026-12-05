"""System resource sampling — CPU and RAM snapshots for live job stats."""

import os

import psutil

_process = psutil.Process(os.getpid())


def sample() -> dict[str, float]:
    """Return a snapshot of system-wide and API-process resource usage.

    Uses non-blocking ``cpu_percent`` calls: the first sample after process
    start may read 0.0 since there is no prior interval to compare against,
    but every subsequent call (e.g. on a polling loop) reflects real usage
    since the previous call.

    Returns:
        A dict with:
            cpu_percent: system-wide CPU utilization (%).
            ram_percent: system-wide RAM utilization (%).
            ram_used_mb: system-wide RAM in use, in MB.
            ram_total_mb: total system RAM, in MB.
            process_cpu_percent: CPU utilization of the API process (%).
            process_ram_mb: resident memory of the API process, in MB.
    """
    vm = psutil.virtual_memory()
    return {
        "cpu_percent": psutil.cpu_percent(interval=None),
        "ram_percent": vm.percent,
        "ram_used_mb": round(vm.used / (1024 * 1024), 1),
        "ram_total_mb": round(vm.total / (1024 * 1024), 1),
        "process_cpu_percent": _process.cpu_percent(interval=None),
        "process_ram_mb": round(_process.memory_info().rss / (1024 * 1024), 1),
    }
