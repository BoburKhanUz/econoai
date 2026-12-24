#!/usr/bin/env python3
"""Record GPU temperature, clocks, power and throttle reasons while a command runs (stdlib only).

Written after the RTX 3060 laptop run at 08b7da5: the demo was 4-5 times slower than the run before, while
`bench_llm.py` right after it showed normal speed and the model fully on the GPU. Nothing recorded the GPU
during the slow run, so the cause stayed unknown. This script samples `nvidia-smi` every few seconds and
prints a summary: hottest temperature, lowest graphics clock while the GPU was busy, power draw against the
limit, and every throttle reason seen (thermal, power cap, ...).

Usage (on the laptop, from the repository):
  python3 scripts/gpu_monitor.py --out gpu.csv -- python3 scripts/demo_scenarios.py --base http://localhost:3010 \
      --repeat 3 --expect-llm --render --deep
  python3 scripts/gpu_monitor.py --out gpu.csv --seconds 600     # just watch for 10 minutes

The command's own output is shown as usual; the summary comes after it. Exit code: the command's exit code
(or 0 when only watching); 2 when nvidia-smi is missing.
"""

import argparse
import csv
import shutil
import subprocess
import sys
import threading
import time

FIELDS = [
    "timestamp",
    "temperature.gpu",
    "utilization.gpu",
    "clocks.sm",
    "clocks.max.sm",
    "power.draw",
    "power.limit",
    "memory.used",
    "pstate",
]
# Newer drivers call it clocks_event_reasons, older ones clocks_throttle_reasons; both are tried.
REASON_FIELDS = ["clocks_event_reasons.active", "clocks_throttle_reasons.active"]
# Bits of the reasons mask (NVML nvmlClocksEventReasons). GPU idle is normal and not a slowdown.
REASONS = {
    0x1: "gpu_idle",
    0x2: "applications_clocks_setting",
    0x4: "sw_power_cap",
    0x8: "hw_slowdown",
    0x10: "sync_boost",
    0x20: "sw_thermal_slowdown",
    0x40: "hw_thermal_slowdown",
    0x80: "hw_power_brake_slowdown",
    0x100: "display_clock_setting",
}
SLOWDOWNS = {"sw_power_cap", "hw_slowdown", "sw_thermal_slowdown", "hw_thermal_slowdown", "hw_power_brake_slowdown"}


def decode_reasons(value: str) -> list[str]:
    """'0x0000000000000024' -> ['sw_power_cap', 'sw_thermal_slowdown']; unknown text -> []."""
    try:
        mask = int(value.strip(), 16)
    except ValueError:
        return []
    return [name for bit, name in REASONS.items() if mask & bit]


def number(value: str) -> float | None:
    try:
        return float(value.strip())
    except ValueError:
        return None  # "[N/A]", "[Not Supported]"


def parse_line(line: str, fields: list[str]) -> dict[str, str] | None:
    parts = [p.strip() for p in line.split(",")]
    if len(parts) != len(fields):
        return None
    return dict(zip(fields, parts))


def query_fields(smi: str) -> list[str]:
    """FIELDS plus the first reasons field this driver accepts (none if neither works)."""
    for extra in REASON_FIELDS:
        r = subprocess.run(
            [smi, f"--query-gpu={','.join([*FIELDS, extra])}", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
        )
        if r.returncode == 0 and r.stdout.strip():
            return [*FIELDS, extra]
    return list(FIELDS)


def sample(smi: str, fields: list[str]) -> dict[str, str] | None:
    r = subprocess.run(
        [smi, f"--query-gpu={','.join(fields)}", "--format=csv,noheader,nounits"],
        capture_output=True,
        text=True,
    )
    if r.returncode != 0 or not r.stdout.strip():
        return None
    return parse_line(r.stdout.strip().splitlines()[0], fields)


def summarize(rows: list[dict[str, str]], busy_util: float = 50.0) -> list[str]:
    """Plain-text findings. Clock and power figures only count samples where the GPU was busy."""
    if not rows:
        return ["no samples recorded"]
    temps = [t for r in rows if (t := number(r.get("temperature.gpu", ""))) is not None]
    busy = [r for r in rows if (number(r.get("utilization.gpu", "")) or 0) >= busy_util]
    out = [f"samples: {len(rows)}, GPU busy (>= {busy_util:.0f}% utilization) in {len(busy)}"]
    if temps:
        out.append(f"temperature: min {min(temps):.0f} C, max {max(temps):.0f} C")
    clocks = [c for r in busy if (c := number(r.get("clocks.sm", ""))) is not None]
    max_clock = next((m for r in rows if (m := number(r.get("clocks.max.sm", ""))) is not None), None)
    if clocks:
        line = f"graphics clock while busy: min {min(clocks):.0f} MHz, median {sorted(clocks)[len(clocks) // 2]:.0f} MHz"
        out.append(line + (f" (max possible {max_clock:.0f} MHz)" if max_clock else ""))
    power = [p for r in busy if (p := number(r.get("power.draw", ""))) is not None]
    limit = next((m for r in rows if (m := number(r.get("power.limit", ""))) is not None), None)
    if power:
        out.append(f"power while busy: max {max(power):.0f} W" + (f" of limit {limit:.0f} W" if limit else ""))
    reason_key = next((f for f in REASON_FIELDS if f in rows[0]), None)
    if reason_key is None:
        out.append("throttle reasons: not reported by this driver")
    else:
        seen: dict[str, int] = {}
        for r in busy:
            for name in decode_reasons(r.get(reason_key, "")):
                seen[name] = seen.get(name, 0) + 1
        slow = {k: v for k, v in seen.items() if k in SLOWDOWNS}
        if slow:
            listed = ", ".join(f"{k} in {v} of {len(busy)} busy samples" for k, v in sorted(slow.items()))
            out.append(f"SLOWDOWN: the GPU was throttled while busy: {listed}")
        else:
            out.append("no thermal or power throttling while busy")
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--interval", type=float, default=5.0, help="seconds between samples (default 5)")
    parser.add_argument("--seconds", type=float, help="watch this long when no command is given")
    parser.add_argument("--out", help="CSV file for every sample")
    parser.add_argument("command", nargs=argparse.REMAINDER, help="-- command to run while sampling")
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command and not args.seconds:
        parser.error("give a command after -- or --seconds")

    smi = shutil.which("nvidia-smi")
    if smi is None:
        print("nvidia-smi not found: no NVIDIA driver on this machine", file=sys.stderr)
        return 2
    fields = query_fields(smi)
    rows: list[dict[str, str]] = []
    stop = threading.Event()

    def loop() -> None:
        while not stop.is_set():
            row = sample(smi, fields)
            if row is not None:
                rows.append(row)
            stop.wait(args.interval)

    thread = threading.Thread(target=loop, daemon=True)
    thread.start()
    code = 0
    try:
        if command:
            code = subprocess.call(command)
        else:
            time.sleep(args.seconds)
    except KeyboardInterrupt:
        code = 130
    finally:
        stop.set()
        thread.join(timeout=args.interval + 10)

    if args.out:
        with open(args.out, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
    print("\n=== GPU monitor ===")
    for line in summarize(rows):
        print(line)
    if args.out:
        print(f"every sample: {args.out}")
    return code


if __name__ == "__main__":
    sys.exit(main())
