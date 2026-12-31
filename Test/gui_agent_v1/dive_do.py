import argparse
import json
import time
import action_backend as ab
import terminal_tool as tt

ALLOWED_OPS = {"bg_read", "bg_expect", "bg_click", "bg_type", "wait_for", "term_run"}
CONFIRM_WORDS = ("삭제", "발행", "공개", "게시", "승인", "결제", "delete", "publish", "remove")
CMD_CONFIRM_WORDS = ("git push", "taskkill", "rm ", "del ", "rmdir", "shutdown")


def validate_steps(steps):
    problems = []
    if not isinstance(steps, list):
        return ["steps must be a list"]
    if len(steps) > 30:
        problems.append("단계 수는 30 이하여야 합니다.")
    
    for idx, step in enumerate(steps):
        if not isinstance(step, dict):
            problems.append(f"Step {idx+1}: must be a dict")
            continue
        op = step.get("op")
        if op not in ALLOWED_OPS:
            problems.append(f"Step {idx+1}: 허용되지 않는 op '{op}'")
            continue
        
        if op == "term_run":
            cmd = step.get("cmd")
            if not cmd or not isinstance(cmd, str):
                problems.append(f"Step {idx+1}: term_run은 비어 있지 않은 cmd가 필요합니다.")
            else:
                block_reason = tt.is_blocked(cmd)
                if block_reason:
                    problems.append(f"Step {idx+1}: 차단: {block_reason}")
                else:
                    joined_cmd = cmd.lower()
                    has_confirm = any(word in joined_cmd for word in CMD_CONFIRM_WORDS) or any(word in joined_cmd for word in CONFIRM_WORDS)
                    if has_confirm and not step.get("user_ok", False):
                        problems.append(f"Step {idx+1}: 사용자 확인 필요 (CONFIRM_WORDS 포함되나 user_ok가 아님)")
            continue

        title = step.get("title")
        if not title:
            problems.append(f"Step {idx+1}: title은 필수입니다.")
            
        if op == "bg_click":
            if not step.get("name") and not step.get("id"):
                problems.append(f"Step {idx+1}: bg_click는 name 또는 id가 필요합니다.")
        elif op == "bg_type":
            if (not step.get("name") and not step.get("id")) or "text" not in step:
                problems.append(f"Step {idx+1}: bg_type은 name/id와 text가 필요합니다.")
            else:
                text_val = step.get("text", "")
                if isinstance(text_val, str):
                    block_reason = tt.is_blocked(text_val)
                    if block_reason:
                        problems.append(f"Step {idx+1}: 차단: {block_reason}")
        elif op in ("bg_expect", "wait_for"):
            if "any" not in step:
                problems.append(f"Step {idx+1}: {op}는 any가 필요합니다.")
                
        text_to_check = []
        for key in ("name", "id", "text", "note"):
            val = step.get(key)
            if isinstance(val, str):
                text_to_check.append(val)
        joined_text = " ".join(text_to_check).lower()
        
        has_confirm = any(word in joined_text for word in CONFIRM_WORDS)
        if has_confirm and not step.get("user_ok", False):
            problems.append(f"Step {idx+1}: 사용자 확인 필요 (CONFIRM_WORDS 포함되나 user_ok가 아님)")

    return problems


def run_steps(steps, backend, *, sleep=time.sleep, clock=time.monotonic, runner=None):
    problems = validate_steps(steps)
    if problems:
        return {"ok": False, "problems": problems, "trace": []}
        
    trace = []
    
    for idx, step in enumerate(steps, start=1):
        op = step.get("op")
        retries = step.get("retries", 1)
        timeout = step.get("timeout", 10.0)
        interval = step.get("interval", 1.0)
        
        tries = 0
        success = False
        last_error = None
        
        if op == "term_run":
            cmd = step.get("cmd")
            cwd = step.get("cwd")
            t_out = step.get("timeout", 60)
            expect_any = step.get("expect_any")
            
            if runner is None:
                import terminal_tool as default_tt
                r_func = default_tt.run_cmd
            else:
                r_func = runner
                
            total_attempts = retries + 1
            last_res = None
            for attempt in range(total_attempts):
                tries += 1
                try:
                    res = r_func(cmd, cwd=cwd, timeout_s=t_out)
                    last_res = res
                    if res.get("exit_code", 0) == 0 and not res.get("timed_out", False):
                        if expect_any:
                            stdout = res.get("stdout", "")
                            stderr = res.get("stderr", "")
                            full_out = (stdout + "\n" + stderr).lower()
                            if any(e.lower() in full_out for e in expect_any):
                                success = True
                                break
                            else:
                                last_error = f"Expected output not found in: {full_out[:200]}"
                        else:
                            success = True
                            break
                    else:
                        code = res.get("exit_code", 0)
                        to = res.get("timed_out", False)
                        last_error = f"Command failed with exit_code {code}, timed_out={to}"
                except Exception as e:
                    last_error = str(e)
                    
                if attempt < total_attempts - 1:
                    sleep(1.0)
                    
            if not success:
                err_msg = str(last_error) if last_error else "Failed"
                code = last_res.get("exit_code", 0) if last_res else 0
                out_snippet = (last_res.get("stdout", "") if last_res else "")[:200]
                trace.append({"i": idx, "op": op, "ok": False, "tries": tries, "error": err_msg, "exit_code": code, "out": out_snippet})
                return {"ok": False, "failed_at": idx, "trace": trace}
            else:
                code = last_res.get("exit_code", 0) if last_res else 0
                out_snippet = (last_res.get("stdout", "") if last_res else "")[:200]
                trace.append({"i": idx, "op": op, "ok": True, "tries": tries, "exit_code": code, "out": out_snippet})
            continue

        act = {k: v for k, v in step.items() if k not in ("verify", "retries", "timeout", "interval", "user_ok", "note")}
        
        if op == "wait_for":
            expect_act = {"op": "bg_expect", "title": step.get("title"), "any": step.get("any")}
            start_time = clock()
            while True:
                tries += 1
                try:
                    backend.execute(expect_act)
                    success = True
                    break
                except ab.SafetyStop as e:
                    return {"ok": False, "stopped": "safety", "reason": str(e), "trace": trace + [{"i": idx, "op": op, "ok": False, "tries": tries, "error": str(e)}]}
                except Exception as e:
                    last_error = e
                    if clock() - start_time >= timeout:
                        break
                    sleep(interval)
        else:
            total_attempts = retries + 1
            for attempt in range(total_attempts):
                tries += 1
                try:
                    backend.execute(act)
                    success = True
                    break
                except ab.SafetyStop as e:
                    return {"ok": False, "stopped": "safety", "reason": str(e), "trace": trace + [{"i": idx, "op": op, "ok": False, "tries": tries, "error": str(e)}]}
                except Exception as e:
                    last_error = e
                    if attempt < total_attempts - 1:
                        sleep(1.0)
                        
        if not success:
            err_msg = str(last_error) if last_error else "Failed"
            trace.append({"i": idx, "op": op, "ok": False, "tries": tries, "error": err_msg})
            return {"ok": False, "failed_at": idx, "trace": trace}
            
        verify = step.get("verify")
        if verify and "any" in verify:
            verify_act = {"op": "bg_expect", "title": step.get("title"), "any": verify["any"]}
            try:
                backend.execute(verify_act)
            except ab.SafetyStop as e:
                return {"ok": False, "stopped": "safety", "reason": str(e), "trace": trace + [{"i": idx, "op": op, "ok": False, "tries": tries, "error": str(e)}]}
            except Exception as e:
                trace.append({"i": idx, "op": op, "ok": False, "tries": tries, "error": str(e)})
                return {"ok": False, "failed_at": idx, "trace": trace}
                
        trace.append({"i": idx, "op": op, "ok": True, "tries": tries})
        
    return {"ok": True, "trace": trace}


def report_and_notify(result, name, notifier=None) -> str:
    import dive_notify as dn
    text = dn.format_report(name, result)
    if notifier is None:
        notifier = dn.notify
    try:
        notifier(text)
    except Exception:
        pass
    return text


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--steps", required=True)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--notify", action="store_true")
    args = parser.parse_args()
    
    with open(args.steps, "r", encoding="utf-8") as f:
        steps = json.load(f)
        
    if args.dry_run:
        problems = validate_steps(steps)
        result = {"ok": len(problems) == 0, "problems": problems}
        print(json.dumps(result, ensure_ascii=False))
        return 0 if not problems else 2
        
    from bg_backend import BgBackend
    backend = BgBackend()
    result = run_steps(steps, backend)
    print(json.dumps(result, ensure_ascii=False))
    
    if args.notify:
        from pathlib import Path
        step_name = Path(args.steps).stem
        report_and_notify(result, step_name)
    
    if result.get("ok"):
        return 0
    elif result.get("stopped") == "safety":
        return 3
    else:
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
