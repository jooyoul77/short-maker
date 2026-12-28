"""구글 OAuth 최초 1회 로컬 인증 (URL 만 출력, 비밀값 출력 안 함). 승인 후 secrets/google 에 저장."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from google_auth_oauthlib.flow import InstalledAppFlow  # noqa: E402

from tools.google_official_api import CLIENT_SECRET, SCOPES, TOKEN  # noqa: E402

scopes = sorted({s for v in SCOPES.values() for s in v})
flow = InstalledAppFlow.from_client_secrets_file(str(CLIENT_SECRET), scopes)
creds = flow.run_local_server(host="localhost", port=8777, open_browser=False, timeout_seconds=1800,
                              authorization_prompt_message="AUTH_URL: {url}",
                              success_message="OK. You can close this tab.")
TOKEN.write_text(creds.to_json(), encoding="utf-8")
print("DONE")
