"""文件转文字（读取时现转、用完不留，D124 选 B）。builtin 支持 txt/md/csv/json；pdf/doc 留 provider 位。"""
from pathlib import Path


def extract_text(path: str, mime_type: str = "") -> str:
    p = Path(path)
    suffix = p.suffix.lower()
    if suffix in {".txt", ".md", ".csv", ".json", ".log", ".text"}:
        for enc in ("utf-8", "gbk", "utf-16"):
            try:
                return p.read_text(encoding=enc)
            except UnicodeDecodeError:
                continue
        return p.read_text(encoding="utf-8", errors="replace")
    if suffix == ".pdf":
        # 可选增强：未装 pdf 库时给出明确提示，不静默失败
        try:
            from pypdf import PdfReader  # type: ignore
        except ImportError:
            return "[提示] 当前环境未安装 pypdf，暂无法抽取 PDF 正文。安装后即可支持。"
        reader = PdfReader(str(p))
        return "\n".join((page.extract_text() or "") for page in reader.pages)
    # 其它类型（doc/图片等）：本版只返回占位，图片多模态走 /uploads/images
    return f"[提示] 暂不支持抽取 {suffix or mime_type or '该类型'} 的正文。"
