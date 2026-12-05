"""渠道源码热更的离线用例：覆盖语义、备份往返、目标判定。

这些用例不联网、不起 proot，只验证「源码覆盖不能动配置」「备份能完整还原」
「没有源码包时必须回落 git」这三条最容易出事的不变量。
"""

import importlib.util
import json
import os
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

_OVERLAY = pathlib.Path(__file__).resolve().parents[1] / "overlays" / "android_update.py"
_spec = importlib.util.spec_from_file_location("android_update_under_test", _OVERLAY)
target = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = target
_spec.loader.exec_module(target)


def write(path: pathlib.Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


class OverlayTreeTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = pathlib.Path(self.tmp.name)
        self.source = self.base / "source"
        self.root = self.base / "root"

    def test_source_replaces_tree_but_keeps_user_data(self) -> None:
        write(self.source / "module/api/app.py", "NEW")
        write(self.source / "BUILD_MANIFEST", '{"azurpilot_commit":"a"}')
        write(self.root / "module/api/app.py", "OLD")
        write(self.root / "config/deploy.yaml", "user-config")
        write(self.root / "log/2026-12-01/task.txt", "runtime-log")
        write(self.root / "frontend/dist/index.html", "<html>old</html>")

        target.overlay_tree(self.source, self.root)

        self.assertEqual("NEW", (self.root / "module/api/app.py").read_text(encoding="utf-8"))
        self.assertEqual("user-config", (self.root / "config/deploy.yaml").read_text(encoding="utf-8"))
        self.assertTrue((self.root / "log/2026-12-01/task.txt").exists(), "运行日志必须保留")
        self.assertEqual("<html>old</html>",
                         (self.root / "frontend/dist/index.html").read_text(encoding="utf-8"),
                         "前端产物由单独的换入步骤负责，覆盖源码时不能碰")

    def test_backup_and_restore_roundtrip(self) -> None:
        write(self.root / "module/a.py", "V1")
        write(self.root / "config/deploy.yaml", "CONFIG")
        archive = self.base / "previous.tar.gz"

        target.backup_tree(self.root, archive)
        write(self.root / "module/a.py", "V2")
        target.restore_tree(self.root, archive)

        self.assertEqual("V1", (self.root / "module/a.py").read_text(encoding="utf-8"))
        self.assertEqual("CONFIG", (self.root / "config/deploy.yaml").read_text(encoding="utf-8"))


class ChannelTargetTest(unittest.TestCase):
    def test_missing_source_url_falls_back_to_git(self) -> None:
        with mock.patch.dict(os.environ, {target.DIST_ENV: "https://example.invalid/base"}):
            with mock.patch.object(target, "host_latest",
                                   return_value={"azurpilotCommit": "a" * 40}):
                self.assertEqual("", target.channel_source_target(), "没有源码包时不得走渠道路径")

    def test_source_url_present_enables_channel_path(self) -> None:
        with mock.patch.dict(os.environ, {target.DIST_ENV: "https://example.invalid/base"}):
            with mock.patch.object(target, "host_latest", return_value={
                "azurpilotCommit": "b" * 40,
                "sourceUrl": "https://example.invalid/base/source.tar.xz",
            }):
                self.assertEqual("b" * 40, target.channel_source_target())

    def test_malformed_commit_is_rejected(self) -> None:
        with mock.patch.dict(os.environ, {target.DIST_ENV: "https://example.invalid/base"}):
            with mock.patch.object(target, "host_latest", return_value={
                "azurpilotCommit": "master",
                "sourceUrl": "https://example.invalid/base/source.tar.xz",
            }):
                self.assertEqual("", target.channel_source_target())


class MirrorUrlTest(unittest.TestCase):
    def test_prefixes_only_github_urls(self) -> None:
        with mock.patch.dict(os.environ, {"AZURPILOT_ANDROID_GIT_MIRROR": "https://ghproxy.net/"}):
            self.assertEqual("https://ghproxy.net/https://github.com/o/r",
                             target.mirror_url("https://github.com/o/r"))
            self.assertEqual("https://gitlab.com/o/r", target.mirror_url("https://gitlab.com/o/r"))

    def test_no_mirror_keeps_url(self) -> None:
        with mock.patch.dict(os.environ, {"AZURPILOT_ANDROID_GIT_MIRROR": ""}):
            self.assertEqual("https://github.com/o/r", target.mirror_url("https://github.com/o/r"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
