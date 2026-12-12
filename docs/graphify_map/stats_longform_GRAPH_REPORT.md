# Graph Report - stats_longform  (2026-12-12)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 456 nodes · 1049 edges · 13 communities (10 shown, 3 thin omitted)
- Extraction: 94% EXTRACTED · 6% INFERRED · 0% AMBIGUOUS · INFERRED: 67 edges (avg confidence: 0.85)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `021699ec`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- Font and Text Rendering
- Auto Episode Finalize Gate
- Episode Scripts and Facts
- Longform Chapter Rendering
- Shorts Layer Renderer
- Episode Shorts Builders
- Chart Animation Canvas
- Shared Episode Utilities
- Thumbnail Templates
- Issue Shorts From JSON

## God Nodes (most connected - your core abstractions)
1. `main()` - 24 edges
2. `render()` - 18 edges
3. `Canvas` - 17 edges
4. `ease()` - 15 edges
5. `main()` - 14 edges
6. `render()` - 14 edges
7. `render_chapter()` - 12 edges
8. `font()` - 12 edges
9. `render_chart_clip()` - 12 edges
10. `_legacy()` - 11 edges

## Surprising Connections (you probably didn't know these)
- `render_split_clip()` --calls--> `font()`  [INFERRED]
  chart_animator.py → common.py
- `split_number_boxes()` --calls--> `font()`  [INFERRED]
  chart_animator.py → common.py
- `render()` --calls--> `precheck_and_lock()`  [INFERRED]
  shorts_render.py → shorts_issue_json.py
- `render()` --calls--> `teaser_for()`  [INFERRED]
  shorts_02.py → shorts_render.py
- `build()` --calls--> `check_numbers()`  [INFERRED]
  curated_script_01.py → script_builder.py

## Import Cycles
- None detected.

## Communities (13 total, 3 thin omitted)

### Community 0 - "Font and Text Rendering"
Cohesion: 0.06
Nodes (52): clamp(), color(), ffmpeg_bin(), font(), nchars(), work_dir(), run(), anim_end() (+44 more)

### Community 1 - "Auto Episode Finalize Gate"
Cohesion: 0.07
Nodes (34): drop_voice(), dur(), main(), read_script_long(), read_script_short(), rerender_long(), _re(), rerender_short() (+26 more)

### Community 2 - "Episode Scripts and Facts"
Cohesion: 0.07
Nodes (26): build(), build(), allowed_numbers(), build(), spoken_fix(), allowed_numbers(), build(), spoken_fix() (+18 more)

### Community 3 - "Longform Chapter Rendering"
Cohesion: 0.09
Nodes (32): build_ass(), check_facts(), cover_fit(), cue_lines(), ff(), _finish_preview(), free_comfy(), gate_items() (+24 more)

### Community 4 - "Shorts Layer Renderer"
Cohesion: 0.10
Nodes (24): apply_anchor(), back(), card_layer(), check_short_facts(), chunk_subs(), cta_layer(), cut_filter(), ease() (+16 more)

### Community 5 - "Episode Shorts Builders"
Cohesion: 0.08
Nodes (12): main(), main(), top_layer(), main(), top_layer(), main(), top_layer(), ensure_bg() (+4 more)

### Community 6 - "Chart Animation Canvas"
Cohesion: 0.12
Nodes (19): Canvas, _composite(), draw_bars(), draw_donut(), draw_gauge(), draw_kpis(), draw_line(), draw_table() (+11 more)

### Community 7 - "Shared Episode Utilities"
Cohesion: 0.09
Nodes (14): atempo_for(), bad_numbers(), econ_atempo(), episode_dir(), find_queue(), _font_path(), has_english(), load_episode() (+6 more)

### Community 8 - "Thumbnail Templates"
Cohesion: 0.10
Nodes (10): make_thumb_auto_ev(), make_thumb_auto_fomc(), make_thumb_auto_tax(), backdrop(), draw_variant(), _fit(), _font(), hook_variants() (+2 more)

### Community 9 - "Issue Shorts From JSON"
Cohesion: 0.16
Nodes (12): anchor_plan(), build_meta(), check_facts(), ensure_bg(), estimate_sec(), install_top_layer(), load_order(), main() (+4 more)

## Knowledge Gaps
- **3 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `render_variants()` connect `Thumbnail Templates` to `Auto Episode Finalize Gate`?**
  _High betweenness centrality (0.022) - this node is a cross-community bridge._
- **Are the 5 inferred relationships involving `main()` (e.g. with `make_thumb_02()` and `make_thumb_03()`) actually correct?**
  _`main()` has 5 INFERRED edges - model-reasoned connections that need verification._
- **Should `Font and Text Rendering` be split into smaller, more focused modules?**
  _Cohesion score 0.05721168322794339 - nodes in this community are weakly interconnected._
- **Why does `main()` connect `Longform Chapter Rendering` to `Font and Text Rendering`, `Thumbnail Templates`, `Episode Shorts Builders`?**
  _High betweenness centrality (0.019) - this node is a cross-community bridge._
- **Should `Auto Episode Finalize Gate` be split into smaller, more focused modules?**
  _Cohesion score 0.06605222734254992 - nodes in this community are weakly interconnected._
- **Why does `render_chart_clip()` connect `Chart Animation Canvas` to `Auto Episode Finalize Gate`?**
  _High betweenness centrality (0.015) - this node is a cross-community bridge._
- **Should `Episode Scripts and Facts` be split into smaller, more focused modules?**
  _Cohesion score 0.06801346801346801 - nodes in this community are weakly interconnected._