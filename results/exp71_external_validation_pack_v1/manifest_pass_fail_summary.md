# Manifest Pass/Fail Summary

## Accepted Manifest Run
- Run type: recreated detached clean worktree with login shell
- Result: `passed`
- Commands passed: `5/5`
- Expected files reproduced: `4/4`
- Tolerance rules: passed

## Discarded Setup Attempt
- Run type: detached worktree wrapped by a bare non-login shell
- Result: `failed`
- Failure shape:
  - `make test` failed under Xcode Python `3.9`
  - `make residency-policy` failed under Xcode Python `3.9`
- Root cause:
  - inner non-login shell resolution fell back to `/Applications/Xcode.app/.../python3.9`
  - that interpreter cannot import the repo's `type1 | type2` union syntax path used by `simulator/operators/word64.py`
- Disposition:
  - keep as setup evidence only
  - do not count it as the accepted local validation result
  - use the recreated clean login-shell rerun instead
