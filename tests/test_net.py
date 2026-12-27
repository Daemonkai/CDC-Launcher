import ssl
import unittest
import urllib.error
from unittest import mock

from cdclauncher import net

OLD = """
-----BEGIN CERTIFICATE-----
MIIBVjCB/aADAgECAgEBMAoGCCqGSM49BAMCMBMxETAPBgNVBAMMCFRlc3Qgb2xk
MB4XDTIwMDEwMTAwMDAwMFoXDTIxMDEwMTAwMDAwMFowEzERMA8GA1UEAwwIVGVz
dCBvbGQwWTATBgcqhkjOPQIBBggqhkjOPQMBBwNCAATV16eS84poLGsDcPMKPcz8
z4aatYaL4/vRup/V6KMysvlW3/ZGknc0fRfVud6voQ9PsZZ+ahtLxxn3tsro5vxV
o0IwQDAPBgNVHRMBAf8EBTADAQH/MA4GA1UdDwEB/wQEAwICBDAdBgNVHQ4EFgQU
no2OuWzgwgr5wPseSX8atfmQGU4wCgYIKoZIzj0EAwIDSAAwRQIgW4JlbViKJjDa
sssWQNtB0q0lLUFxyYxiiE2dZj2q5tgCIQD4FUF4vUgDJ3cPfGSVcV1v3KZ20uJ7
fNP8vAWuRVIqMw==
-----END CERTIFICATE-----
"""
NEW = """
-----BEGIN CERTIFICATE-----
MIIBVzCB/6ADAgECAgECMAoGCCqGSM49BAMCMBMxETAPBgNVBAMMCFRlc3QgbmV3
MCAXDTIwMDEwMTAwMDAwMFoYDzIxMjAwMTAxMDAwMDAwWjATMREwDwYDVQQDDAhU
ZXN0IG5ldzBZMBMGByqGSM49AgEGCCqGSM49AwEHA0IABJL5BxDyGDGt2gS2znZc
Meo8vFiPS3hl8MNXYdezrqkpAtnCPfuraryaxgmSySGiyyVIo3AClbk0k5LO5/Ge
0WGjQjBAMA8GA1UdEwEB/wQFMAMBAf8wDgYDVR0PAQH/BAQDAgIEMB0GA1UdDgQW
BBQUEJT0Be+lr7bL19WrJFgO0sljvzAKBggqhkjOPQQDAgNHADBEAiAZcSSjUaAP
bya7g42ePpXhFpB2gLe33zXxxEb2PaC7vwIgc2EiCD+FWvy3sY/uS8Q5Qvg1LyIa
4b9efMfriBdpZNU=
-----END CERTIFICATE-----
"""


class NetTest(unittest.TestCase):
    def setUp(self):
        net.certificates.cache_clear()
        self.addCleanup(net.certificates.cache_clear)

    def names(self, *stores):
        with mock.patch.object(ssl, "enum_certificates",
                               side_effect=stores):
            context = net.certificates()
        self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
        self.assertTrue(context.check_hostname)
        return [c["subject"][0][0][1] for c in context.get_ca_certs()]

    def test_skips_expired_certificates(self):
        old, new = map(ssl.PEM_cert_to_DER_cert, (OLD.strip(), NEW.strip()))
        kind, web = "x509_asn", {ssl.Purpose.SERVER_AUTH.oid}
        self.assertEqual(self.names([(new, kind, True)],
                                    [(old, kind, True),
                                     (b"junk", kind, True)]), ["Test new"])
        net.certificates.cache_clear()
        self.assertEqual(self.names([(old, kind, web)], [(new, kind, web)]),
                         ["Test new"])

    def test_only_certificates_for_servers(self):
        old, new = map(ssl.PEM_cert_to_DER_cert, (OLD.strip(), NEW.strip()))
        with mock.patch.object(net, "expired", return_value=False):
            self.assertEqual(self.names(
                [(old, "x509_asn", {"1.2.3"}), (new, "x509_asn", True)],
                [(old, "pkcs_7_asn", True)]), ["Test new"])

    def test_says_what_is_wrong(self):
        error = ssl.SSLCertVerificationError(1, "failed")
        error.verify_message = "certificate has expired."
        self.assertEqual(net.explain(urllib.error.URLError(error)),
                         "No secure connection: certificate has expired.")
        self.assertEqual(net.explain(urllib.error.URLError("x")),
                         "No connection to the server.")


if __name__ == "__main__":
    unittest.main()
