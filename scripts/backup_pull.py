#!/usr/bin/env python3
"""本地一键备份：让服务器生成快照（含图片附件），并下载 ZIP 到桌面。

用法（双击 backup_pull.bat 即可）：
    python backup_pull.py                 # 线上地址，提示输入访问密码
    python backup_pull.py --pin 你的密码   # 非交互
    python backup_pull.py --out D:/备份    # 指定保存目录
    python backup_pull.py --base http://127.0.0.1:8000 --sharecode ""   # 本地后端

只依赖 Python 标准库。
"""
from __future__ import annotations

import argparse
import getpass
import io
import json
import os
import sys
import zipfile
from http.cookiejar import CookieJar
from pathlib import Path
from urllib import error, parse, request

DEFAULT_BASE = "http://154.222.31.241"
DEFAULT_SHARECODE = ""
KEY_TABLES = [
    ("records", "日记"),
    ("favorites", "收藏"),
    ("favorite_tags", "收藏标签"),
    ("ledger_entries", "账本"),
    ("sessions", "会话"),
    ("messages", "消息"),
]


def _print_utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


class Client:
    def __init__(self, base: str, sharecode: str, timeout: int = 90):
        self.base = base.rstrip("/")
        self.sharecode = (sharecode or "").strip()
        self.timeout = timeout
        self.opener = request.build_opener(
            request.ProxyHandler({}),
            request.HTTPCookieProcessor(CookieJar()),
        )

    def _url(self, path: str) -> str:
        url = self.base + path
        if self.sharecode:
            url += ("&" if "?" in url else "?") + "sharecode=" + parse.quote(self.sharecode)
        return url

    def call(self, method: str, path: str, data: bytes | None = None,
             headers: dict | None = None) -> tuple[int, bytes, dict]:
        req = request.Request(self._url(path), data=data, method=method, headers=headers or {})
        try:
            with self.opener.open(req, timeout=self.timeout) as resp:
                return resp.status, resp.read(), dict(resp.headers)
        except error.HTTPError as exc:
            body = exc.read()
            msg = f"HTTP {exc.code}"
            try:
                obj = json.loads(body.decode("utf-8", "replace"))
                msg = obj.get("message") or obj.get("detail") or msg
            except Exception:
                pass
            raise RuntimeError(msg) from None
        except error.URLError as exc:
            raise RuntimeError(f"连不上服务器：{exc.reason}") from None

    def json_call(self, method: str, path: str, payload: dict | None = None) -> dict:
        data = None
        headers = {}
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
        _, body, _ = self.call(method, path, data=data, headers=headers)
        if not body:
            return {}
        return json.loads(body.decode("utf-8"))


def _human(n: int) -> str:
    if n < 1024:
        return f"{n} B"
    if n < 1024 * 1024:
        return f"{n / 1024:.1f} KB"
    return f"{n / 1024 / 1024:.1f} MB"


def main() -> int:
    _print_utf8()
    ap = argparse.ArgumentParser(description="让 Scrollwork 服务器备份并下载 ZIP 到本地")
    ap.add_argument("--base", default=os.environ.get("VA_BASE", DEFAULT_BASE), help="服务器地址")
    ap.add_argument("--sharecode", default=os.environ.get("VA_SHARECODE", DEFAULT_SHARECODE), help="分享码，可留空")
    ap.add_argument("--pin", default=os.environ.get("VA_PIN", ""), help="访问密码（不填则运行时提示）")
    ap.add_argument("--out", default="", help="本地保存目录（默认：桌面）")
    args = ap.parse_args()

    out_dir = Path(args.out).expanduser() if args.out else Path.home() / "Desktop"
    out_dir.mkdir(parents=True, exist_ok=True)

    pin = args.pin.strip()
    if not pin:
        if not sys.stdin.isatty():
            print("缺少访问密码：请用 --pin 或设置环境变量 VA_PIN", file=sys.stderr)
            return 2
        pin = getpass.getpass("访问密码: ").strip()
    if not pin:
        print("访问密码不能为空", file=sys.stderr)
        return 2

    c = Client(args.base, args.sharecode)
    try:
        # 1) 过分享码门槛（若平台需要）
        try:
            c.call("GET", "/")
        except RuntimeError:
            pass  # 静态页偶发失败不阻断，后面 API 会给出真实错误

        # 2) 登录（HttpOnly cookie 自动保存在内存里）
        login = c.json_call("POST", "/api/auth/login", {"pin": pin})
        if login.get("enabled") is False:
            print("提示：服务器未启用访问密码，直接继续。")

        # 3) 让服务器生成一份新备份
        print("正在让服务器生成备份…")
        meta = c.json_call("POST", "/api/backup/run")
        bid = str(meta.get("id") or "")
        fname = Path(str(meta.get("file_name") or f"backup_{bid}.zip")).name
        if not bid or not fname:
            raise RuntimeError("服务器返回的备份信息不完整")

        # 4) 下载 ZIP
        print(f"正在下载 {fname} …")
        _, blob, _ = c.call("GET", f"/api/backup/{parse.quote(bid)}/download")
        if len(blob) < 4 or blob[:2] != b"PK":
            raise RuntimeError("下载到的不是有效 ZIP，已中止保存")

        # 5) 校验并落盘
        try:
            with zipfile.ZipFile(io.BytesIO(blob)) as zf:
                manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
                bad = zf.testzip()
                if bad:
                    raise RuntimeError(f"ZIP 校验失败：{bad}")
        except (zipfile.BadZipFile, KeyError, ValueError) as exc:
            raise RuntimeError(f"备份 ZIP 无法校验：{exc}") from None

        dest = out_dir / fname
        tmp = dest.with_suffix(".zip.part")
        tmp.write_bytes(blob)
        tmp.replace(dest)

        counts = manifest.get("table_counts") or {}
        parts = [f"{label} {counts.get(t, 0)}" for t, label in KEY_TABLES if counts.get(t, 0)]
        print("备份完成 ✓")
        print(f"服务器快照：{fname}")
        print(f"保存位置：{dest}（{_human(len(blob))}）")
        print(f"总行数：{manifest.get('total_rows', meta.get('total_rows', 0))}；" + "，".join(parts or ["暂无业务数据"]))
        print(f"图片文件：{manifest.get('upload_files', 0)} 张（{_human(manifest.get('upload_bytes', 0))}）")
        print(f"备份时间：{manifest.get('created_at', meta.get('created_at', ''))}")
        return 0
    except RuntimeError as exc:
        print(f"备份失败：{exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
