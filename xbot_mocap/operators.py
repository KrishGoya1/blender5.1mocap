import bpy
import os
import sys
import threading
from mathutils import Vector
from .constants import DEFAULT_MAPPINGS, TIMER_INTERVAL
from . import core

# ─────────────────────────────────────────────
#  Blender timer  (main thread, ~60 Hz)
# ─────────────────────────────────────────────
def mocap_timer():
    if not core._running:
        return None  # returning None unregisters the timer

    with core._lock:
        raw = core._raw.copy() if core._raw is not None else None

    if raw is None:
        return TIMER_INTERVAL

    alpha = bpy.context.scene.xbot_smoothing
    if core._smoothed is None or core._smoothed.shape != raw.shape:
        core._smoothed = raw.copy()
    else:
        core._smoothed = alpha * core._smoothed + (1.0 - alpha) * raw

    scene = bpy.context.scene
    arm_obj = scene.xbot_target_armature
    if arm_obj is None or arm_obj.type != 'ARMATURE':
        return TIMER_INTERVAL

    pb = arm_obj.pose.bones
    for item in scene.xbot_mappings:
        bname = item.bone_name
        if not bname or bname not in pb:
            continue
        d = core.direction(core._smoothed, int(item.root_lm), int(item.tip_lm))
        if d is not None:
            core.align_bone(arm_obj, pb[bname], d)

    if scene.xbot_move_root:
        hip = (core.lm_to_vec(core._smoothed, 23) + core.lm_to_vec(core._smoothed, 24)) * 0.5
        h = arm_obj.dimensions.z
        s = h / 1.75 if h > 0.1 else 1.0
        arm_obj.location = Vector((hip.x * s, hip.y * s, max(0.0, hip.z * s + 0.9 * s)))

    for area in bpy.context.screen.areas:
        if area.type == 'VIEW_3D':
            area.tag_redraw()

    return TIMER_INTERVAL

# ─────────────────────────────────────────────
#  Operators
# ─────────────────────────────────────────────
class XMOCAP_OT_InstallDeps(bpy.types.Operator):
    """Install mediapipe + opencv-python compatible with NumPy 2.x"""
    bl_idname = "xmocap.install_deps"
    bl_label  = "Install Dependencies"

    def execute(self, context):
        import subprocess
        self.report({'INFO'}, "Clearing old packages...")
        try:
            subprocess.call([sys.executable, "-m", "pip", "uninstall", "-y", "mediapipe"])
        except Exception:
            pass

        self.report({'INFO'}, "Installing stable version (may take 1-2 min)...")
        try:
            subprocess.check_call(
                [sys.executable, "-m", "pip", "install",
                 "--user", "--force-reinstall", "--no-cache-dir",
                 "mediapipe", "opencv-python"],
                timeout=300,
            )
            import site as _s
            usp = _s.getusersitepackages()
            if isinstance(usp, str) and usp not in sys.path:
                sys.path.insert(0, usp)
            core._deps_cache = None
            self.report({'INFO'}, "✓ Done — please restart Blender.")
        except Exception as e:
            self.report({'ERROR'}, str(e))
        return {'FINISHED'}

class XMOCAP_OT_ImportXBot(bpy.types.Operator):
    """Import X Bot.fbx and auto-scale to ~1.75 m"""
    bl_idname = "xmocap.import_xbot"
    bl_label  = "Import X Bot"

    def execute(self, context):
        path = bpy.path.abspath(context.scene.xbot_fbx_path)
        if not os.path.isfile(path):
            self.report({'ERROR'}, f"Not found: {path}")
            return {'CANCELLED'}

        bpy.ops.object.select_all(action='DESELECT')
        before = set(bpy.data.objects.keys())
        bpy.ops.import_scene.fbx(filepath=path)
        new_objs = [o for o in bpy.data.objects if o.name not in before]

        arm_obj = next((o for o in new_objs if o.type == 'ARMATURE'), None)
        if arm_obj is None:
            self.report({'WARNING'}, "No armature found in FBX.")
            return {'FINISHED'}

        TARGET_H = 1.75
        h = arm_obj.dimensions.z
        if h > 1e-4:
            s = TARGET_H / h
            for o in new_objs:
                o.scale = (o.scale[0] * s, o.scale[1] * s, o.scale[2] * s)
            bpy.ops.object.select_all(action='DESELECT')
            for o in new_objs:
                o.select_set(True)
            bpy.context.view_layer.objects.active = arm_obj
            bpy.ops.object.transform_apply(scale=True)

        context.scene.xbot_target_armature = arm_obj
        self.report({'INFO'}, f"Imported '{arm_obj.name}' at {TARGET_H} m.")
        return {'FINISHED'}

class XMOCAP_OT_LoadDefaults(bpy.types.Operator):
    """Load the default bone→landmark mappings"""
    bl_idname = "xmocap.load_defaults"
    bl_label  = "Load Defaults"

    def execute(self, context):
        scene = context.scene
        scene.xbot_mappings.clear()
        for bone, root, tip in DEFAULT_MAPPINGS:
            item = scene.xbot_mappings.add()
            item.bone_name = bone
            item.root_lm   = str(root)
            item.tip_lm    = str(tip)
        self.report({'INFO'}, f"Loaded {len(DEFAULT_MAPPINGS)} default mappings.")
        return {'FINISHED'}

class XMOCAP_OT_AddMapping(bpy.types.Operator):
    """Add a blank mapping row"""
    bl_idname = "xmocap.add_mapping"
    bl_label  = "Add"

    def execute(self, context):
        context.scene.xbot_mappings.add()
        return {'FINISHED'}

class XMOCAP_OT_RemoveMapping(bpy.types.Operator):
    """Remove the selected mapping row"""
    bl_idname = "xmocap.remove_mapping"
    bl_label  = "Remove"

    def execute(self, context):
        sc = context.scene
        idx = sc.xbot_mapping_idx
        if 0 <= idx < len(sc.xbot_mappings):
            sc.xbot_mappings.remove(idx)
            sc.xbot_mapping_idx = max(0, idx - 1)
        return {'FINISHED'}

class XMOCAP_OT_BoneFromActive(bpy.types.Operator):
    """Copy the active pose-bone name into the selected mapping row"""
    bl_idname = "xmocap.bone_from_active"
    bl_label  = "From Selected Bone"

    def execute(self, context):
        sc = context.scene
        arm = context.active_object
        if arm is None or arm.type != 'ARMATURE':
            self.report({'WARNING'}, "Select an armature in Pose Mode first.")
            return {'CANCELLED'}
        active_bone = arm.data.bones.active
        if active_bone is None:
            self.report({'WARNING'}, "No active bone.")
            return {'CANCELLED'}
        idx = sc.xbot_mapping_idx
        if 0 <= idx < len(sc.xbot_mappings):
            sc.xbot_mappings[idx].bone_name = active_bone.name
        return {'FINISHED'}

class XMOCAP_OT_Start(bpy.types.Operator):
    """Start the webcam capture and MediaPipe pose tracking"""
    bl_idname = "xmocap.start"
    bl_label  = "Start MoCap"

    def execute(self, context):
        if not core.deps_ok(force_recheck=True):
            self.report({'ERROR'}, "mediapipe / cv2 missing or import failed. Check Window > Toggle System Console for errors.")
            return {'CANCELLED'}

        if core._running:
            self.report({'WARNING'}, "Already running.")
            return {'CANCELLED'}

        core._running = True
        core._smoothed = None
        cam_idx = context.scene.xbot_camera_idx
        core._thread = threading.Thread(target=core._capture_loop, args=(cam_idx,), daemon=True)
        core._thread.start()

        bpy.app.timers.register(mocap_timer, first_interval=TIMER_INTERVAL, persistent=True)
        self.report({'INFO'}, "MoCap started.")
        return {'FINISHED'}

class XMOCAP_OT_Stop(bpy.types.Operator):
    """Stop webcam capture"""
    bl_idname = "xmocap.stop"
    bl_label  = "Stop MoCap"

    def execute(self, context):
        core._running = False
        self.report({'INFO'}, "MoCap stopped.")
        return {'FINISHED'}

classes = [
    XMOCAP_OT_InstallDeps,
    XMOCAP_OT_ImportXBot,
    XMOCAP_OT_LoadDefaults,
    XMOCAP_OT_AddMapping,
    XMOCAP_OT_RemoveMapping,
    XMOCAP_OT_BoneFromActive,
    XMOCAP_OT_Start,
    XMOCAP_OT_Stop,
]

def register_operators():
    for cls in classes:
        bpy.utils.register_class(cls)

def unregister_operators():
    if bpy.app.timers.is_registered(mocap_timer):
        bpy.app.timers.unregister(mocap_timer)
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
