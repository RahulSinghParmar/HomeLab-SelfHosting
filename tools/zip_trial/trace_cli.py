"""Record only exception types, numeric codes, filenames and line numbers."""
import os, runpy, sys, traceback

def trace(frame, event, arg):
    if frame.f_code.co_name != 'main' or frame.f_globals.get('__name__') != 'homelab.cli':
        return None
    if event == 'exception':
        kind, error, tb = arg
        while error is not None:
            print('TRACE',type(error).__name__, [i if isinstance(i,int) else None for i in
                  [getattr(error,x,None) for x in ('errno','winerror','code')]],
                  [(os.path.basename(v.filename),v.name,v.lineno) for v in traceback.extract_tb(error.__traceback__ or tb)][-7:],
                  file=sys.stderr)
            error = error.__cause__
    return trace

sys.settrace(trace)
runpy.run_path('homelab_cli.py',run_name='__main__')
