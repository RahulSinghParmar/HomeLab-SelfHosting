"""Regression checks for isolated media backup and API fixtures."""
import tempfile
import unittest
from pathlib import Path

from homelab.config import ConfigError
from security.media_images.helpers import jellyfin_response
from security.media_images.trial import remove_seerr_log_aliases


class MediaImageFixtures(unittest.TestCase):
    def test_seerr_discards_only_generated_log_alias(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp)
            logs = config/'seerr/logs'
            logs.mkdir(parents=True)
            target = logs/'seerr-2026-12-13.log'
            target.write_bytes(b'fixture')
            alias = logs/'seerr.log'
            try:
                alias.symlink_to(target.name)
            except OSError:
                self.skipTest('filesystem does not allow test symlinks')
            self.assertEqual(remove_seerr_log_aliases(config), ['seerr.log'])
            self.assertEqual(target.read_bytes(), b'fixture')
            self.assertFalse(alias.is_symlink())
            alias.symlink_to('../seerr-2026-12-13.log')
            with self.assertRaises(ConfigError):
                remove_seerr_log_aliases(config)
            self.assertTrue(alias.is_symlink())

    def test_jellyfin_maps_expected_container_response_fields(self):
        self.assertEqual(
            jellyfin_response(b'{"items":[{"id":"fixture","path":"/media/fixture.mp4"}],"version":"12.4.0"}'),
            {'Items':[{'Id':'fixture','Path':'/media/fixture.mp4'}],'Version':'12.4.0'},
        )
