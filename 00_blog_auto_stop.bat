@echo off
REM 다시 켜기: blog_auto/config/blog_auto_schedule.json 의 kill_switch 를 false 로 고친다(작업은 등록된 채 남고 다음 트리거부터 다시 돈다).
cd /d "%~dp0"
set PYTHONUTF8=1
studio\.venv\Scripts\python.exe -c "import json,pathlib;p=pathlib.Path('blog_auto/config/blog_auto_schedule.json');d=json.loads(p.read_text(encoding='utf-8'));d['kill_switch']=True;p.write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf-8');print('kill_switch=true')"
powershell -NoProfile -Command "try{Stop-ScheduledTask -TaskName 'blog-auto' -ErrorAction Stop;'작업 중지'}catch{'실행 중인 작업 없음'}"
pause
