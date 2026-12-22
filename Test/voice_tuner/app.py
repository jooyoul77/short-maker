"""주열님 직접 튜닝용 voice_tuner. 실행: streamlit run Test/voice_tuner/app.py --server.port 8509"""
import sys, time
from pathlib import Path
import streamlit as st

sys.path.insert(0, str(Path(__file__).parent))
import engine as E

st.set_page_config(page_title="voice_tuner", page_icon="🎚️", layout="centered")
st.title("🎚️ voice_tuner")

DEFAULT = dict(voice=list(E.VOICES)[0], rate=0, pitch=0, bass=0.0, clarity=0.0, metal=0.0, reverb=0)
for k, v in DEFAULT.items():
    st.session_state.setdefault(k, v)

# 프리셋 불러오기
names = E.list_presets()
if names:
    c1, c2 = st.columns([3, 1])
    pick = c1.selectbox("내 프리셋", names)
    if c2.button("불러오기"):
        st.session_state.update({k: v for k, v in E.load_preset(pick).items() if k in DEFAULT})
        st.rerun()

st.subheader("1. 음성")
st.selectbox("Edge TTS", list(E.VOICES), key="voice")
ref = st.file_uploader("참조음 (VoxCPM2 / CosyVoice 2 연결용, .wav/.mp3)", type=["wav", "mp3"])
st.caption("⚠️ 본인 목소리 또는 저작권 허용 음원만 사용하세요. 실존 인물 무단 복제 금지.")
if ref:
    (E.HERE / "refs" / Path(ref.name).name).write_bytes(ref.getvalue())
    st.success(f"참조음 저장: refs/{Path(ref.name).name} (Edge TTS 합성에는 쓰이지 않음)")

st.subheader("2. 슬라이더")
st.slider("속도 (rate %)", -50, 50, key="rate")
st.slider("피치 (Hz)", -30, 30, key="pitch")
st.slider("저음 따뜻함 (180Hz dB)", -6.0, 6.0, step=0.5, key="bass")
st.slider("또렷함 (3.2kHz dB)", -6.0, 6.0, step=0.5, key="clarity")
st.slider("금속성 기계음 컷 (5.5kHz dB)", -6.0, 0.0, step=0.5, key="metal")
st.slider("미세 스튜디오 룸 잔향 (%)", 0, 20, key="reverb")

st.subheader("3. 테스트 5줄")
text = st.text_area("대본", height=140, value="안녕하세요, 오늘은 생활비 아끼는 방법을 알려드릴게요.\n"
    "통신비만 바꿔도 한 달에 이만 원은 줄어요.\n보험은 해마다 한 번씩 점검하세요.\n"
    "장 볼 때는 목록부터 적고 가세요.\n끝까지 봐주셔서 고맙습니다.")
lines = [l.strip() for l in text.splitlines() if l.strip()][:5]


def params():
    s = st.session_state
    return dict(voice=s.voice, rate=s.rate, pitch=s.pitch, bass=s.bass, clarity=s.clarity,
                metal=s.metal, reverb=s.reverb)


if st.button("▶ 생성 · 듣기", type="primary"):
    s = st.session_state
    out = E.HERE / "out" / f"test_{int(time.time())}.wav"
    with st.spinner("합성 중..."):
        try:
            E.synth("\n".join(lines), E.VOICES[s.voice], s.rate, s.pitch,
                    s.bass, s.clarity, s.metal, s.reverb, out)
            st.audio(out.read_bytes(), format="audio/wav")
            st.caption("loudnorm -16 LUFS 적용")
        except Exception as e:
            st.error(str(e))

st.divider()
pname = st.text_input("프리셋 이름", value="내프리셋")
if st.button("💾 내 프리셋 저장"):
    st.success(f"저장: presets/{E.save_preset(pname, params())}.json")
