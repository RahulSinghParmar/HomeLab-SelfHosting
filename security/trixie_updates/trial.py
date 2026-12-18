"""Hosted-only paired scans and application trials. No production endpoints or credentials."""
import json
import os
from datetime import datetime, timezone
from pathlib import Path
import sys
import traceback

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from homelab.config import need
from homelab.io import write_private
from security.custom_images.verify import CHECKS as CUSTOM
from security.personal_data.functional import CHECKS as DATA
from security.personal_data.trial import safe_reason
from security.trixie_updates import build, functional


def expected(profile):
    batch,name,_ = build.ROLES[profile]
    if batch == 1:
        return (CUSTOM[name] - functional.VERSION_CHECKS) | {functional.PACKAGE_CHECK}
    return DATA


def main(profile):
    r = None
    try:
        ref = os.environ['GITHUB_SHA']
        out = Path(os.environ['RUNNER_TEMP']) / 'paired-evidence'
        r, supporting, changes = build.paired(profile,out.parent/'paired-run',ref)
        os.environ.clear()
        os.environ.update(r.env)
        out.mkdir(mode=0o700)
        r.prepare_scanner()
        for phase in ('before','after'):
            r.scan(phase)
            write_private(out/(phase+'-sbom.json'),r.sboms[phase])
        test = functional.Custom if build.ROLES[profile][0]==1 else functional.Personal
        checks,details = test(r).run()
        need(len(checks) == len(expected(profile)) and set(checks) == expected(profile),
             'Incomplete paired upgrade trial')
        need(not r.text(['docker','ps','-aq']), 'Unexpected test container remains')
        result = dict(kind='trixie-paired-v1',controller=ref,profile=profile,history=build.HISTORY,
                      platform='linux/amd64',supporting=supporting,package_changes=changes,
                      scanner='0.77.0',database=r.database,scans=r.scans,contexts=r.contexts,images=r.images,
                      checks=checks,details=details,completed=datetime.now(timezone.utc).isoformat(),
                      services_changed=False,production_data_used=False,publication_allowed=False,
                      defaults_promoted=False,host_kernel_updated=False)
        write_private(out/'proof.json',result)
        print(json.dumps(dict(profile=profile,checks=len(checks),counts={
              k:v['vulnerability_counts'] for k,v in r.scans.items()})))
    except Exception as exc:
        print(json.dumps(dict(stage=getattr(r,'stage','initialization'),failure=type(exc).__name__,
              reason=safe_reason(exc),stack=[(Path(t.filename).name,t.name,t.lineno)
              for t in traceback.extract_tb(exc.__traceback__) if Path(t.filename).resolve().is_relative_to(ROOT)])))
        raise SystemExit(2)


if __name__ == '__main__':
    main(sys.argv[1])
