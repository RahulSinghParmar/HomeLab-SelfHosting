"""Bounded application walkthrough evidence, separate from full production acceptance."""
from __future__ import annotations
import re
from . import __version__
from .config import ROOT, keys, load_json, need

CONTRACT = 'phase10-operator-walkthrough-v1'
CHECKS = {
    'toolkit_settings_upgrade_and_return', 'extracted_source_install',
    'private_configuration_verified', 'fresh_browser_and_monitor_checks',
    'module_restart_preserves_content', 'export_verified', 'independent_module_restore',
    'confirmation_refused', 'occupied_port_refused', 'tampered_export_refused',
    'upgrade_backup_verified', 'new_image_and_version_verified',
    'upgrade_preserves_rendered_content', 'health_failure_is_detected',
    'failed_target_not_auto_downgraded', 'old_image_recovered_from_backup',
    'recovery_uses_fresh_root', 'recovery_restart_preserves_content',
    'unrelated_containers_unchanged', 'owned_cleanup_completed',
}
SCOPES = {'production_services_changed', 'database_migration_tested', 'clean_windows_os_tested',
          'independent_human_tested', 'public_access_tested', 'phase10_complete',
          'stable_publication_allowed', 'private_inventory_published'}


def policy():
    value = load_json(ROOT / 'modules/releases/walkthrough.json')
    need(value['contract'] == CONTRACT and value['application'] == 'glance'
         and value['baseline_commit'] == '83b963a06b0559d775077b9ccd1e364ec6a52a1c'
         and value['baseline_archive_sha256'] == 'bd281f0c058a70eb838a7729083023458d4f674b7585824cf6cbb41e7cee0955'
         and value['target_image'] == load_json(ROOT/'modules/glance/image.json')['image']
         and all(value[name] is False for name in ('database_migration_tested',
                                                  'production_services_changed', 'stable_publication_allowed')),
         'Review changed walkthrough source, image or acceptance scope')
    return value


def verify(proof, controller_sha):
    keys(proof, {'kind','contract','controller_commit','version','host','source_archive_sha256',
                 'baseline_commit','checks','images','screenshots'} | SCOPES, 'Walkthrough proof')
    need(proof['kind'] == 'homelab-operator-walkthrough-proof' and proof['contract'] == CONTRACT
         and proof['controller_commit'] == controller_sha and proof['version'] == __version__
         and re.fullmatch('[a-f0-9]{40}', controller_sha), 'Walkthrough source mismatch')
    need(proof['host'] in ('windows-reference-docker-desktop','linux-hosted-amd64'), 'Unreviewed walkthrough host')
    specification = policy()
    need(proof['baseline_commit'] == specification['baseline_commit']
         and proof['images'] == {name:specification[name] for name in
                                ('source_image','source_version','target_image','target_version')},
         'Walkthrough image/source pair mismatch')
    need(set(proof['checks']) == CHECKS and all(value is True for value in proof['checks'].values()),
         'Actual walkthrough checks are incomplete')
    need(all(proof[name] is False for name in SCOPES), 'Walkthrough overstates production or migration scope')
    need(re.fullmatch('[a-f0-9]{64}', proof['source_archive_sha256']), 'Source archive identity required')
    need(set(proof['screenshots']) == {'installation.png','upgrade.png','recovery.png'}
         and all(re.fullmatch('[a-f0-9]{64}', value) for value in proof['screenshots'].values()),
         'Three synthetic rendered screenshots required')
    return {'kind':'homelab-operator-walkthrough-review','contract':CONTRACT,
            'controller_commit':controller_sha,'host':proof['host'], 'checks_passed':len(CHECKS),
            'selected_application':'glance','status':'passed-with-limited-scope',
            'database_migration_tested':False,'independent_human_tested':False,
            'phase10_complete':False,'stable_publication_allowed':False}
