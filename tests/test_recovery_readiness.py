"""Failure-proof and support-review gates; no destructive local runtime tests."""
import contextlib
import copy
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock
from homelab import recovery_readiness as module
from homelab.config import ConfigError


def proof():
    specification = module.policy()
    return {'kind':'homelab-failure-recovery-proof','contract':module.CONTRACT,'controller_commit':'a'*40,
            'application_source':specification['application_source'],'image_manifest_sha256':specification['image_manifest_sha256'],
            'target':'linux-amd64','checks':dict.fromkeys(module.FAULT_CHECKS,True),'documents':1,'fixture_sha256':'f'*64,
            'elapsed_seconds':300.0,'synthetic_only':True,'production_data_used':False,'physical_power_loss_tested':False,
            'database_upgrade_interruption_tested':False,'same_runner_independent_root':True,'phase9_complete':False}


def baseline():
    return {'posix-compatibility-summary.json':{'controller_commit':'b'*40},
            'portability-summary.json':{'controller_commit':'b'*40,'tagged_source':{'tag':'v0.8.0'},'documents':1},
            'windows-bootstrap-summary.json':{'controller_commit':'c'*40}}


class RecoveryReadinessTests(unittest.TestCase):
    def test_passing_available_checks_cannot_waive_missing_hardware(self):
        original=proof()
        with mock.patch.object(module,'load_baseline',return_value=baseline()):
            result=module.assess(Path('/unused'),original,'a'*40)
        self.assertEqual(result['failure_checks_passed'],22)
        self.assertEqual(len(result['blocking_gates']),5)
        self.assertTrue(result['available_automated_checks_passed'])
        self.assertFalse(result['phase9_complete'])
        self.assertFalse(result['ready_for_phase10'])
        self.assertEqual(result['status'],'incomplete')
        self.assertTrue(all(row.get('execution_allowed') is False for row in result['support_matrix'] if row['status']=='unverified'))
        self.assertEqual(original,proof())

    def test_every_actual_fault_gate_is_required(self):
        for name in module.FAULT_CHECKS:
            for value in (False,1,'true',None):
                data=proof(); data['checks'][name]=value
                with self.assertRaises(ConfigError): module.validate_fault_proof(data,'a'*40)

    def test_mixed_or_exaggerated_proofs_are_refused(self):
        for edit in ({'controller_commit':'b'*40},{'application_source':{}},{'target':'windows-amd64'},
                     {'documents':0},{'elapsed_seconds':float('nan')},{'elapsed_seconds':1801},
                     {'physical_power_loss_tested':True},{'database_upgrade_interruption_tested':True},
                     {'same_runner_independent_root':False},{'phase9_complete':True},{'production_data_used':True}):
            data=proof(); data.update(edit)
            with self.assertRaises(ConfigError): module.validate_fault_proof(data,'a'*40)

    def test_changed_baseline_bytes_cannot_be_accepted(self):
        with tempfile.TemporaryDirectory() as temporary:
            base=Path(temporary).resolve()
            for name in module.policy()['baseline_assets']: (base/name).write_text('{}')
            with self.assertRaises(ConfigError): module.load_baseline(base)

    def test_incomplete_cli_exits_two_and_preserves_no_overwrite(self):
        from homelab.cli import main
        with tempfile.TemporaryDirectory() as temporary:
            base=Path(temporary).resolve(); source=base/'fault.json'; source.write_text(json.dumps(proof()))
            output=base/'review.json'
            args=['portability','assess','--baseline-root',str(base),'--failure-proof',str(source),
                  '--controller-sha','a'*40,'--output',str(output)]
            with mock.patch.object(module,'load_baseline',return_value=baseline()), contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(main(args),2)
                before=output.read_bytes()
                self.assertEqual(main(args),2)
            self.assertEqual(output.read_bytes(),before)

    def test_hardware_is_observation_not_deployment_permission(self):
        report={'facts':{'platform':'linux'},'checks':[{'name':'docker-context','status':'block'}]}
        with mock.patch('homelab.doctor.diagnose',return_value=report): result=module.hardware_snapshot()
        self.assertFalse(result['local_runtime_prerequisites_observed'])
        self.assertFalse(result['mutations_performed'])
        self.assertFalse(result['execution_allowed'])
        self.assertFalse(result['storage_identity_verified'])

    def test_failure_worker_refuses_non_hosted_execution(self):
        from tools import phase9_failure_trial as worker
        with mock.patch.dict(worker.os.environ,{},clear=True), self.assertRaises(worker.TrialError):
            worker.attach_release(Path('/unused'),'a'*40)


if __name__=='__main__': unittest.main()
