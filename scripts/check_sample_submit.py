"""Expand the staged sample.sub with HTCondor 24's offline Submit.jobs API."""
import os
from pathlib import Path

import classad
import htcondor


def main():
    submit = htcondor.Submit(Path("sample.sub").read_text())
    if submit.getQArgs().strip() != "1":
        raise SystemExit("Expected one queued job")
    job, = submit.jobs()
    expected = {
        "JobUniverse": 5,  # vanilla
        "RequestCpus": 1, "RequestMemory": 128, "RequestDisk": 32768,
        "ShouldTransferFiles": "YES", "WhenToTransferOutput": "ON_EXIT",
        "TransferInput": "sample_int_trace.gz",
        "Args": "-b -N -B core -K brtc=4096,mht=2048,width=4 sample_int_trace.gz",
        "Cmd": str(Path("cbp-static").resolve()),
    }
    for key, value in expected.items():
        if job[key] != value:
            raise SystemExit(f"{key}: expected {value!r}, got {job[key]!r}")
    if not Path(job["Cmd"]).is_file() or not os.access(job["Cmd"], os.X_OK):
        raise SystemExit("Stage the executable and mark it executable")
    if not Path(job["TransferInput"]).is_file():
        raise SystemExit("Stage the executable and trace before validating")
    for arch, os_name, should_match in (
        ("X86_64", "LINUX", True), ("AARCH64", "LINUX", False), ("X86_64", "WINDOWS", False)
    ):
        slot = classad.ClassAd(dict(Arch=arch, OpSys=os_name, Disk=32768,
                                   Memory=128, Cpus=1, HasFileTransfer=True))
        if slot.matches(job) != should_match:
            raise SystemExit(f"Unexpected matchmaking result for {arch} {os_name}")
    print(job)


if __name__ == "__main__":
    main()
