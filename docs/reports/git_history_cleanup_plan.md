# .git 용량 비대화 원인 분석 및 정리 계획 (읽기 전용 진단, 2026-12-20)

> 진단만 수행. `filter-repo`·히스토리 재작성·force push 는 실행하지 않았다.

## 1. 현황
- `git count-objects -vH`: loose 47,075개 / 3.08 GiB, **pack 0개** (한 번도 repack 안 됨). `.git` 디스크 3.2G.
- 커밋 2,463개(전 ref). worktree: `D:/shorts-maker`(main), `D:/shorts-maker-qa`(detached 733e494). Test/Prod 이름의 worktree 는 현재 없음.
- refs: `main`(=origin/main), `backup/pre-139`(로컬 전용), 태그 `backup/local-main-20261209`. 원격(origin)에는 `main` 하나뿐.

## 2. 원인 (핵심 1개)
**`.venv-align/` 가상환경이 커밋된 적이 있다** (커밋 63da52d `snapshot: before claude task claude_task_137_fomc_pre_shorts`).
- 파일 27,388개, 압축 후 약 **2.94GB = 전체 블롭의 약 90%**.
- 이 파일은 **`backup/pre-139` 브랜치에서만** 도달 가능. `main`·origin/main·로컬 백업 태그에서는 0개 (확인: `git rev-list --objects <ref> -- .venv-align`).
- 지금은 `.gitignore:48` 로 무시 중이라 재발은 막혀 있다.
- 즉 **히스토리 재작성이 필요 없다.** 로컬 백업 브랜치 하나가 3GB 를 붙잡고 있다.

### Top 15 대용량 블롭 (모두 `.venv-align/Lib/site-packages/...`)
| # | 크기(MB) | 경로 |
|---|---|---|
| 1 | 701.8 | torch/lib/torch_cuda.dll |
| 2 | 368.2 | torch/lib/cublasLt64_12.dll |
| 3 | 364.7 | torch/lib/cudnn_engines_precompiled64_9.dll |
| 4 | 217.1 | torch/lib/cusparse64_12.dll |
| 5 | 209.9 | torch/lib/cudnn_adv64_9.dll |
| 6 | 206.0 | torch/lib/cufft64_11.dll |
| 7 | 98.1 | torch/lib/cusolver64_11.dll |
| 8 | 97.8 | torch/lib/torch_cpu.dll |
| 9 | 97.4 | torch/lib/cudnn_ops64_9.dll |
| 10 | 74.8 | torch/lib/cublas64_12.dll |
| 11 | 55.9 | torch/lib/cusolverMg64_11.dll |
| 12 | 55.6 | torch/lib/curand64_10.dll |
| 13 | 45.6 | llvmlite/binding/llvmlite.dll |
| 14 | 22.2 | torch/lib/cudnn_heuristic64_9.dll |
| 15 | 20.5 | torch/lib/nvrtc64_120_0.alt.dll |

(크기는 `%(objectsize:disk)`, 즉 loose 압축 크기.)

### 디렉터리별 합계 (`.venv-align` 제외한 나머지가 전부 합쳐도 약 0.3GB)
| 경로 | 크기 | 비고 |
|---|---|---|
| .venv-align | 2,937MB | 위 원인 |
| docs/reports | 167MB | 렌더 mp4/png 리포트 269개 |
| cozy_lofi/audio | 38.6MB | 오디오 |
| samples/mop_final.mp4 | 28.6MB | |
| cozy_lofi/assets | 27.5MB | |
| queue/state.json | 25.5MB | 1,316 리비전 (자주 커밋되는 상태 파일) |
| assets/studio_kit, assets/anchor | 15.5MB, 11.7MB | |

## 3. 정리 계획 (권장: 재작성 없는 3단계)
1. **A안(권장, 위험 최소)**: `backup/pre-139` 에 더 이상 쓸 데가 없다고 확인되면 로컬 브랜치만 삭제 → reflog 만료 → `git gc --prune=now --aggressive`.
   - `git branch -D backup/pre-139` (원격에 없으므로 원격 영향 0)
   - `git reflog expire --expire=now --all && git gc --prune=now`
   - 롤백이 필요하면 삭제 전 `git bundle create D:/backup/pre-139.bundle backup/pre-139` 는 3GB 라 비추. 대신 필요한 파일이 있으면 `git diff main backup/pre-139 -- . ':!.venv-align'` 로 비-venv 변경만 확인 후 포기/보존 판단.
2. **repack**: 현재 pack 이 0개라 `git gc` 만으로도 delta 압축 효과가 크다.
3. **B안(선택, 2차)**: 이후에도 `queue/state.json`(25MB/1,316 리비전)·`docs/reports` 영상이 거슬리면 그때만 filter-repo 검토. 지금은 비추(절감 대비 위험이 큼).

### 예상 절감
| 단계 | .git 크기 |
|---|---|
| 현재 | 3.2 GB |
| A안 + gc (main 만 남음) | **약 150~300 MB** (main 블롭 합계 ≈ 0.3GB 가 pack delta 로 줄어듦, 추정) |
| B안 추가(state.json·reports 영상 제거) | 약 50~100 MB (추정) |

## 4. worktree 환경 주의점 (QA 등)
- A안은 **ref 삭제 + gc 뿐**이라 커밋 SHA 가 바뀌지 않는다 → worktree 재연결·원격 force push·롤백 태그 영향 없음.
- 단, gc 전에 **모든 worktree 가 `backup/pre-139` 를 체크아웃하고 있지 않은지** 확인(`git worktree list`: 현재 QA 는 detached 733e494). detached 커밋이 `backup/pre-139` 에서만 도달 가능하면 gc 로 사라진다 → `git merge-base --is-ancestor 733e494 main` 확인.
- worktree 별 HEAD/index 는 `.git/worktrees/*` 에 있고 같은 object store 를 공유하므로 gc 는 한 번만 하면 된다. 다른 worktree 의 워커가 도는 중(git 락·워커 push)에는 실행 금지.
- 태그 `backup/local-main-20261209` 는 main 계열(venv 0개)이라 gc 후에도 유지된다.
- **B안(재작성)을 하게 될 경우**: 모든 SHA 변경 → 각 worktree 에서 `git fetch && git reset`/재클론 필요, 원격은 `git push --force-with-lease=main:<기대SHA>` 로만, 롤백 태그는 옛 SHA 를 가리켜 용량을 계속 붙잡으므로 재작성 전 백업 번들 후 태그 삭제/이관, 워커·큐(`git_push.lock`) 정지 필수.

## 5. 실행 전 체크리스트
- [ ] `backup/pre-139` 가 이슈 #139 해결 후 불필요한지 주열님 확인 (메모리: 푸시 금지 브랜치)
- [ ] `git diff --stat main backup/pre-139 -- . ':!.venv-align'` 로 보존할 비-venv 변경 없음 확인
- [ ] 모든 worktree HEAD 가 `backup/pre-139` 에서만 도달 가능한 커밋이 아님 확인
- [ ] 워커·데몬·git_push.lock 보유 프로세스 정지, 진행 중 렌더 없음
- [ ] 디스크 여유 확인(gc 중 임시로 추가 공간 필요)
- [ ] (B안만) 전체 백업 `git clone --mirror`, 팀 공지, force-with-lease 기대 SHA 기록
- [ ] 실행 후: `git count-objects -vH`, `git fsck`, 각 worktree `git status`, pytest 관련 파일 1~2개
