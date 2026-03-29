# Windows Environment Fix Notes - 2026-03-28

## Environment Used

- Machine: Windows MSI host
- Shell: Windows PowerShell
- Python: `3.13.5` from `C:\Python313\python.exe`
- WSL2: unavailable on this machine (`wsl --status` reported WSL not installed)

## Environment Changes

1. Checked WSL2 availability and confirmed it was not installed.
2. Checked native package managers and confirmed `winget` and Chocolatey were present.
3. Attempted `choco install make -y --no-progress`, but the non-elevated shell could not install into `C:\ProgramData\chocolatey\`.
4. Added a non-admin user-local `make` shim at `C:\Users\Danish Khan\AppData\Local\Microsoft\WindowsApps\make.cmd`, which is already on `PATH`.
5. Found two narrow cross-platform repo issues and fixed them in the Windows rerun copy:
   - `tests/test_literature_scorecard_v1.py` compared Windows `Path(...)` strings against POSIX-style repo references.
   - `benchmarks/realworld/literature_scorecard_v1.py` and `benchmarks/realworld/common.py` wrote platform-dependent line endings instead of LF-stable output.

## Manifest Commands Rerun From Repo Root

```powershell
make literature-scorecard-v1
make test
make realworld
make residency-policy
make lint
```

## Final Result

- All five manifest commands passed after the environment fix and the narrow cross-platform repo fix.
- The four expected `exp56` files were independently reproduced on this Windows machine.
- No environment blocker remains for the Windows validation manifest on this machine.
