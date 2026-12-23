# TreeGen Studio engine plugins

[Illustrated tutorials](../README.md) · [Complete kit and individual plugins](../reference/downloads.md) · [Troubleshooting](../reference/troubleshooting.md)

The complete kit and offline guide include the tutorials in `docs/index.html`. If you downloaded the English Oak example, open `Oak.json` in Studio to edit the recipe. Import `Oak.treegen` to test the Mobile levels or `OakNanite.treegen` to try the full mesh in Unreal. The sample also contains OBJ, FBX and PTT1 exports.

Choose **Export → Engine plugins** on a single model. Drag the resulting `.treegen` into a project with the matching plugin installed. The model carries its recipe, mesh levels, colour, normal and occlusion/roughness/metallic maps, vertex tint, wind parameters and any selected collision capsules. Importing a file works offline with no server.

To work live, extract **TreeGen-Engines.zip** and run `node scripts/bridge.js` from its root with Node 20 or newer. From a source checkout, use `npm ci`, `npm run build`, then `npm run bridge`. Open Studio from the editor menu. Keep one tab open per editor. Each tab has its own model and accepts calls from the matching plugin. The website runs in your normal WebGL2 browser. The editor imports a snapshot when you request one. Stop the bridge with Ctrl+C.

## Picking a format

| Export menu | Use it for | What to expect |
| --- | --- | --- |
| Wavefront mesh | One standalone OBJ | Positions in metres, triangles, normals, UVs and RGB vertex colours. No side files. Some readers ignore vertex colours. Leaf cards need a material to show cutouts. |
| Model + materials | OBJ ZIP | Extract the ZIP first. Keep the MTL, textures, separate leaf mask and optional collision data beside the OBJ. Readers vary in their use of PBR maps. |
| 3D model | GLB or embedded glTF | A portable textured mesh. Use the separate skeletal export for bones and animation clips. |
| Autodesk FBX | FBX interchange | Textured static geometry in metre scale. Verify transparency in the receiving material editor. |
| Misc → Shader graph | ZIP | Editable source graph, GLSL functions and setup notes. Use unstyled geometry with these functions. |
| Misc → Leaf transforms | JSON | [Leaf bases, rotations, sizes and stable IDs per mesh LOD](https://github.com/SamG-Coder/ProcThreeTree/blob/main/docs/custom-leaves.md). |
| Misc → USD package | USDZ | Mesh and bundled textures. |
| Misc → Vertex colours | Binary PLY | Geometry, vertex colour, UVs and normals. Material bindings and cutout masks are omitted. |
| Misc → Triangle mesh | Binary STL | Unitless triangles. Transparent areas become solid faces. Thin cards and branches can be open surfaces. |
| Engine plugins | Unity, Unreal and Godot | Native assets with runtime wind and mesh LODs, plus an editable Blender import. Convert the same file to a [GIANTS .i3d](giants.md) for Farming Simulator 25. |
| Unreal Nanite | Unreal Editor | A full-resolution `-nanite.treegen` source for building a Nanite-enabled Static Mesh. |
| Misc → BlenderCLI | PTT1 | One zlib-compressed mesh level for Blender and existing SmartImposter workflows. |

For graph styles, use **Apply style** before export. The matching Unity, Unreal and Godot plugins read the baked geometry, colours and textures and honour the unlit setting. The lighting baked by **Canopy light** stays fixed while the leaves move with wind. Choose PBR lighting on **Tree output** for a material that responds to the engine lights. See the [shader graph guide](https://github.com/SamG-Coder/ProcThreeTree/blob/main/docs/shader-graph.md).

Static model actions export the selected profile’s first mesh. **Mobile LOD0** has already been simplified. For close work use **Full** and select the required mesh detail before exporting. The Nanite action always uses the unsimplified generated mesh at the current mesh detail. It does not change the editor profile.

**LODs → Collision** can add trunk or branch capsules to the engine file. With collision off there are no generated colliders. The engine file holds one to six mesh levels. Use the separate atlas exporter or the target renderer’s own bake for distant impostors. Engine wind uses the controls under **Scene → Shader wind** even when preview animation is paused. Set strength to zero to export a still model. Stone stays rigid.

## Unity

1. In Package Manager choose **Install package from disk** and select `plugins/unity/package.json`. Keep the package and its `.meta` files together.
2. Copy a `.treegen` file into Assets or use **Tools → TreeGen → Open Studio** and **Import current tree**. Drag the imported model into the scene.
3. Select a Wind Zone and use **Tools → TreeGen → Bind Wind Zone**. The command creates a directional zone when none is selected. Bind one zone per scene. Adjust Main, Turbulence, Pulse Magnitude and Pulse Frequency. Spherical mode also uses Radius. Without a binding the Studio parameters drive the wind.
4. Use **Linear** colour space for the closest match to Three.js. Compare with the same sunlight, sky and exposure. The plugin keeps albedo in sRGB and vertex tint, normal and ORM data linear. It handles tint in Gamma projects as well. It leaves project lighting and colour space unchanged.

For Terrain, add the imported root model as a tree prototype and paint it with the tree brush. Use the same Wind Zone binding. The mesh LODs drive near and medium views. No separate Terrain billboard is generated.

The importer creates a GameObject asset with an LODGroup, submeshes as child renderers, instancing-enabled materials and optional CapsuleColliders. Built-in, URP and HDRP have separate foliage passes. They use custom leaf and branch motion driven by WindZone. TreeGen does not require SpeedTree. The shader uses UV channel 2 for packed wind weights and duplicates the last two components in channel 3 for HDRP.

An editor script can use `await TreeGen.TreeGenStudio.Call("treegen_edit", "{\"height\":9.3}")`. The result is a byte array. Decode JSON replies as UTF-8.

## Unreal

1. Copy `plugins/unreal/TreeGen` to `<Project>/Plugins/TreeGen` and rebuild the C++ Editor target. Enable **TreeGen Studio** in Plugins. A prebuilt Win64 editor plugin must match the editor build. For other builds, compile the source.
2. Import the file through the Content Browser or use **Tools → Open TreeGen Studio** and **Import from TreeGen Studio**. Save the mesh, materials, textures and shared material parameter collection. Keep the collection at `/Game/TreeGen/MPC_TreeGen`.
3. Place a **Wind Directional Source**. The world subsystem combines active directional sources and the strongest point source, using source speed, strength, gust range and point radius. With an active source, speed zero gives calm. TreeGen materials use World Position Offset for sway and flutter. When painting foliage or using instances, keep WPO evaluation enabled where motion is needed.
4. For Nanite, use **Export → Unreal Nanite** then import the file, or use **Tools → Import Nanite from TreeGen Studio**. Unreal builds the cluster data and saves the native `.uasset` with its material dependencies. Check **Enable Nanite Support** in the Static Mesh Editor and inspect the Nanite visualization in a supported project. The automated render used DX12 and SM6.

The regular importer retains the generated LODs. Nanite receives one unsimplified source mesh, explicit tangents and foliage area preservation. It keeps a full triangle fallback to avoid degenerate tangent frames on thin cards. That increases storage and fallback rendering cost. Foliage is masked and two-sided. Wind displacement is bounded to 65 cm. The import produces a Static Mesh. Skeletal tree animation and Nanite Assemblies are outside this workflow.

Editor utilities can call the Blueprint functions on `UTreeGenStudio`. Use `CallStudio` for JSON methods and the two import functions for binary results. Bridge imports keep their source in the project’s Saved directory. Keep a separate source copy for long-term storage.

## Godot

Copy `plugins/godot/addons/treegen` to `res://addons/treegen` and enable **TreeGen Studio** in Project Settings → Plugins. Add a `.treegen` file or use **Project → Tools → Open TreeGen Studio** and **Import from TreeGen Studio**. Instantiate the imported PackedScene. The root selects a mesh level using camera projection, including orthographic views. It has a StaticBody3D with capsule shapes when requested.

Assign one **Area3D** to the root’s **Wind Area**. The driver reads the area’s wind source path, forward direction, force magnitude and distance attenuation. The assignment is explicit. It does not use overlap detection to switch areas. With no area, the shader uses the Studio direction and strength. Wind weights are stored in CUSTOM0. Editor scripts can add an instance of `preload("res://addons/treegen/bridge.gd").new()` to the scene tree and use `await bridge.call_studio("treegen_state")`.

## Blender

Install `plugins/blender/treegen.py` from disk as an add-on. Use **File → Import → TreeGen** for `.treegen` or `.ptt`, or **3D View → Sidebar → TreeGen** for the live connection. The editable meshes keep normals, UVs, linear vertex tint, packed textures and the recipe. Lower levels start hidden. Engine files retain a **Tree wind** point attribute for authoring. Blender receives a static scene.

```sh
blender -b --factory-startup --python-exit-code 1 --python plugins/blender/treegen.py -- Oak.treegen Oak.blend
```

From Blender Python use `import treegen`, `treegen.call_studio("treegen_edit", height=9.3)` and `treegen.grow(treegen.call_studio("treegen_pack"))`.

### Earlier BlenderCLI and SmartImposter work

The earlier Blender add-on launched a bundled Node generator and decoded PTT1. The renderer reads that stream through the last byte. Retain the original per-part positions, normals, colour, UVs, indices, then three RGBA maps in the order albedo, tangent normal, ORM. The top-level PTT1 header contains the recipe, profile, parts and stats. Its body is zlib compressed. Wind and additional LODs live in the separate TGE1 format.

The kit includes a compatible generator in `dist/blender`. To rebuild it from source use `npm run build:blender`. In a copy of the earlier `procthreetree` add-on, place the new `generator.cjs`, `species.json` and `NOTICE.txt` next to the existing `__init__.py`, retaining any existing attribution. The generator accepts a recipe or the header of an older pack. Write to a fresh destination.

```sh
node dist/blender/generator.cjs new-oak.ptt old-oak.ptt
node dist/blender/generator.cjs new-tree.ptt recipe.json
```

For an existing SmartImposter workflow, use two-sided foliage, a 0.43 alpha cutoff, linear vertex tint and the renderer’s transmission model. Regenerate packs from the same recipes and rebuild cached impostors when the source bytes change. Keep the old packs if their precise geometry matters.

## Local calls

Use `http://127.0.0.1:47831/<editor>/call` with editor set to `unity`, `unreal`, `godot` or `blender`. A desktop client can send the following request.

```sh
curl -H "X-TreeGen: 1" -H "Content-Type: application/json" -d '{"name":"treegen_state","args":{}}' http://127.0.0.1:47831/unity/call
```

`treegen_list` returns the Studio tool schemas. `treegen_edit`, `treegen_lod` and `treegen_wind` edit the open model. `treegen_pack` and `treegen_nanite` return binary data. `treegen_export` focuses a browser download for confirmation. It accepts `objFile` for the single file and `obj` for the material ZIP.

The server listens on loopback, rejects cross-origin web calls and accepts one pending call per editor. It has no login. Other local processes can send supported calls while the bridge runs. It never accepts arbitrary scripts or destination paths. Only run it on a trusted computer.

## Verification from a checkout

Run `npm test`, `npm run build`, `npm run test:exports` and `npm run test:bridge`. Set `CHROME` to a Chromium executable. The bridge test uses port 47831 and saves Studio downloads to `dist/check`. It uses [Natural growth](../guides/shape.md#adjust-the-trunk-and-mesh) and compares the exported meshes with their own header.

`npm run fixture` writes a separate English Oak to `dist/fixtures`. This reference uses **Legacy scaling** to match the existing native test scenes and screenshots. At 128 px texture resolution it has 11,496 / 6,166 / 3,700 triangles, 22 capsules and a 216,384-triangle full source. With **Natural growth** the same 9.3 m oak has 10,952 / 5,904 / 3,572 triangles, 22 capsules and a 207,860-triangle full source. The engine pack tests check both versions.

- For native bridge checks, run `node test/bridge.js --serve` in a second terminal. It holds four test tabs open. Close any other bridge first.
- For Blender, run the background conversion above on `dist/check/Oak.treegen`, writing `dist/check/Oak.blend`. Run `test/engines/blender/formats.py` and `verify.py` with the same Blender flags followed by `-- dist/check`. Add `--bridge` to the verification script for the live check.
- For Unity, use a disposable project with the package installed. Copy the fixture files to Assets and the Unity test scripts to Assets/Editor. Use `-batchmode -quit -projectPath <project> -executeMethod TreeGenSmoke.Run` with graphics enabled. Add `-treegenBridge` for live calls. For SRP checks install the matching pipeline package, select Linear and define `TREEGEN_URP` or `TREEGEN_HDRP`. Use the corresponding `TreeGenURP.Setup` or `TreeGenHDRP.Setup` once in a fresh test project before the smoke test. With the Terrain module installed, define `TREEGEN_TERRAIN` to check wind on two terrain instances.
- For Godot, copy `test/engines/godot` into a disposable directory with the add-on and Oak.treegen. Run `godot --headless --editor --import` there, then `godot --script test.gd --rendering-method forward_plus`. Add `-- --bridge` for live calls.
- For Unreal, copy `test/engines/unreal` into a disposable project, add the plugin under Plugins, and put both fixture `.treegen` files beside TreeCheck.uproject. Build TreeCheckEditor. Run `UnrealEditor-Cmd TreeCheck.uproject -unattended -RenderOffscreen -d3d12 -TreeGenSaveSample -ExecCmds="Automation RunTests TreeGen.Import" -TestExit="Automation Test Queue Empty"` with an absolute project path. Run `TreeGen.Render` in a second process to check the saved asset and active Nanite proxy on a single mesh and two hierarchical instances. Run `TreeGen.Bridge` with the test server for live import.
- `npm run release:pack` builds the portable engines kit and checks the ZIP contents after a Studio build.

Tested on Windows with Unity 6000.6.7f1 (Built-in Gamma and Linear, URP and HDRP 17.6), Unreal 5.9, Godot 4.8 Forward+ and Blender 5.2.1. Lighting, tone mapping, baked GI, texture filtering and transparency vary by renderer. The tests exercise editor workflows and rendered motion. They do not cover every platform, project setting, render pass or packaged game.
