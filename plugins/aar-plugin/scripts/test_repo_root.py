#!/usr/bin/env python3
"""repo_root 회귀 테스트 — 배치가 바뀌어도 데이터를 찾아야 한다.

🚨 왜 있나 — 예전엔 "이 스크립트에서 4단계 위" 로 레포 루트를 추론했다. 플러그인이
   SDSreviewBLUE 안에서 마켓플레이스 트리(SDSmarketBLUE/plugins/aar-plugin)로 옮겨가자
   그 계산이 SDSmarketBLUE/plugins 를 가리켰고, **실재하는 아카이브에도
   "archive not found"** 가 났다. 조용히 엉뚱한 곳을 뒤지는 게 최악이다.
   깊이 추론은 배치가 바뀌면 반드시 어긋난다 — 그래서 명시(env) → 표식(runs/envs) 순으로 찾는다.

실행: python3 test_repo_root.py
"""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
_R = []


def check(name, cond, detail=""):
    ok = bool(cond)
    _R.append(ok)
    print(("  PASS " if ok else "  FAIL ") + name + ("" if ok else "  - " + str(detail)))


def _root_with(env=None):
    """자식 프로세스에서 repo_root() 를 평가한다(모듈 캐시 오염 방지)."""
    e = dict(os.environ)
    e.pop("AGENTREVIEW_REPO_ROOT", None)
    if env:
        e["AGENTREVIEW_REPO_ROOT"] = env
    out = subprocess.run(
        [sys.executable, "-c",
         "import sys;sys.path.insert(0,%r);import archive_common;print(archive_common.repo_root())" % HERE],
        capture_output=True, text=True, env=e, cwd=tempfile.gettempdir())
    return out.stdout.strip(), out.returncode, out.stderr.strip()


def t_env_wins():
    d = tempfile.mkdtemp(prefix="rr-")
    os.makedirs(os.path.join(d, "runs", "envs"), exist_ok=True)
    got, rc, err = _root_with(d)
    check("AGENTREVIEW_REPO_ROOT 가 최우선", got == os.path.abspath(d), (got, err))


def t_finds_by_marker():
    got, rc, err = _root_with(None)
    check("env 없이도 runs/envs 표식으로 찾는다", rc == 0 and got, (rc, err[:120]))
    check("찾은 곳에 실제 runs/envs 가 있다",
          got and os.path.isdir(os.path.join(got, "runs", "envs")), got)


def t_no_depth_inference():
    """깊이 추론이 코드에 남아 있으면 배치가 바뀔 때 또 조용히 틀린다."""
    for f in ("archive_common.py", "archive.py"):
        src = open(os.path.join(HERE, f), encoding="utf-8").read()
        # 주석/설명은 봐준다 — 실행되는 계산만 본다
        body = "\n".join(l for l in src.splitlines() if not l.lstrip().startswith("#"))
        check(f"{f} 에 '..' 4단계 경로계산이 없다",
              '".."' not in body or body.count('".."') < 4,
              "os.path.join(dirname, '..','..','..','..') 류가 남아 있다")


def t_single_source():
    """같은 규칙이 두 파일에 복붙돼 있으면 반드시 어긋난다(실제로 어긋났다)."""
    src = open(os.path.join(HERE, "archive.py"), encoding="utf-8").read()
    check("archive.py 가 archive_common 의 repo_root 를 쓴다",
          "from archive_common import repo_root" in src,
          "자체 _repo_root 를 다시 정의하면 두 곳이 갈린다")


def t_resolves_real_archive():
    """실재하는 아카이브가 실제로 해석되는지 — 이게 회귀의 본체다."""
    got, rc, _ = _root_with(None)
    if rc != 0 or not got:
        check("실 아카이브 해석", False, "repo root 조회 실패")
        return
    base = os.path.join(got, "runs", "envs")
    target = None
    for env in sorted(os.listdir(base)):
        d = os.path.join(base, env, "captures", "archives")
        if os.path.isdir(d):
            for a in sorted(os.listdir(d)):
                target = "%s/%s" % (env, a)
                break
        if target:
            break
    if not target:
        print("  SKIP 실 아카이브가 없는 환경 — 해석 테스트 생략")
        return
    out = subprocess.run([sys.executable, os.path.join(HERE, "archive.py"), "hosts_tsv", target],
                         capture_output=True, text=True)
    check("실재 아카이브가 'not found' 안 난다",
          "archive not found" not in (out.stdout + out.stderr), target)


if __name__ == "__main__":
    for fn in [t_env_wins, t_finds_by_marker, t_no_depth_inference, t_single_source,
               t_resolves_real_archive]:
        print(f"\n▶ {fn.__name__}")
        try:
            fn()
        except Exception as e:                # noqa: BLE001
            check(fn.__name__ + " (예외)", False, repr(e))
    n = sum(_R)
    print(f"\n=== {n}/{len(_R)} passed ===")
    sys.exit(0 if n == len(_R) else 1)
