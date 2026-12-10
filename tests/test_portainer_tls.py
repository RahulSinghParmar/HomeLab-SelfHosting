"""Portainer must reject a different TLS identity before transmitting credentials."""
import hashlib
import http.client
import ssl
import unittest
from unittest import mock
from homelab import portainer


class PortainerTLSTests(unittest.TestCase):
    def test_wrong_leaf_pin_refuses_before_headers_or_password_are_written(self):
        socket = mock.Mock()
        socket.getpeercert.return_value = b'synthetic peer DER'
        connection = portainer.PinnedHTTPSConnection('127.0.0.1',expected_digest='0'*64)
        def connected(current): current.sock=socket
        with mock.patch.object(http.client.HTTPSConnection,'connect',autospec=True,side_effect=connected):
            with self.assertRaises(ssl.SSLCertVerificationError):
                connection.request('POST','/api/auth',body=b'synthetic private payload')
        socket.sendall.assert_not_called()
        socket.close.assert_called_once()

    def test_matching_leaf_can_send_after_the_tls_handshake(self):
        socket = mock.Mock()
        socket.getpeercert.return_value = b'synthetic peer DER'
        connection = portainer.PinnedHTTPSConnection('127.0.0.1',expected_digest=hashlib.sha256(b'synthetic peer DER').hexdigest())
        def connected(current): current.sock=socket
        with mock.patch.object(http.client.HTTPSConnection,'connect',autospec=True,side_effect=connected):
            connection.request('GET','/api/status')
        socket.sendall.assert_called_once()

    def test_certificate_lookup_failure_prevents_any_http_request(self):
        with (mock.patch.object(portainer,'owned_tls',side_effect=portainer.ConfigError('Synthetic trust refusal')),
              mock.patch('urllib.request.build_opener') as opener):
            with self.assertRaises(portainer.ConfigError): portainer.api({'port':19443},'/api/auth',payload={'Password':'synthetic'})
        opener.assert_not_called()


if __name__=='__main__': unittest.main()
