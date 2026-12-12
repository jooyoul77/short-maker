# Graph Report - studio  (2026-12-12)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 2260 nodes · 5417 edges · 95 communities (85 shown, 10 thin omitted)
- Extraction: 96% EXTRACTED · 4% INFERRED · 0% AMBIGUOUS · INFERRED: 214 edges (avg confidence: 0.88)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `021699ec`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- Web Studio Frontend
- Channel Radar Analysis
- Video Precheck Guards
- Focus Short Builder
- Batch Kit Processing
- Subtitle Alignment Splitting
- Audio Mixing Kit
- Product Metadata Builder
- Studio CLI Checks
- Anchor Voice Lock Lab
- Gemini TTS Client
- Before-After Cuts
- Subtitle Style Schema
- Video Upscaling Engine
- Voice Design Lab
- Timeline Calculation
- Git Queue Store
- Radar Batch Quotas
- One-Click Remake
- Env Key Loader
- Scene Clip Schema
- Web API Server
- Anchor PIP Compositing
- Queue State Model
- Project File Storage
- Qwen Token Alignment
- Market Signal Scanner
- Radar Web UI
- Atomic JSON Notifications
- Anchor Voice Measurement
- Coupang Product Fetching
- Script Pronunciation Guard
- Voice Precheck Lock
- Direct Run Contract
- Scene Project Initialization
- External Clip Bridge
- Project Meta Schema
- Loudness Emphasis Detection
- Narration TTS Generation
- Preview, Cover, I2V
- Image Quality Gate
- Gemini Text API
- Hook Overlay Planning
- Product Hook Generation
- Three-Pass Rendering
- Worker Claude Runner
- Project Root Schema
- Worker Locking & Orders
- Worker Heartbeat Reporting
- Genre Presets & Guards
- Worker Task Processing
- RIFE Frame Interpolation
- Queue Fetch & Mirroring
- Export Settings Schema
- Voice Plan Mapping
- Progress Tracking
- Store Runner Beater
- Anchor Voice Adapter
- ComfyUI Image Generation
- Watchdog Single Instance
- Korean Number Reading
- Kit Path Helpers
- ComfyUI Launch Control
- Project Items Schema
- Subtitle Keyword Highlight
- Heartbeat State
- Pronunciation Probe Registry
- HTML Price Parsing
- Safe Media Paths
- Kit Runner Pipeline
- Project Validation Report
- Transition Duration Schema
- ComfyUI Restart Queue
- Product HTML Parsing
- No-Op Progress
- Freeze Tail Field
- Web Studio Entry
- End Time Field
- Fade-In Field
- Fade-Out Field
- ID Pattern Field
- Out Point Field
- Prompt Source Enum
- Role Enum Field
- Seed Field
- Source Path Field
- Start Time Field
- Text Field
- Date & Decimal Reading
- Clock Hour Reading

## God Nodes (most connected - your core abstractions)
1. `App` - 58 edges
2. `KitPaths` - 51 edges
3. `create_app()` - 42 edges
4. `GitQueueStore` - 39 edges
5. `main()` - 30 edges
6. `build()` - 29 edges
7. `fmt()` - 29 edges
8. `Timeline` - 26 edges
9. `log()` - 25 edges
10. `Preview` - 24 edges

## Surprising Connections (you probably didn't know these)
- `kit_state()` --uses--> `KitPaths`  [INFERRED]
  remake.py → core/paths.py
- `main()` --calls--> `create_app()`  [INFERRED]
  app.py → server/api.py
- `check_ffmpeg()` --uses--> `FFmpegError`  [INFERRED]
  cli.py → pipeline/ffmpeg.py
- `main()` --uses--> `FFmpegError`  [INFERRED]
  cli.py → pipeline/ffmpeg.py
- `_probe_len()` --uses--> `FFmpegError`  [INFERRED]
  cli.py → pipeline/ffmpeg.py

## Import Cycles
- None detected.

## Communities (95 total, 10 thin omitted)

### Community 0 - "Web Studio Frontend"
Cohesion: 0.05
Nodes (23): App, app, CUT(), http(), media(), db(), media(), Preview (+15 more)

### Community 1 - "Channel Radar Analysis"
Cohesion: 0.07
Nodes (52): analyze_channel(), _arr(), _ch_cache(), _ch_cache_save(), channel_saved(), _channel_stats(), fetch_transcript(), gemini_json() (+44 more)

### Community 2 - "Video Precheck Guards"
Cohesion: 0.06
Nodes (47): check_container(), check_cut_lock(), check_cut_rhythm(), check_frames(), check_hook(), _check_narration(), _check_once(), cuts_rule() (+39 more)

### Community 3 - "Focus Short Builder"
Cohesion: 0.07
Nodes (36): find_font(), apply_compare(), assign_shots(), badge_overlays(), _badge_text(), build(), build_subs(), _video_rerender() (+28 more)

### Community 4 - "Batch Kit Processing"
Cohesion: 0.06
Nodes (35): fmt(), main(), plan(), read_list(), json_path(), read(), txt_path(), write() (+27 more)

### Community 5 - "Subtitle Alignment Splitting"
Cohesion: 0.06
Nodes (35): break_cost(), chunk_text(), cps(), _cut_silence(), distribute(), guard_lines(), guard_scores(), guard_summary() (+27 more)

### Community 6 - "Audio Mixing Kit"
Cohesion: 0.11
Nodes (32): bandpass(), bgm_path(), db(), duck_gain(), ensure(), fades(), fft_lowpass(), frame_rms() (+24 more)

### Community 7 - "Product Metadata Builder"
Cohesion: 0.07
Nodes (35): apply_order_defaults(), build_meta(), _clean(), format_price(), _hashtags(), _intro(), _list(), littly_number() (+27 more)

### Community 8 - "Studio CLI Checks"
Cohesion: 0.08
Nodes (41): _apply_presets(), build_parser(), check_comfy(), check_comfy_models(), check_disk(), check_edge_tts(), check_ffmpeg(), check_font() (+33 more)

### Community 9 - "Anchor Voice Lock Lab"
Cohesion: 0.08
Nodes (32): anchor_record(), assemble(), cut_items(), ensure_model(), f0_consistency(), _ff(), find_selected(), lock() (+24 more)

### Community 10 - "Gemini TTS Client"
Cohesion: 0.08
Nodes (30): _asr_words(), available_models(), build_prompt(), _call(), _energy_bounds(), GeminiQuotaError, GeminiTTSError, _key() (+22 more)

### Community 11 - "Before-After Cuts"
Cohesion: 0.07
Nodes (27): apply_order(), cut_sec(), draft_prompts(), expand(), _find_scene(), is_ba(), plan_cuts(), _scene_images() (+19 more)

### Community 12 - "Subtitle Style Schema"
Cohesion: 0.04
Nodes (47): maximum, minimum, type, type, type, type, type, minimum (+39 more)

### Community 13 - "Video Upscaling Engine"
Cohesion: 0.10
Nodes (31): build_workflow(), _candidate_dirs(), chain_settings(), _comfy_frame(), comfy_models(), decide_engine(), _enc(), ensure_model() (+23 more)

### Community 14 - "Voice Design Lab"
Cohesion: 0.09
Nodes (30): candidate_items(), candidates(), clean(), cut_cer(), ensure_model(), _ff(), judge(), main() (+22 more)

### Community 15 - "Timeline Calculation"
Cohesion: 0.07
Nodes (24): clip_duration(), clip_starts(), fit_to_narration(), _front_cuts(), normalize(), snap(), tempo_expand(), tempo_settings() (+16 more)

### Community 16 - "Git Queue Store"
Cohesion: 0.12
Nodes (3): GitQueueStore, main(), mask()

### Community 17 - "Radar Batch Quotas"
Cohesion: 0.11
Nodes (26): build_plan(), _ch_key(), clean_channel(), daily_skip(), describe(), install_counter(), counted(), _key_state() (+18 more)

### Community 18 - "One-Click Remake"
Cohesion: 0.09
Nodes (18): analyze_benchmark(), beat_args(), build_prompt(), formula_text(), kit_state(), main(), make_kit_name(), queue_images() (+10 more)

### Community 19 - "Env Key Loader"
Cohesion: 0.14
Nodes (26): _default_path(), get(), import_keys(), load_env(), mask(), parse(), backup(), _backup_dir() (+18 more)

### Community 20 - "Scene Clip Schema"
Cohesion: 0.06
Nodes (36): type, minimum, type, type, type, minimum, type, properties (+28 more)

### Community 21 - "Web API Server"
Cohesion: 0.08
Nodes (16): create_app(), _apply_prompt(), events(), get_project(), new_kit(), open_folder(), presets_apply(), put_project() (+8 more)

### Community 22 - "Anchor PIP Compositing"
Cohesion: 0.10
Nodes (18): _close(), compose_pip(), _default_crop(), _encoder(), _ff(), _frames(), _info(), _log() (+10 more)

### Community 23 - "Queue State Model"
Cohesion: 0.12
Nodes (6): idempotency_key(), kind_of(), lease(), lease_expired(), normalize(), parse()

### Community 24 - "Project File Storage"
Cohesion: 0.10
Nodes (16): load(), ProjectError, save(), run(), analyze(), analyze_file(), compose(), fetch_ref_audio() (+8 more)

### Community 25 - "Qwen Token Alignment"
Cohesion: 0.09
Nodes (16): available(), clustered(), cmp_tokens(), _fill_gaps(), _heard_in(), map_chunk_tokens(), merge_units(), _norm() (+8 more)

### Community 26 - "Market Signal Scanner"
Cohesion: 0.11
Nodes (17): _download(), fact_draft(), _hook_name(), _hook_texts(), load_rows(), main(), loader(), make_hook() (+9 more)

### Community 27 - "Radar Web UI"
Cohesion: 0.17
Nodes (30): api(), BEATS_ORDER, card(), closeModal(), day(), doChannel(), doSearch(), esc() (+22 more)

### Community 28 - "Atomic JSON Notifications"
Cohesion: 0.12
Nodes (11): read_json(), write_json(), alert(), credentials(), main(), send(), build_status(), latest_alert() (+3 more)

### Community 29 - "Anchor Voice Measurement"
Cohesion: 0.11
Nodes (14): _end_drops(), expected_sec(), _f0_rms(), load_ref_tone(), load_seoyeon_tone(), measure_number_gap(), measure_ref_style(), _num() (+6 more)

### Community 30 - "Coupang Product Fetching"
Cohesion: 0.17
Nodes (22): _assemble(), build_llm_prompt(), call_gemini(), call_ollama(), canonical_url_from_html(), _default_fetch_bytes(), default_out_name(), download_images() (+14 more)

### Community 31 - "Script Pronunciation Guard"
Cohesion: 0.19
Nodes (20): _clean_num_str(), _date_found(), alt(), _date_matches(), expand_econ_abbr(), _get_number_candidates(), guard_cut(), guard_script_lines() (+12 more)

### Community 32 - "Voice Precheck Lock"
Cohesion: 0.13
Nodes (16): assemble_from_lock(), _comparable(), compare_form(), cut_hash(), _hint(), _judge(), _listen(), lock_and_save() (+8 more)

### Community 33 - "Direct Run Contract"
Cohesion: 0.15
Nodes (15): allowed_roots(), check_issue(), check_product(), fixed_env(), issue_argv(), parse_direct(), parse_direct_obj(), _parse_output() (+7 more)

### Community 34 - "Scene Project Initialization"
Cohesion: 0.14
Nodes (17): camera_style(), _default_source(), draft_prompts(), estimate_seconds(), _finish(), _group(), init_project(), load_template() (+9 more)

### Community 35 - "External Clip Bridge"
Cohesion: 0.13
Nodes (12): ClipCursor, collect(), _even(), list_inbox(), parse_crop(), prepare(), probe(), resolve() (+4 more)

### Community 36 - "Project Meta Schema"
Cohesion: 0.08
Nodes (24): type, minimum, type, minimum, type, minLength, type, properties (+16 more)

### Community 37 - "Loudness Emphasis Detection"
Cohesion: 0.13
Nodes (9): speech_window(), find_emphasis_spans(), read_wav_mono(), spans_to_cut_index(), _window_db(), measure(), sample_jobs(), selftest() (+1 more)

### Community 38 - "Narration TTS Generation"
Cohesion: 0.19
Nodes (14): assemble_narration(), concat_wavs(), _edge_scene(), _gemini_all(), mp3_to_wav(), narration_settings(), run(), split_long() (+6 more)

### Community 39 - "Preview, Cover, I2V"
Cohesion: 0.12
Nodes (3): generate(), I2VError, run()

### Community 40 - "Image Quality Gate"
Cohesion: 0.16
Nodes (12): _char_count(), check_image(), ensure_scene(), _init_ocr(), _lap_var(), _load_gray(), new_seed(), ocr_name() (+4 more)

### Community 41 - "Gemini Text API"
Cohesion: 0.12
Nodes (10): _Budget, default_transport(), generate(), mask(), _parse(), probe(), _redact(), remember_model() (+2 more)

### Community 42 - "Hook Overlay Planning"
Cohesion: 0.14
Nodes (11): build_html(), _esc(), find_badges(), hook_lines(), _hook_text(), hyperframes_available(), OverlayError, plan() (+3 more)

### Community 43 - "Product Hook Generation"
Cohesion: 0.21
Nodes (15): append_history(), apply_order(), choose_style(), _fields(), fits(), _history_path(), hook_lines(), load_history() (+7 more)

### Community 44 - "Three-Pass Rendering"
Cohesion: 0.18
Nodes (14): _stamp_set(), ass_text(), ass_time(), build(), _cache_path(), clip_key(), hook_settings(), hook_text() (+6 more)

### Community 45 - "Worker Claude Runner"
Cohesion: 0.15
Nodes (11): claude_cmd(), _claude_probe(), _env_int(), _env_str(), gitq_pick(), known_tasks(), _light_model_ok(), _max_turns_args() (+3 more)

### Community 46 - "Project Root Schema"
Cohesion: 0.10
Nodes (19): type, minLength, type, properties, audio, narration, revision, updated_at (+11 more)

### Community 47 - "Worker Locking & Orders"
Cohesion: 0.11
Nodes (12): acquire_lock(), direct_files(), gitq_save(), gitq_seen(), imported_by_store(), main(), remember_tasks(), stable_direct() (+4 more)

### Community 48 - "Worker Heartbeat Reporting"
Cohesion: 0.15
Nodes (6): beat_age(), is_alive(), pid_alive(), row(), update(), _kill_tree()

### Community 49 - "Genre Presets & Guards"
Cohesion: 0.17
Nodes (11): apply_order_guards(), genre_file(), GenreError, has_link_word(), is_product(), list_genres(), load_genre(), pick_title() (+3 more)

### Community 50 - "Worker Task Processing"
Cohesion: 0.15
Nodes (12): claude_env(), claude_logged_in(), _git(), gitq_record_failed(), log(), run_direct_one(), run_one(), now() (+4 more)

### Community 51 - "RIFE Frame Interpolation"
Cohesion: 0.19
Nodes (9): _encode_fps(), ff_rel(), InterpError, interpolate_file(), parse_fps(), pick_multiplier(), rife_available(), run() (+1 more)

### Community 52 - "Queue Fetch & Mirroring"
Cohesion: 0.18
Nodes (11): copy_atomic(), ensure_dirs(), ensure_dirs_at(), _git_cap(), git_queue_fetch(), process(), read_tail(), run_focus_short() (+3 more)

### Community 53 - "Export Settings Schema"
Cohesion: 0.12
Nodes (16): type, maximum, minimum, type, type, properties, required, type (+8 more)

### Community 54 - "Voice Plan Mapping"
Cohesion: 0.20
Nodes (9): apply_pronunciation(), _accept(), build_plan(), default_llm(), gate_form(), is_ambiguous(), join_cuts(), rule_spoken() (+1 more)

### Community 55 - "Progress Tracking"
Cohesion: 0.19
Nodes (6): main(), _now(), _Null, Progress, read(), _write()

### Community 56 - "Store Runner Beater"
Cohesion: 0.18
Nodes (3): Beater, new_files(), StoreRunner

### Community 57 - "Anchor Voice Adapter"
Cohesion: 0.31
Nodes (10): available(), batch(), build_jobs(), dotenv_value(), _fallback(), locked(), main(), rollback_off() (+2 more)

### Community 58 - "ComfyUI Image Generation"
Cohesion: 0.21
Nodes (7): audit_sampler(), free_models(), generate(), http_json(), ImageError, patch_workflow(), _product_hint()

### Community 59 - "Watchdog Single Instance"
Cohesion: 0.23
Nodes (4): lock_held(), main(), single_instance(), Watchdog

### Community 60 - "Korean Number Reading"
Cohesion: 0.20
Nodes (8): load_pronunciation(), normalize_tts_text(), rep(), respace_tts_text(), rep(), _spaced_int(), spell_numbers(), rep()

### Community 62 - "ComfyUI Launch Control"
Cohesion: 0.16
Nodes (10): build_comfy_cmd(), ck_attention_bad(), comfy_main_line(), comfy_portable_dir(), comfy_supports_flag(), comfy_up(), ensure_comfy(), mark_ck_bad() (+2 more)

### Community 63 - "Project Items Schema"
Cohesion: 0.21
Nodes (13): items, items, type, required, type, items, clips, scenes (+5 more)

### Community 64 - "Subtitle Keyword Highlight"
Cohesion: 0.24
Nodes (6): _kw_re(), _line(), markup(), _spans(), style_cfg(), _tags()

### Community 65 - "Heartbeat State"
Cohesion: 0.29
Nodes (4): Heartbeat, read_heartbeat(), write_heartbeat(), fmt()

### Community 66 - "Pronunciation Probe Registry"
Cohesion: 0.27
Nodes (7): apply_registry(), _load(), lookup(), main(), probe(), put(), variants()

### Community 67 - "HTML Price Parsing"
Cohesion: 0.26
Nodes (11): _drop_scripts(), _element_fragment(), _elements(), _meta_bits(), plain(), row(), _money(), _near_percent() (+3 more)

### Community 68 - "Safe Media Paths"
Cohesion: 0.18
Nodes (6): make_cover(), frame(), media(), thumbs(), upload(), safe_media()

### Community 69 - "Kit Runner Pipeline"
Cohesion: 0.24
Nodes (3): apply_order_export(), comfy_free(), Runner

### Community 70 - "Project Validation Report"
Cohesion: 0.22
Nodes (6): _check(), _line_of(), record_report(), _type_ok(), validate(), fmt()

### Community 71 - "Transition Duration Schema"
Cohesion: 0.25
Nodes (8): minimum, type, duration, transition, type, properties, required, type

### Community 72 - "ComfyUI Restart Queue"
Cohesion: 0.29
Nodes (4): check_restart(), find_queue(), kill_comfy(), run_store()

### Community 73 - "Product HTML Parsing"
Cohesion: 0.40
Nodes (5): collect_image_urls(), _extract_ld(), _merge_price(), parse_price(), parse_product_html()

### Community 75 - "Freeze Tail Field"
Cohesion: 0.50
Nodes (4): maximum, minimum, type, freeze_tail

### Community 77 - "End Time Field"
Cohesion: 0.67
Nodes (3): minimum, type, end

### Community 78 - "Fade-In Field"
Cohesion: 0.67
Nodes (3): minimum, type, fade_in

### Community 79 - "Fade-Out Field"
Cohesion: 0.67
Nodes (3): minimum, type, fade_out

### Community 80 - "ID Pattern Field"
Cohesion: 0.67
Nodes (3): pattern, type, id

### Community 81 - "Out Point Field"
Cohesion: 0.67
Nodes (3): minimum, type, out

### Community 82 - "Prompt Source Enum"
Cohesion: 0.67
Nodes (3): enum, type, prompt_source

### Community 83 - "Role Enum Field"
Cohesion: 0.67
Nodes (3): role, enum, type

### Community 84 - "Seed Field"
Cohesion: 0.67
Nodes (3): seed, minimum, type

### Community 85 - "Source Path Field"
Cohesion: 0.67
Nodes (3): src, minLength, type

### Community 86 - "Start Time Field"
Cohesion: 0.67
Nodes (3): start, minimum, type

### Community 87 - "Text Field"
Cohesion: 0.67
Nodes (3): text, minLength, type

## Knowledge Gaps
- **10 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `create_app()` connect `Web API Server` to `Safe Media Paths`, `Preview, Cover, I2V`, `Web Studio Entry`, `One-Click Remake`, `Kit Path Helpers`?**
  _High betweenness centrality (0.033) - this node is a cross-community bridge._
- **Should `Web Studio Frontend` be split into smaller, more focused modules?**
  _Cohesion score 0.051368578927634044 - nodes in this community are weakly interconnected._
- **Why does `GitQueueStore` connect `Git Queue Store` to `ComfyUI Restart Queue`, `Worker Locking & Orders`, `Queue State Model`, `Store Runner Beater`, `Watchdog Single Instance`, `Atomic JSON Notifications`?**
  _High betweenness centrality (0.026) - this node is a cross-community bridge._
- **Should `Channel Radar Analysis` be split into smaller, more focused modules?**
  _Cohesion score 0.07330618289522399 - nodes in this community are weakly interconnected._
- **Why does `fmt()` connect `Heartbeat State` to `Worker Heartbeat Reporting`, `Git Queue Store`, `Queue State Model`, `Watchdog Single Instance`, `Atomic JSON Notifications`?**
  _High betweenness centrality (0.016) - this node is a cross-community bridge._
- **Should `Video Precheck Guards` be split into smaller, more focused modules?**
  _Cohesion score 0.061507936507936505 - nodes in this community are weakly interconnected._
- **Should `Focus Short Builder` be split into smaller, more focused modules?**
  _Cohesion score 0.07103825136612021 - nodes in this community are weakly interconnected._