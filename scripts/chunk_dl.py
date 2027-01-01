#!/usr/bin/env python3
"""
chunk_dl.py — 抗断线分段下载器（Range 请求 + 断点续传 + md5 校验）

用途：在会掐断 30MB+ 长连接的网络上，把大文件切成小块下回来。
    * 每块 512KB，8 线程并发
    * 每块独立文件存 .parts/<rel>_000.part，断了重跑只补缺的块
    * 全部拼好再 md5 校验，不对就报错退出

用法（Windows PowerShell，python 3.8+，只用标准库）：

    python chunk_dl.py list.txt

list.txt 每行：  rel_path<TAB>md5<TAB>size<TAB>base_url
或者直接改下面的 FILES 常量。

输出：OUT/<rel_path>（同目录结构），每块一行进度，末尾 DL_OK。
"""
import os
import sys
import hashlib
import time
import urllib.request
import concurrent.futures

CHUNK = 524288      # 512 KiB
WORKERS = 8

# 例子（改成自己的清单）
FILES = [
    # ("bin/alarm", "<md5>", 14549152, "https://raw.githubusercontent.com/owner/repo/main/"),
]


def md5_of(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def fetch_range(url, s, e, p, tries=8):
    """下 [s,e] 这一段 -> p。返回 True/False。"""
    want = e - s + 1
    for _ in range(tries):
        try:
            req = urllib.request.Request(url, headers={
                "Range": "bytes=%d-%d" % (s, e),
                "User-Agent": "chunk-dl",
            })
            r = urllib.request.urlopen(req, timeout=60)
            b = r.read()
            if r.status == 206 and len(b) == want:
                with open(p, "wb") as f:
                    f.write(b)
                return True
        except Exception:
            pass
        time.sleep(1)
    return False


def dl_one(rel, want_md5, size, base, outdir):
    dst = os.path.join(outdir, rel.replace("/", os.sep))
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if os.path.isfile(dst) and os.path.getsize(dst) == size and md5_of(dst) == want_md5:
        print("%s cached" % rel, flush=True)
        return True
    parts = os.path.join(outdir, ".parts", rel.replace("/", "_"))
    os.makedirs(parts, exist_ok=True)
    url = base + rel

    if size <= CHUNK:                      # 小文件直接一把
        for _ in range(6):
            try:
                b = urllib.request.urlopen(url, timeout=60).read()
                if len(b) == size:
                    open(dst, "wb").write(b)
                    break
            except Exception:
                time.sleep(1)
    else:                                  # 大文件分块
        rng = [(k, s, min(s + CHUNK, size) - 1) for k, s in enumerate(range(0, size, CHUNK))]

        def job(t):
            k, s, e = t
            p = os.path.join(parts, "%03d.part" % k)
            if os.path.isfile(p) and os.path.getsize(p) == e - s + 1:
                return k, True
            return k, fetch_range(url, s, e, p)

        ok = True
        with concurrent.futures.ThreadPoolExecutor(max_workers=WORKERS) as ex:
            for k, good in ex.map(job, rng):
                if not good:
                    print("  %s part %d FAIL" % (rel, k), flush=True)
                    ok = False
        if ok:
            with open(dst, "wb") as f:
                for k, s, e in rng:
                    f.write(open(os.path.join(parts, "%03d.part" % k), "rb").read())

    if os.path.getsize(dst) == size and md5_of(dst) == want_md5:
        print("%s OK" % rel, flush=True)
        return True
    print("%s FAILED" % rel, flush=True)
    return False


def main():
    outdir = os.environ.get("CHUNK_DL_OUT", "chunk_dl_out")
    files = list(FILES)
    if len(sys.argv) > 1:                 # 读 list.txt
        files = []
        for line in open(sys.argv[1], encoding="utf-8"):
            line = line.strip()
            if line and not line.startswith("#"):
                rel, md5, size, base = line.split("\t")
                files.append((rel, md5, int(size), base))
    if not files:
        print("no files; edit FILES or pass list.txt")
        return 2
    ok = True
    for f in files:
        if not dl_one(*f, outdir):
            ok = False
            break
    print("DL_OK" if ok else "DL_FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
