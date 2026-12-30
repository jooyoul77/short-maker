import argparse
import datetime
import json
import os
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

KEY_PKGS = (
    "torch",
    "voxcpm",
    "playwright",
    "selenium",
    "faster-whisper",
    "opencv-python",
    "pillow",
    "pytest",
)

VENVS = [
    ("studio/.venv", r"D:\shorts-maker\studio\.venv"),
    ("tts_venv", r"D:\shorts-maker\tts_venv"),
    (".venv-align", r"D:\shorts-maker\.venv-align"),
    (".venv-graphify", r"D:\shorts-maker\.venv-graphify"),
    ("control_tower_mvp/.venv", r"D:\shorts-maker\control_tower_mvp\.venv"),
    ("tts_compare/venv", r"D:\tools\tts_compare\venv"),
    ("point-bot/.venv", r"C:\point-bot\.venv"),
]

CACHE_VARS = [
    "PIP_CACHE_DIR",
    "UV_CACHE_DIR",
    "npm_config_cache",
    "HF_HOME",
    "U2NET_HOME",
    "TORCH_HOME",
    "PUPPETEER_CACHE_DIR",
]


def parse_pip_list(text: str) -> dict[str, str]:
    try:
        data = json.loads(text)
        result = {}
        for item in data:
            if isinstance(item, dict):
                name = item.get("name") or item.get("Name")
                ver = item.get("version") or item.get("Version")
                if name and ver:
                    result[str(name).lower()] = str(ver)
        return result
    except Exception:
        return {}


def key_packages(pkgs: dict, keys=KEY_PKGS) -> dict:
    return {k: pkgs[k] for k in keys if k in pkgs}


def fmt_gb(nbytes: int) -> str:
    return f"{nbytes / (1024**3):.1f}"


def get_env_var(var_name: str) -> str:
    val = os.environ.get(var_name)
    if val is not None:
        return val
    if sys.platform == "win32":
        try:
            import winreg

            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER, r"Environment"
            ) as key:
                val, _ = winreg.QueryValueEx(key, var_name)
                return str(val)
        except Exception:
            pass
    return ""


def get_dir_size(path_str: str) -> tuple[int, str]:
    p = Path(path_str)
    if not p.exists():
        return 0, "미확인: 폴더 없음"
    total_size = 0
    try:
        for entry in os.scandir(p):
            if entry.is_file(follow_symlinks=False):
                try:
                    total_size += entry.stat().st_size
                except Exception:
                    pass
            elif entry.is_dir(follow_symlinks=False):
                try:
                    sub_size, _ = get_dir_size(entry.path)
                    total_size += sub_size
                except Exception:
                    pass
        return total_size, "직접확인"
    except Exception as e:
        return 0, f"미확인: {e}"


def run_cmd(cmd: list[str]) -> tuple[int, str, str]:
    try:
        res = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=30,
            encoding="utf-8",
            errors="replace",
        )
        return res.returncode, res.stdout, res.stderr
    except Exception as e:
        return -1, "", str(e)


def remotion_rows(projects) -> list[dict]:
    results = []
    for display_name, folder_path in projects:
        folder = Path(folder_path)
        pkg_path = folder / "package.json"
        
        declared = None
        has_pkg = pkg_path.is_file()
        
        if has_pkg:
            try:
                with open(pkg_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    deps = data.get("dependencies", {})
                    dev_deps = data.get("devDependencies", {})
                    if "remotion" in deps:
                        declared = deps["remotion"]
                    elif "remotion" in dev_deps:
                        declared = dev_deps["remotion"]
            except Exception:
                declared = None

        installed_path = folder / "node_modules" / "remotion" / "package.json"
        installed = None
        if installed_path.is_file():
            try:
                with open(installed_path, "r", encoding="utf-8") as f:
                    installed = json.load(f).get("version")
            except Exception:
                installed = None

        if not has_pkg:
            status = "미확인: package.json 없음"
        elif not (folder / "node_modules" / "remotion").is_dir() or installed is None:
            status = "미확인: node_modules 없음"
        else:
            clean_declared = declared.lstrip("^~v") if declared else ""
            clean_installed = installed.lstrip("^~v") if installed else ""
            if clean_declared != clean_installed:
                status = "직접확인: 버전 불일치"
            else:
                status = "직접확인"

        results.append({
            "name": f"remotion({display_name})",
            "value": f"선언 {declared} / 설치 {installed}",
            "status": status
        })
    return results

def playwright_rows(base_dir: str) -> list[dict]:
    path = Path(base_dir)
    if not path.is_dir():
        return [{"name": "playwright 브라우저", "value": "N/A", "status": "미확인: 폴더 없음"}]
    
    subdirs = sorted([d.name for d in path.iterdir() if d.is_dir()])
    if not subdirs:
        return [{"name": "playwright 브라우저", "value": "N/A", "status": "미확인: 폴더 없음"}]
        
    return [{
        "name": "playwright 브라우저",
        "value": ", ".join(subdirs),
        "status": "직접확인"
    }]


def collect() -> dict:
    unknown = []
    generated = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")

    # 1. Runtimes
    runtimes = []
    # python
    code, out, err = run_cmd(["python", "--version"])
    if code == 0:
        runtimes.append(
            {"name": "python", "value": out.strip(), "status": "직접확인"}
        )
    else:
        runtimes.append(
            {"name": "python", "value": "N/A", "status": f"미확인: {err or '실패'}"}
        )
        unknown.append(f"python: {err or '실패'}")

    # node
    code, out, err = run_cmd(["node", "--version"])
    if code == 0:
        runtimes.append(
            {"name": "node", "value": out.strip(), "status": "직접확인"}
        )
    else:
        runtimes.append(
            {"name": "node", "value": "N/A", "status": f"미확인: {err or '실패'}"}
        )
        unknown.append(f"node: {err or '실패'}")

    # npm
    code, out, err = run_cmd(["npm.cmd", "--version"])  # shortcut: Windows 전용(npm.cmd), 다른 OS 지원 시 shutil.which 로 교체
    if code == 0:
        runtimes.append(
            {"name": "npm", "value": f"v{out.strip()}", "status": "직접확인"}
        )
    else:
        runtimes.append(
            {"name": "npm", "value": "N/A", "status": f"미확인: {err or '실패'}"}
        )
        unknown.append(f"npm: {err or '실패'}")

    # git
    code, out, err = run_cmd(["git", "--version"])
    if code == 0:
        runtimes.append(
            {"name": "git", "value": out.strip(), "status": "직접확인"}
        )
    else:
        runtimes.append(
            {"name": "git", "value": "N/A", "status": f"미확인: {err or '실패'}"}
        )
        unknown.append(f"git: {err or '실패'}")

    # ffmpeg
    code, out, err = run_cmd(["ffmpeg", "-version"])
    if code == 0:
        first_line = out.splitlines()[0] if out else "installed"
        runtimes.append(
            {"name": "ffmpeg", "value": first_line, "status": "직접확인"}
        )
    else:
        runtimes.append(
            {
                "name": "ffmpeg",
                "value": "N/A",
                "status": f"미확인: {err or '실패'}",
            }
        )
        unknown.append(f"ffmpeg: {err or '실패'}")

    # blender
    blender_path = r"D:\tools\3d-studio\blender-5.2.6-windows-x64\blender.exe"
    if Path(blender_path).exists():
        runtimes.append(
            {
                "name": "blender",
                "value": "존재함",
                "status": "직접확인",
            }
        )
    else:
        runtimes.append(
            {
                "name": "blender",
                "value": "없음",
                "status": "미확인: 파일 없음",
            }
        )
        unknown.append("blender: 파일 없음")

    # Global npm
    code, out, err = run_cmd(["npm.cmd", "ls", "-g", "--depth=0", "--json"])
    global_npm_pkgs = {}
    if code == 0:
        try:
            data = json.loads(out)
            deps = data.get("dependencies", {})
            for pkg, info in deps.items():
                if isinstance(info, dict):
                    global_npm_pkgs[pkg] = info.get("version", "")
        except Exception:
            pass

    # 2. Venvs
    venvs = []
    for name, path_str in VENVS:
        py_exe = Path(path_str) / "Scripts" / "python.exe"
        if not py_exe.exists():
            venvs.append(
                {
                    "name": name,
                    "count": 0,
                    "key": {},
                    "gb": "0.0",
                    "status": "미확인: 폴더 없음",
                }
            )
            unknown.append(f"venv {name}: 폴더 없음")
            continue

        size_bytes, size_status = get_dir_size(path_str)
        gb_str = fmt_gb(size_bytes)

        code, out, err = run_cmd([str(py_exe), "-m", "pip", "list", "--format", "json"])
        if code != 0:
            venvs.append(
                {
                    "name": name,
                    "count": 0,
                    "key": {},
                    "gb": gb_str,
                    "status": f"미확인: pip list 실패",
                }
            )
            unknown.append(f"venv {name}: pip list 실패")
            continue

        pkgs = parse_pip_list(out)
        k_pkgs = key_packages(pkgs)
        venvs.append(
            {
                "name": name,
                "count": len(pkgs),
                "key": k_pkgs,
                "gb": gb_str,
                "status": "직접확인",
            }
        )

    # 3. Models (Ollama)
    models = []
    try:
        req = urllib.request.Request("http://127.0.0.1:11434/api/tags")
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            m_list = data.get("models", [])
            if not m_list:
                models.append(
                    {
                        "name": "없음",
                        "gb": "0.0",
                        "status": "직접확인",
                    }
                )
            for m in m_list:
                m_name = m.get("name", "unknown")
                m_size = m.get("size", 0)
                models.append(
                    {
                        "name": m_name,
                        "gb": fmt_gb(m_size),
                        "status": "직접확인",
                    }
                )
    except Exception as e:
        models.append(
            {
                "name": "Ollama",
                "gb": "0.0",
                "status": f"미확인: 연결 실패",
            }
        )
        unknown.append(f"ollama: 연결 실패 ({e})")

    # 4. Cache vars
    cache_vars = []
    for var in CACHE_VARS:
        val = get_env_var(var)
        if not val:
            cache_vars.append(
                {
                    "name": var,
                    "value": "(설정되지 않음)",
                    "exists": False,
                    "status": "미확인: 값 없음",
                }
            )
        else:
            exists = Path(val).exists()
            cache_vars.append(
                {
                    "name": var,
                    "value": val,
                    "exists": exists,
                    "status": "직접확인" if exists else "미확인: 경로 없음",
                }
            )
            if not exists:
                unknown.append(f"cache_var {var}: 경로 존재하지 않음 ({val})")

    # 5. Disk
    disk = {}
    for drive in ["C", "D"]:
        try:
            usage = shutil.disk_usage(f"{drive}:\\")
            disk[drive] = {
                "used": fmt_gb(usage.used),
                "free": fmt_gb(usage.free),
            }
        except Exception:
            disk[drive] = {"used": "0.0", "free": "0.0"}

    # shortcut: 경로 하드코딩(프로젝트 2개·ms-playwright), 프로젝트가 늘면 설정으로 분리
    extra = remotion_rows([("sm/engines", r"D:\shorts-maker\sm\engines\remotion"), ("studio/fusion", r"D:\shorts-maker\studio\fusion\remotion")])
    extra += playwright_rows(r"C:\Users\ohjoo\AppData\Local\ms-playwright")
    for row in extra:
        runtimes.append(row)
        if row["status"].startswith("미확인"):
            unknown.append(f"{row['name']}: {row['status']}")

    return {
        "generated": generated,
        "runtimes": runtimes,
        "venvs": venvs,
        "models": models,
        "cache_vars": cache_vars,
        "disk": disk,
        "unknown": unknown,
    }


def render_markdown(data: dict) -> str:
    lines = []
    lines.append(f"생성 시각: {data.get('generated', '')}")
    lines.append("")

    # 1. Runtimes
    lines.append("### 런타임")
    lines.append("| 이름 | 버전/값 | 상태 |")
    lines.append("|---|---|---|")
    for r in data.get("runtimes", []):
        lines.append(f"| {r['name']} | {r['value']} | {r['status']} |")
    lines.append("")

    # 2. Venvs
    lines.append("### 가상환경")
    lines.append("| 가상환경 | 패키지 수 | 핵심 패키지 버전 | 용량(GB) | 상태 |")
    lines.append("|---|---|---|---|---|")
    for v in data.get("venvs", []):
        key_str = ", ".join([f"{k}: {val}" for k, val in v.get("key", {}).items()])
        if not key_str:
            key_str = "-"
        lines.append(
            f"| {v['name']} | {v['count']} | {key_str} | {v['gb']} | {v['status']} |"
        )
    lines.append("")

    # 3. Models
    lines.append("### 모델")
    lines.append("| 모델명 | 크기(GB) | 상태 |")
    lines.append("|---|---|---|")
    for m in data.get("models", []):
        lines.append(f"| {m['name']} | {m['gb']} | {m['status']} |")
    lines.append("")

    # 4. Cache vars
    lines.append("### 캐시 변수")
    lines.append("| 변수명 | 경로 값 | 존재 여부 | 상태 |")
    lines.append("|---|---|---|---|")
    for c in data.get("cache_vars", []):
        exists_str = "존재" if c["exists"] else "없음"
        lines.append(
            f"| {c['name']} | {c['value']} | {exists_str} | {c['status']} |"
        )
    lines.append("")

    # Disk line
    disk = data.get("disk", {})
    c_info = disk.get("C", {"used": "0.0", "free": "0.0"})
    d_info = disk.get("D", {"used": "0.0", "free": "0.0"})
    lines.append(
        f"디스크 사용량: C: 사용 {c_info['used']}GB / 여유 {c_info['free']}GB | D: 사용 {d_info['used']}GB / 여유 {d_info['free']}GB"
    )
    lines.append("")

    # Unknown list
    lines.append("### 미확인 목록")
    unknowns = data.get("unknown", [])
    if unknowns:
        for u in unknowns:
            lines.append(f"- {u}")
    else:
        lines.append("- 없음")

    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="docs/env_map.md")
    args = parser.parse_args()

    data = collect()
    md = render_markdown(data)

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(md, encoding="utf-8")


if __name__ == "__main__":
    main()
