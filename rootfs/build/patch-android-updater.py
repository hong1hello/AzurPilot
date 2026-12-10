#!/usr/bin/env python3
"""把远程热更面板挂到 WebUI 的更新器页。

Android 宿主接管运行时更新后，原生更新器在 managedByAndroid 分支里只剩一句
「由宿主管理」，远程控制端既看不到版本也没法触发更新。这里在构建期把
`AndroidUpdater.tsx` 放进前端源码，并把那句提示换成面板组件。

两个上游的更新器页结构不同（一个用 PageTitle + `.panel`，一个用 `.panel
config-group`），所以用正则匹配「managedByAndroid 分支里引用
updater.androidManaged 的整段」，而不是写死一行文本。匹配不到时只告警不改文件：
前端少一个入口不影响构建，后端 `android.updater.*` 命令照样可用。

用法：
    python3 rootfs/build/patch-android-updater.py <frontend 目录>
"""

import re
import sys
from pathlib import Path

IMPORT_LINE = "import { AndroidUpdater } from './AndroidUpdater'\n"

BRANCH = re.compile(
    r"\{data\.managedByAndroid\s*&&\s*<section\s+className=\"panel[^\"]*\"\s*>.*?updater\.androidManaged.*?</section>\}",
    re.S,
)

REPLACEMENT = "{data.managedByAndroid && <AndroidUpdater note={ui('updater.androidManaged')} />}"


def patch(path: Path) -> bool:
    """把管理提示换成面板；已注入或匹配不到时返回 False。"""
    text = path.read_text(encoding='utf-8')
    if 'AndroidUpdater' in text:
        return False
    updated, count = BRANCH.subn(REPLACEMENT, text, count=1)
    if count != 1:
        return False
    first_import = re.search(r'^import .*$', updated, re.M)
    if first_import is None:
        return False
    updated = updated[:first_import.start()] + IMPORT_LINE + updated[first_import.start():]
    path.write_text(updated, encoding='utf-8')
    return True


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print('usage: patch-android-updater.py <frontend dir>', file=sys.stderr)
        return 2
    target = Path(argv[1]) / 'src' / 'pages' / 'Updater.tsx'
    if not target.is_file():
        print(f'::warning::找不到 {target}，跳过远程热更面板注入')
        return 0
    if patch(target):
        print('::notice::已注入远程热更面板 AndroidUpdater')
    else:
        print(f'::warning::{target} 未匹配到 managedByAndroid 分支或已注入，面板未挂载')
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv))
