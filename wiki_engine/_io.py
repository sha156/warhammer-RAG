"""wiki_engine/_io.py — 关键产物 I/O 小工具（wiki_engine 与 wiki_compile 两包共用）。

- atomic_write_text：独占创建同目录唯一临时文件后 os.replace 原子落盘，
  避免写盘中途崩溃留下半截文件（pairing.json / terms.json / wiki 页面与索引）。
- .gen_hashes.json：synthesize 生成内容的哈希登记表（relpath → sha256），
  用于检测 wiki 页面是否被人工编辑过，防止重跑时静默覆盖（见 synthesize.py）。
"""
from __future__ import annotations

import hashlib
import json
import os
import stat
import uuid
from pathlib import Path
from typing import Dict, Optional

# 生成内容哈希登记表文件名（放在 wiki_root 下，以点开头不进 Obsidian 视野）
GEN_HASHES_NAME = ".gen_hashes.json"


class GenHashesCorrupt(RuntimeError):
    """哈希登记表损坏。**不许降级成空表**（审查 R2-M7）：空表会让「检测到人工编辑
    就跳过覆盖」这道保护整个消失（`registered is None` ⇒ 无条件覆盖），而不是变严。"""


def atomic_write_text(path: Path, text: str, encoding: str = "utf-8",
                      newline: Optional[str] = None) -> None:
    """原子写文本：先写同目录临时文件，再 os.replace 覆盖目标。

    os.replace 在 Windows / POSIX 上均为原子替换（同一文件系统内）。

    newline 默认 None＝随平台（Windows 上 \\n 会被写成 \\r\\n），这是 wiki 下
    1800+ 个 .md 既有产物的行尾，**不要改**，改了就是一次全库假 diff。
    传 "\\n" 可强制 LF——机器读的产物（如 indexes/keywords.json）需要它：
    这类文件在 Windows 本机和 Linux CI/容器里都会被重新生成，行尾随平台漂移
    会让同样的数据每次都产生整文件 diff。
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Do not open a predictable <target>.tmp: it may be an externally planted
    # symlink. O_EXCL also rejects collisions/links at the unique candidate.
    # 0666 lets the kernel apply the normal new-file umask without changing the
    # process umask (mkstemp's 0600 would hide public wiki files from API users).
    try:
        previous = path.lstat()
    except FileNotFoundError:
        previous = None
    mode = (stat.S_IMODE(previous.st_mode)
            if previous is not None and stat.S_ISREG(previous.st_mode) else None)
    for _ in range(100):
        tmp = path.with_name(".{}-{}.tmp".format(path.name, uuid.uuid4().hex))
        try:
            fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_EXCL
                         | getattr(os, "O_BINARY", 0), 0o666)
        except FileExistsError:
            continue
        break
    else:
        raise FileExistsError("Unable to create exclusive temporary file for {}".format(path))
    try:
        # fdopen supports newline on Python 3.9; transfer descriptor ownership
        # only after it succeeds, and close the Windows handle before replace.
        fh = os.fdopen(fd, "w", encoding=encoding, newline=newline)
        fd = None
        try:
            fh.write(text)
        except BaseException:
            try:
                fh.close()
            except BaseException:
                pass
            raise
        else:
            fh.close()
        if mode is not None:
            os.chmod(tmp, mode)
        os.replace(tmp, path)
        tmp = None  # No path remains ours after a successful publication.
    finally:
        # BaseException includes cancellation. Best-effort cleanup must never
        # mask the original write/replace exception or KeyboardInterrupt.
        # Only the successfully created candidate is ours to clean up.
        if fd is not None:
            try:
                os.close(fd)
            except BaseException:
                pass
        if tmp is not None:
            try:
                tmp.unlink()
            except PermissionError:
                # Windows cannot unlink an owned read-only candidate if replace
                # failed after copying a read-only target's permission bits.
                if os.name == "nt":
                    try:
                        os.chmod(tmp, stat.S_IWRITE)
                        tmp.unlink()
                    except BaseException:
                        pass
            except BaseException:
                pass


def text_sha256(text: str) -> str:
    """文本内容的 sha256 十六进制摘要。"""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def load_gen_hashes(wiki_root: Path) -> Dict[str, str]:
    """读取生成内容哈希登记表。**文件不存在**返回空表（首次生成的正常情形）；
    **损坏/结构异常**抛 `GenHashesCorrupt`（审查 R2-M7）。

    为什么损坏不能也返回空表：调用链是
    `load_gen_hashes → {} → entity_pages._write 里 registered is None → 无条件覆盖`，
    于是「检测到人工编辑就跳过覆盖」这道保护在登记表损坏时**不是变严而是整个消失**，
    `report["conflicts"]` 恒为空，CLI 还照常打印一切正常。安全降级的方向应当是
    「宁可不写」或至少吼一声，不是「静默放行全部覆盖」。
    """
    path = Path(wiki_root) / GEN_HASHES_NAME
    if not path.exists():
        return {}
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise GenHashesCorrupt(
            f"{path} 读不出来（{exc}）——人工编辑保护会整个失效，"
            f"先修好或删掉它再跑") from exc
    try:
        data = json.loads(raw)
    except ValueError as exc:
        raise GenHashesCorrupt(
            f"{path} 不是合法 JSON（{exc}）——人工编辑保护会整个失效，"
            f"先修好或删掉它再跑") from exc
    if not isinstance(data, dict):
        raise GenHashesCorrupt(
            f"{path} 顶层不是对象（实际 {type(data).__name__}）——"
            f"人工编辑保护会整个失效，先修好或删掉它再跑")
    return {k: v for k, v in data.items()
            if isinstance(k, str) and isinstance(v, str)}


def save_gen_hashes(wiki_root: Path, hashes: Dict[str, str], *, newline: Optional[str] = None) -> None:
    """原子写回哈希登记表。"""
    atomic_write_text(
        Path(wiki_root) / GEN_HASHES_NAME,
        json.dumps(hashes, ensure_ascii=False, indent=1, sort_keys=True), newline=newline)
