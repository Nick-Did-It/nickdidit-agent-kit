# Blender in plain words

By Nick (nickdidit).

Describe the visual, motion, camera, light, or sound result you want in everyday words, then hand your agent the exact Blender operator, node, or property name from the middle and right columns.

Checked against Blender 5.4 Alpha (with Blender 4.5 LTS notes where names differ). Starting values are baselines to test on your scene.

Sections: [1 Sound](#1-sound-drives-the-picture) · [2 Faces](#2-faces-and-shapes) · [3 Motion](#3-motion-and-timing) · [4 Camera](#4-camera) · [5 Light](#5-light) · [6 Surfaces](#6-surfaces-and-looks) · [7 Render](#7-render-and-output) · [8 Phrases](#8-ready-to-paste-phrases) · [9 Template](#9-audio-reactive-product-loop-template) · [10 Script notes](#10-script-notes-for-builders)

## 1. Sound drives the picture

Put a value on a curve, then bake audio into that curve. Anything with a keyframe dot next to it can follow music: scale, position, color, glow, focus, or a shape key.

| Plain words | Blender term | What to ask for |
|---|---|---|
| "Make it move to the music" | **Sound to Samples** (Graph Editor → Channel → Sound to Samples) | "Keyframe the property once, select its curve in the Graph Editor, then bake my audio into it with Sound to Samples." |
| "Only the kick" / "only the hats" | **Lowest Frequency / Highest Frequency** on Sound to Samples | "Bake only the low band for the kick (roughly 30 to 120 Hz) and only the top band for hats." Better: "Bake from the kick stem, not the full mix." |
| "Snappy" vs "smooth" reaction | **Attack Time / Release Time** (defaults 0.005 s and 0.2 s) | "Short attack and release so it snaps on each hit," or "longer release so it glows and fades out." |
| "Only react to the loud hits" | **Threshold**, or **Square** with **Square Threshold** | "Use Square so it is on or off, with the threshold set so only main hits trigger." |
| "Build up over the whole song" | **Accumulate** | "Turn on Accumulate so the value only climbs as the song plays." |
| "Count the hits" | **Square** + **Accumulate** together | "Make a hit counter from the kick stem: Square and Accumulate both on so it steps by one per hit." |
| "Switch on every hit, no fade" | Hit counter, or **Constant** interpolation on hand-set keys | "Make a hit counter from the kick stem, then switch to the next expression on each count." |
| "Let me tweak the baked motion" | **Samples to Keys** (same Channel menu) | "After baking, convert the samples to keys so I can edit them." |
| "One beat drives lots of things" | **Custom property + Drivers** | "Bake the kick onto a custom property called Kick on an Empty, then drive scale, glow, and focus from Kick with drivers." |
| "Make the reaction bigger or smaller" | **Driver expression** | "Use a driver expression like `kick * 3 + 1` so it never drops below full size." |
| "Bars or particles per frequency" | Geometry Nodes **Sample Sound Frequencies** node (5.x; not in 4.5 LTS) | "Build a spectrum: one bar per frequency band, heights from Sample Sound Frequencies." |
| "Hear the song while scrubbing" | **Sound strip** (VSE → Add → Sound), Playback → Sync → **Sync to Audio**, Playback → Audio → **Scrubbing** | "Add the track as a sound strip at frame 1, set Sync to Audio, and turn on Scrubbing." |
| "Make it 20 seconds" | Output → Frame Range → **End** = seconds × **Frame Rate** | "Set 24 fps and the end frame to 480." |
| "Cut on the downbeats" | **Markers** in the timeline | "Drop a marker on every bar so cuts line up." |

## 2. Faces and shapes

Blend shapes are called shape keys in Blender. Each one is a saved deformation of the same mesh dialed from 0 to 1.

| Plain words | Blender term | What to ask for |
|---|---|---|
| "Blend shapes," "morph targets," "expressions" | **Shape Keys** (Object Data → Shape Keys) | "Add a Basis key, then one shape key per expression: Shout, Angry, Happy." |
| "The resting face" | **Basis** | "Keep the neutral face as the Basis." |
| "Push it past 100%" | Shape key **Range Min / Max** | "Set the shape key Max to 1.5 so the expression can push past 100%." |
| "Copy one side to the other" | **New Combined**, then **Flip** (Shape Key menu) | "Sculpt the left eyebrow, make a New Combined copy with only that key active, then Flip the copy for the right." Needs a symmetrical mesh. |
| "Mix two faces into a new one" | **New Combined** | "Make a new shape key from the current mix of Angry and Shout." |
| "New color with each face" | **Color Ramp** set to **Constant**, driven by the same value | "Put five colors in a Constant Color Ramp and drive its position from the expression index." |

## 3. Motion and timing

| Plain words | Blender term | What to ask for |
|---|---|---|
| "A pose at this moment" | **Keyframe** | "Keyframe location at frame 1 and frame 48." |
| "The curve view," "timing graph" | **Graph Editor** (curves), **Dope Sheet** (blocks of keys) | "Inspect the curves in the Graph Editor." |
| "Ease in and out" | **Bézier** interpolation, shaped by handles | "Bézier with smooth handles." |
| "Ease in and out, stronger" | **Cubic** to **Exponential** interpolation + Easing **Ease In and Out** | "Quintic with Ease In and Out." Easing has no effect on Bézier keys. |
| "Snap, no in-between" | **Constant** interpolation | "Constant interpolation so it jumps." |
| "Overshoot and settle," "boing" | **Back**, **Bounce**, **Elastic** interpolation | "Elastic on the scale pop with Ease Out so it settles." |
| "Wobble," "handheld shake" | **Noise** F-Curve modifier (Strength, Scale) | "Add a Noise modifier to camera rotation with small Strength and large Scale." |
| "Loop it forever" | **Cycles** modifier, or Channel → Extrapolation → **Make Cyclic** | "Make the spin cyclic." |
| "Steppy, like stop-motion" | **Stepped Interpolation** modifier | "Step it on twos (Step Size 2)." |
| "Follow this line" | **Follow Path** constraint | "Put the camera on a curve with Follow Path." |
| "Always look at it" | **Track To** or **Damped Track** constraint | "Camera Track To the head." |
| "Orbit around it" | Parent to an **Empty**, rotate the Empty | "Parent the camera to an Empty at the center and rotate the Empty 360 degrees." |

## 4. Camera

| Plain words | Blender term | What to ask for |
|---|---|---|
| "Blurry background" | **Depth of Field** (Camera → Depth of Field) | "Turn on Depth of Field." |
| "More blur" / "less blur" | **F-Stop** (lower = more blur) | "F-Stop 1.4 for shallow depth, 8 for mostly sharp." Depends on lens and scale. |
| "Focus on a specific point" | **Focus on Object** (an Empty) or **Focus Distance** | "Put an Empty at the target point and set it as Focus on Object." |
| "Rack focus," "pull focus" | Animate the focus Empty or Focus Distance | "Move the focus Empty between targets on the beats." |
| "Bokeh shape" | **Blades** (Depth of Field → Aperture) | "6 blades for hexagon bokeh." |
| "Zoom in" (lens changes) | **Focal Length** (mm) | "Animate focal length from 35 mm to 85 mm." |
| "Push in" (camera moves) | A **dolly**: keyframe camera location | "Dolly in while keeping the lens at 50 mm." |
| "Wide / normal / portrait" | Focal Length 24 / 50 / 85 mm | "85 mm portrait framing on the subject." |
| "Streaky fast motion" | **Motion Blur** (Render → Motion Blur, **Shutter**) | "Motion blur on, shutter 0.5." |
| "Vertical for Reels" | **Resolution** 1080 × 1920 | "Set 1080 by 1920." |

## 5. Light

| Plain words | Blender term | What to ask for |
|---|---|---|
| "Standard studio lighting" | **Three-point lighting**: key, fill, and rim using **Area** lights | "Three-point area lights: key 45 degrees front left, softer fill right, rim behind." |
| "Softer light" | Bigger light **Size** (Area) or **Radius** (Point/Spot) | "Increase key light size for softer shadow edges." |
| "Harder, crisp shadows" | Smaller Size, or **Sun** with small **Angle** | "Small sun angle for crisp shadows." |
| "Brighter" | Light **Power**, Sun **Strength**, or **Exposure** | "Raise exposure one stop" (whole scene) or "double the key power" (one light). |
| "Glowing edge around it" | **Rim light** | "Strong rim light from behind." |
| "Real-world reflections" | World → **Environment Texture** (HDRI) | "Light the scene with an HDRI." |
| "Foggy," "hazy beams" | **Volume Scatter** or **Principled Volume** | "Add light haze so the spotlight beam reads." |
| "Light from a real object in the room" | **Practical / motivated light** | "Motivate the key from the window or sign instead of a floating studio light." |
| "Window blinds, leaf shadows" | **Gobo / cookie** (texture on a Spot/Area shader or blocker card) | "Add a gobo texture on the key light so shadows break across the wall." |
| "Real bulb beam pattern" | **IES Texture** node into a Point/Spot light's Strength (Cycles) | "Drive the lamp with an IES profile so falloff matches a real fixture." |
| "Warm color bouncing off floor or wall" | **Indirect bounce / color bleeding** | "Add motivated ground bounce light under the brim without killing the dusk mood." |
| "Darker crevices and contact shadows" | **Ambient Occlusion** node | "Multiply subtle Ambient Occlusion into base color and roughness in creases." |

**Problem-specific realism clusters (pick one per visible defect; never dump a buzzword stack):**

- *Flat plastic product:* strip-light width + fine edge bevel + subtle roughness breakup (test one lever at a time).
- *Face lost under hat or brim:* motivated ground/wall bounce light + exposure check, keeping the scene mood intact.
- *Tiny detail muddying at phone size:* roughness variation across material groups + clean directional rim highlight.
- *Vague "make it realistic" references:* narrow the photo reference to the real environment first (e.g. `"winter coat Alaska"` instead of `"winter coat"`) before modeling or lighting.

## 6. Surfaces and looks

Most controls live on the **Principled BSDF** node.

| Plain words | Blender term | What to ask for |
|---|---|---|
| "More shiny" / "matte" | Lower / higher **Roughness** | "Roughness 0.1 for gloss, 0.8 for chalky matte." |
| "Metal" | **Metallic** = 1 | "Metallic 1, roughness 0.3 for brushed metal." |
| "Glowing" | **Emission Color** + **Emission Strength** | "Emission strength 5, warm amber." |
| "Glow that bleeds light" | Compositor **Glare** node, Type **Bloom** or **Fog Glow** | "Add a Glare node set to Bloom in the compositor." |
| "Glass" | **Transmission Weight** = 1, low Roughness, **IOR** ~1.5 | "Clear glass: transmission 1, roughness 0." |
| "See-through," "fade out" | **Alpha** | "Animate alpha from 1 to 0." |
| "Candy coat," "car paint" | **Coat Weight** | "Add a clear coat." |
| "Velvet," "fuzzy fabric" | **Sheen Weight** | "Add sheen for velvet." |
| "Skin," "wax," "gummy" | **Subsurface Weight** | "Add subsurface scattering so light passes through thin edges." |
| "Soap bubble," "oil rainbow" | **Thin Film Thickness** (above 0) | "Thin film thickness for subtle iridescence." |
| "Bumpy surface" (shading) | **Bump** node or Normal Map | "Noise texture into a Bump node." |
| "Actually bumpy geometry" | **Displace** modifier | "Displace the mesh with a noise texture." |
| "Cartoon," "flat shaded" | **Shader to RGB** + Color Ramp (EEVEE only) | "Toon shading in three flat bands." |
| "Outlines" | **Line Art** (Grease Pencil → Object Line Art) | "Black Line Art outlines." |
| "Glow on the edges" | **Fresnel** or **Layer Weight** | "Fresnel rim glow on the material." |
| "Random color per piece" | **Random** (Object Info) for separate objects; **Random Per Island** (Geometry, Cycles only) | "Random color per piece from a palette. Split into separate objects if using EEVEE." |

## 7. Render and output

| Plain words | Blender term | What to ask for |
|---|---|---|
| "Quick preview" | **EEVEE**, low **Samples**, Resolution % 50 | "Fast EEVEE preview at 50% size before final render." |
| "Final, realistic" | **Cycles**, higher Samples, **Denoise** | "Final in Cycles with denoising." |
| "Grainy," "noisy" | More samples, **Denoise**, lower **Noise Threshold** | "Lower noise threshold and enable denoiser." |
| "Transparent background" | Render → Film → **Transparent** | "Film Transparent on, save PNG RGBA." |
| "Transparent video" | QuickTime **ProRes 4444** RGBA, or PNG sequence | "Export ProRes 4444 with alpha." |
| "Keep the shadow, lose the floor" | **Shadow Catcher** (Cycles; Object → Visibility) | "Make the floor a shadow catcher." |
| "More contrast," "punchier" | Color Management → View **AgX**, Look **AgX - Punchy** | "AgX with the Punchy look." |
| "Safer long render" | Image sequence (PNG or **OpenEXR**) | "Render frames to PNG first, then encode." |
| "Faster renders" | **Simplify**, **Persistent Data** (Cycles) | "Enable Persistent Data for the final sequence." |

## 8. Ready-to-paste phrases

- "Keep the `.blend` editable and save before rendering."
- "Quick EEVEE preview at 50% size, 5 seconds only. I will ask for the final render."
- "Bake the kick stem onto a custom property called Kick with Sound to Samples, then drive [scale / glow / focus] from it."
- "Short attack and release so it snaps on each hit."
- "Transparent background: Film Transparent on, PNG RGBA."
- "Three-point studio lighting with area lights, soft key, strong rim."
- "Depth of field on, F-Stop 1.8, focus on an Empty I can move."
- "Change one setting at a time and show a before and after still."
- "Render stills at frames 1, 120, and 240 before rendering the full clip."

## 9. Audio-reactive product loop template

Fill the `[brackets]` and paste to an agent:

> **Scene.** In Blender `[5.4]`, build a `[matte ceramic vessel / brushed metal bottle]` centered on a shadow-catcher floor, keeping the `.blend` editable.
>
> **Sound.** Set `[12]` seconds at `[24]` fps. Add `[track.wav]` as a sound strip at frame 1 with Sync to Audio. Bake `[kick.wav]` onto a custom property `Kick` on an Empty using Sound to Samples (`30–120 Hz`, short attack/release), then drive `[rim light power and a subtle scale pulse]` from `Kick`.
>
> **Camera and light.** `[50 mm]` lens orbiting 360 degrees via a parent Empty with Cycles extrapolation, Depth of Field on at F-Stop `[2.8]` focused on the hero object. Motivated strip key light, soft fill, and crisp rim light with `AgX - Punchy`.
>
> **Preview first.** Render stills at frames `1`, `144`, and `288` in EEVEE at 50% size before running a Cycles PNG sequence.

## 10. Script notes for builders

`sound_to_samples` needs a Graph Editor area, a selected curve, and one existing keyframe. Tested headless (`blender -b --factory-startup`) on Blender 5.4 Alpha (`wav` must be an absolute path):

```python
import bpy

def bake_sound(obj, prop, wav, **opts):
    """Bake audio onto a custom property. Hit counter: use_square=True, use_accumulate=True."""
    scene, wm = bpy.context.scene, bpy.context.window_manager
    obj[prop] = 0.0
    obj.keyframe_insert(f'["{prop}"]', frame=scene.frame_start)
    for o in scene.objects:
        o.select_set(o is obj)
    bpy.context.view_layer.objects.active = obj
    bag = obj.animation_data.action.layers[0].strips[0].channelbags[0]
    for c in bag.fcurves:
        c.select = c.data_path == f'["{prop}"]'
    area = wm.windows[0].screen.areas[0]
    old, area.type = area.type, 'GRAPH_EDITOR'
    region = next(r for r in area.regions if r.type == 'WINDOW')
    scene.frame_set(scene.frame_start)
    with bpy.context.temp_override(window=wm.windows[0], area=area, region=region):
        bpy.ops.graph.sound_to_samples(filepath=wav, **opts)
    area.type = old
    return next(c for c in bag.fcurves if c.data_path == f'["{prop}"]')
```

- Set the frame range before baking. Read values with `fcurve.evaluate(frame)`: baked samples are not editable keyframes until `Samples to Keys`.
- Print the counter's step frames and compare against audible hits. Hits closer together than `release` can merge into one; shorten `release` if counts drop.
- API differences across versions: engine name is `BLENDER_EEVEE` on 5.4 (`BLENDER_EEVEE_NEXT` on 4.5 LTS); Glare Type is an input socket on 5.4 (`node.inputs['Type'].default_value = 'Bloom'`); Blender 5.4 PNGs embed `iCCP`/`cICP` color chunks that image viewers apply and `ffmpeg` ignores, so verify final color from an `ffmpeg`-encoded frame.
