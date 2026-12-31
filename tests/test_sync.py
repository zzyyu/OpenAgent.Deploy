import os
from unittest import TestCase
from unittest.mock import patch

from scripts import sync


def release(tag, n, preview=False, draft=False):
    return dict(tag_name=tag, published_at=f"2026-12-{n:02}T00:00:00Z",
                draft=draft, prerelease=preview)


NAME = "openagent-engine"
FIRST = "0.4.0-rc.1"
HASH = sync.IMAGES[NAME]["amd64"]
ITEM = [NAME, FIRST, HASH]


class Rules(TestCase):
    def test_only_deployment_images(self):
        self.assertEqual(set(sync.IMAGES), {NAME, "openagent-router", "openagent.chat"})
        text = (sync.ROOT / "compose.acr.yml").read_text()
        self.assertEqual(text.count("image:"), 3)
        for name, spec in sync.IMAGES.items():
            version = "OPENAGENT_CHAT_VERSION" if name == "openagent.chat" else "OPENAGENT_VERSION"
            self.assertIn(f"{sync.DEST}/{name}:" + "${" + version + ":-latest}", text)
            self.assertEqual(spec["first"], FIRST)
            self.assertTrue(sync.DIGEST.fullmatch(spec["amd64"]))

    def test_release_window(self):
        rows = [release("v0.4.0", 6), release("v0.4.0-rc.2", 5), release("v0.5.0", 7, True),
                release("v0.3.0", 1), release("v"+FIRST, 2, True), release("v0.6.0", 8, draft=True),
                release("vtest", 3), release("v1.0.0;echo", 4)]
        self.assertEqual(sync.versions(rows, FIRST),
                         [(FIRST, True), ("0.4.0-rc.2", True), ("0.4.0", False), ("0.5.0", True)])

    def test_latest_requires_stable_release(self):
        releases = [release("v"+FIRST, 2, True)]
        with patch.object(sync, "IMAGES", {NAME: sync.IMAGES[NAME]}), \
             patch.object(sync, "releases", return_value=releases), \
             patch.object(sync, "report"), patch.object(sync, "reg", return_value=HASH):
            self.assertEqual(sync.plan(), [ITEM])
            releases.append(release("v0.4.0", 3))
            self.assertEqual(sync.plan()[-1], [NAME, "latest", HASH])

    @patch.dict(os.environ, ACR_USERNAME="test", ACR_PASSWORD="dummy")
    def test_no_overwrite_and_no_redundant_writes(self):
        with patch.object(sync, "reg", return_value=HASH) as reg, patch.object(sync, "report"):
            sync.publish([ITEM])
            self.assertEqual(reg.call_count, 1)
            reg.return_value = "sha256:" + "1" * 64
            with self.assertRaises(ValueError):
                sync.publish([ITEM])
            with self.assertRaises(ValueError):
                sync.publish([["other", FIRST, HASH]])
            self.assertEqual(reg.call_count, 2)

    @patch.dict(os.environ, ACR_USERNAME="test", ACR_PASSWORD="dummy")
    def test_push_by_digest_then_anonymous_verification(self):
        with patch.object(sync, "reg", side_effect=[None, "linux/amd64", "", "", HASH, "linux/amd64"]) as reg, \
             patch.object(sync, "report"):
            sync.publish([ITEM])
            calls = reg.call_args_list
            self.assertEqual(calls[3].args[2], f"{sync.SOURCE}/{NAME}@{HASH}")
            self.assertIn("login", calls[3].kwargs)
            self.assertFalse(calls[4].kwargs)
            self.assertFalse(calls[5].kwargs)
