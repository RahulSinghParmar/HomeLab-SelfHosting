"""Public-image comparisons cannot accept private registries or promote untested images."""
import unittest
from unittest.mock import patch
from homelab.config import ConfigError
from tools.security_candidate_trial import validate_pairs


class CandidateTests(unittest.TestCase):
    def test_requires_pinned_same_publisher_public_pairs(self):
        before='docker.io/example/application@sha256:'+'a'*64
        after='docker.io/example/application@sha256:'+'b'*64
        with patch('tools.security_candidate_trial.review.images',return_value=[before]):
            value={'contract':'security-candidate-comparison-v1','pairs':[{'id':'app','before':before,'after':after}]}
            self.assertEqual(validate_pairs(value),value['pairs'])
            for candidate in ('example/application:latest','http://127.0.0.1:8000','private.invalid/app@sha256:'+'c'*64):
                with self.subTest(candidate=candidate),self.assertRaises(ConfigError):
                    validate_pairs({**value,'pairs':[{'id':'app','before':before,'after':candidate}]})
            with self.assertRaises(ConfigError): validate_pairs({**value,'pairs':value['pairs']*2})

    def test_empty_oversized_and_unknown_fields_refused(self):
        with patch('tools.security_candidate_trial.review.images',return_value=[]):
            for value in ({'contract':'unknown','pairs':[]},
                          {'contract':'security-candidate-comparison-v1','pairs':[]},
                          {'contract':'security-candidate-comparison-v1','pairs':[{}]*49},
                          {'contract':'security-candidate-comparison-v1','pairs':[],'credentials':'forbidden'}):
                with self.subTest(value=list(value)),self.assertRaises(ConfigError): validate_pairs(value)
