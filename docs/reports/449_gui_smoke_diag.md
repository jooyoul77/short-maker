# 449 — #448 GUI 스모크 진단값
```json
{
 "attempted": true,
 "ok": false,
 "bridge_alive": true,
 "driver_rc": 1,
 "driver_seconds": 12.6,
 "driver_tail": [
  "=== STAGE 2: 31 commands ===",
  "[S2 01/31] s2.canyon_night_facade   bld_l1_glass     FAILED E_BLOCK {\"code\": \"E_BLOCK\", \"message\": \"AttributeError: 'Api' object has no attribute 'search_assets'\", \"traceback\": \"Traceback (most recent call last):\\n  File \\\"D:\\\\tools\\\\3d-studio\\\\live\\\\blender_profile\\\\extensions\\\\user_default\\\\live_macro_bridge\\\\bridge.py\\\", line 523, in process_next\\n    out = fn(ap",
  "stage 2 aborted on failure",
  "DRIVER_DONE recipe=yeouido_canyon_night_v1 ok=False failures=1 snapshots=1 seconds=12.6"
 ],
 "view_ok": true,
 "view_tail": [
  "  \"warnings\": []",
  "}"
 ],
 "play_ok": true,
 "play_tail": [
  "  \"snapshot\": null,",
  "  \"warnings\": []",
  "}"
 ]
}
```

## output log grep (FAILED/DRIVER/GUI)
```
4:[21:51:10] driver list=True dry=True doctor=True
12:[21:52:40] gui_smoke ok=False
14:RESULT {"assets_used": ["acg_Asphalt033_2K-JPG", "acg_Facade001_2K-JPG", "acg_Facade006_2K-JPG", "acg_Facade009_2K-JPG", "acg_Facade017_2K-JPG", "acg_Facade018A_2K-JPG", "acg_Facade021A_2K-JPG", "ph_concrete_floor_worn_001_2K", "ph_slab_tiles_2K"], "blocks": 50, "bridge_checks": "37/37", "car_kinds": {"bus": 3, "sedan": 8, "suv": 4, "van": 3}, "cars": 18, "commands_night": "82/82", "compositor": "Bloom", "external_images": 36, "facade_assets": ["acg_Facade001_2K-JPG", "acg_Facade006_2K-JPG", "acg_Facade009_2K-JPG", "acg_Facade017_2K-JPG", "acg_Facade018A_2K-JPG", "acg_Facade021A_2K-JPG"], "gui_smoke": false, "headlights": 18, "hero_frame_base": "#5E0E1B", "hero_glass_asset": "acg_Facade009_2K-JPG", "lamp_bulbs": 40, "lamp_lights": 30, "lights_energy_w": 22800.0, "materials": 49, "objects": 152, "ok": true, "recipe_checks_night": "20/20", "recipe_checks_v1": "20/20", "recipe_checks_v2": "20/20", "road_asset": "acg_Asphalt033_2K-JPG", "road_roughness_var": 0.34, "seconds": 89.8, "sign_panels": 9, "sky_sunset": 1.5, "stills": 3, "taillights": 18, "taxis": 4, "video_frames": 150, "video_ok": true, "warnings": 0, "window_lit": 0.24}
```
