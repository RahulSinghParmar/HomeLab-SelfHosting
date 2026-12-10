"""Verify limited stateful remediation evidence without granting production approval."""
import re
from .config import ROOT, keys, load_json, need

CONTRACT='stateful-security-upgrade-v1'
CHECKS={'baseline-nonempty-content','application-consistent-pre-upgrade-backup',
        'different-application-binary-version','upgraded-content-preserved',
        'upgraded-restart-persistence','controlled-candidate-outage',
        'fresh-root-old-version-content-recovery','recovered-restart-persistence',
        'unrelated-containers-unchanged','current-default-fresh-install',
        'current-default-consistent-backup','current-default-content-recovery',
        'current-default-restart-persistence'}
REFUSALS={'production_services_changed','credentials_published','database_migration_interruption_tested',
          'old_binary_on_migrated_data','universal_compatibility_claimed','stable_production_approval'}


def verify(proof,controller_sha):
    keys(proof,{'kind','contract','controller_commit','module','status','platform','candidate_version',
                'observed_application_versions','before_images','after_images','baseline_source_sha256',
                'backup_manifest_sha256','checks'}|REFUSALS,'Stateful security upgrade proof')
    need(re.fullmatch('[a-f0-9]{40}',controller_sha) and proof['controller_commit']==controller_sha
         and proof['kind']=='homelab-stateful-security-upgrade' and proof['contract']==CONTRACT
         and proof['status']=='passed' and proof['platform']=='linux/amd64','Upgrade source/execution mismatch')
    policy=load_json(ROOT/'modules/releases/security-upgrades.json')
    need(proof['module'] in policy['modules'] and policy['contract']==CONTRACT,'Unknown remediation scope')
    selected=policy['modules'][proof['module']]
    need(proof['before_images']==selected['before_services'] and proof['after_images']==selected['services']
         and proof['candidate_version']==selected['version']
         and proof['baseline_source_sha256']==policy['baseline']['sha256'],'Image or baseline source mismatch')
    need(proof['observed_application_versions']=={'before':selected['before_version'],
              'after':selected['version'].split('-')[0],'recovered':selected['before_version']},
         'Actual new and recovered binary versions must match the tested image pair')
    need(isinstance(proof['checks'],list) and len(proof['checks'])==len(CHECKS)
         and set(proof['checks'])==CHECKS and re.fullmatch('[a-f0-9]{64}',proof['backup_manifest_sha256']),
         'Migration, backup, independent recovery or unrelated-container evidence missing')
    need(all(proof[key] is False for key in REFUSALS),'Upgrade proof overstates production or compatibility scope')
    return {'kind':'homelab-stateful-security-upgrade-review','controller_commit':controller_sha,
            'module':proof['module'],'status':'passed-with-limited-scope','checks_passed':len(CHECKS),
            'stable_production_approval':False,'production_services_changed':False}
