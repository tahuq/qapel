"""qapel: dir stats.

Lists the entries of a zip archive with per-directory file counts. OK: a
normal entry. FIXABLE: a file whose parent directory has no entry of its
own; --apply writes ``FILE.fixed`` with those directory entries added. WARN:
an unsafe name (absolute or containing ``..``) or a suspicious compression
ratio (over 100:1 and over 1 MiB uncompressed); WARN entries are not copied
by --apply.

>>> import zipfile, tempfile, os
>>> p = os.path.join(tempfile.mkdtemp(), "a.zip")
>>> with zipfile.ZipFile(p, "w") as z:
...     z.writestr("top.txt", "t")
...     z.writestr("docs/", "")
...     z.writestr("docs/a.txt", "a")
...     z.writestr("src/b.py", "b")
...     z.writestr("src/c.py", "c")
...     z.writestr("../evil.txt", "x")
>>> run([p])
[OK] qapel entry=1 top.txt
[OK] qapel entry=2 docs/ (1 file)
[OK] qapel entry=3 docs/a.txt
[FIXABLE] qapel entry=4 src/b.py (src/ has 2 files, no dir entry)
[FIXABLE] qapel entry=5 src/c.py (src/ has 2 files, no dir entry)
[WARN] qapel entry=6 ../evil.txt (unsafe name)
1
>>> run(["--stop", p])
[OK] qapel entry=1 top.txt
[OK] qapel entry=2 docs/ (1 file)
[OK] qapel entry=3 docs/a.txt
[FIXABLE] qapel entry=4 src/b.py (src/ has 2 files, no dir entry)
1
>>> run(["--apply", "--no-output", p])
1
>>> sorted(zipfile.ZipFile(p + ".fixed").namelist())
['docs/', 'docs/a.txt', 'src/', 'src/b.py', 'src/c.py', 'top.txt']
>>> run([p + ".fixed", "--no-output"])
0
>>> _ = open(p + ".bad", "w").write("not a zip")
>>> run([p + ".bad"])
2
>>> run([])
2
"""
import posixpath
import sys
import zipfile

VERSION = "0.3.6"
USAGE = "usage: qapel [--no-output] [--stop] [--apply] FILE.zip"
BOMB_RATIO = 100
BOMB_SIZE = 1 << 20


def _parents(name):
    parts = name.rstrip("/").split("/")[:-1]
    return ["/".join(parts[: i + 1]) + "/" for i in range(len(parts))]


def classify(infos):
    """Return [(status, note)] for each ZipInfo, in order."""
    names = {i.filename for i in infos}
    count = {}
    for i in infos:
        if not i.is_dir():
            d = posixpath.dirname(i.filename)
            count[d] = count.get(d, 0) + 1
    out = []
    for i in infos:
        n = i.filename
        if n.startswith(("/", "\\")) or ".." in n.split("/"):
            out.append(("WARN", "unsafe name"))
        elif i.file_size > BOMB_SIZE and i.file_size > BOMB_RATIO * max(i.compress_size, 1):
            out.append(("WARN", "compression ratio over %d:1" % BOMB_RATIO))
        elif i.is_dir():
            c = count.get(n.rstrip("/"), 0)
            out.append(("OK", "%d file%s" % (c, "" if c == 1 else "s")))
        elif any(p not in names for p in _parents(n)):
            d = posixpath.dirname(n)
            out.append(("FIXABLE", "%s/ has %d files, no dir entry" % (d, count[d])))
        else:
            out.append(("OK", ""))
    return out


def run(argv):
    """Check the inputs named in argv and return an exit code."""
    quiet = stop = apply = False
    paths = []
    for a in argv:
        if a == "--no-output":
            quiet = True
        elif a == "--stop":
            stop = True
        elif a == "--apply":
            apply = True
        elif a.startswith("--"):
            print("qapel: unknown option " + a, file=sys.stderr)
            return 2
        else:
            paths.append(a)
    if len(paths) != 1:
        print(USAGE, file=sys.stderr)
        return 2
    try:
        zf = zipfile.ZipFile(paths[0])
    except (OSError, zipfile.BadZipFile) as exc:
        print("qapel: cannot read input: %s" % (exc.args[0] if exc.args else exc), file=sys.stderr)
        return 2
    with zf:
        infos = zf.infolist()
        results = classify(infos)
        failed = 0
        for n, (info, (status, note)) in enumerate(zip(infos, results), 1):
            failed += status != "OK"
            if not quiet:
                print("[%s] qapel entry=%d %s%s" % (status, n, info.filename[:70], " (%s)" % note if note else ""))
            if stop and status != "OK":
                break
        if apply:
            add = sorted({p for i, (s, _) in zip(infos, results) if s == "FIXABLE" for p in _parents(i.filename)} - {i.filename for i in infos})
            with zipfile.ZipFile(paths[0] + ".fixed", "w", zipfile.ZIP_DEFLATED) as out:
                for d in add:
                    out.writestr(d, "")
                for info, (status, _) in zip(infos, results):
                    if status != "WARN":
                        out.writestr(info, zf.read(info), compress_type=info.compress_type)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(run(sys.argv[1:]))
