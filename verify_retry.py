"""Verify both the failed source trial and its single structure-only retry."""
from pathlib import Path
import runpy
import sys

if __name__=='__main__':
    if not __debug__:raise SystemExit('Run without -O')
    verify=runpy.run_path(str(Path(__file__).with_name('verify_trial.py')))['verify']
    verify('her10-evidence')
    verify(sys.argv[1],retry=True)
