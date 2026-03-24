import bpy
from .constants import LANDMARK_ENUM

class XBotMappingItem(bpy.types.PropertyGroup):
    bone_name: bpy.props.StringProperty(name="Bone", default="")
    root_lm:   bpy.props.EnumProperty(name="Root", items=LANDMARK_ENUM, default="11")
    tip_lm:    bpy.props.EnumProperty(name="Tip",  items=LANDMARK_ENUM, default="13")

def _default_fbx_path():
    import os
    here = os.path.dirname(os.path.abspath(__file__))
    # The default FBX file should be in the directory *above* this addon folder if we keep it outside, 
    # but let's assume it's in the same parent directory.
    return os.path.join(os.path.dirname(here), "X Bot.fbx")

def register_properties():
    S = bpy.types.Scene
    S.xbot_mappings        = bpy.props.CollectionProperty(type=XBotMappingItem)
    S.xbot_mapping_idx     = bpy.props.IntProperty(default=0)
    S.xbot_target_armature = bpy.props.PointerProperty(
        type=bpy.types.Object,
        name="Target Armature",
        poll=lambda self, obj: obj.type == 'ARMATURE',
    )
    S.xbot_fbx_path = bpy.props.StringProperty(
        name="FBX Path",
        subtype='FILE_PATH',
        default=_default_fbx_path(),
    )
    S.xbot_camera_idx = bpy.props.IntProperty(
        name="Camera Index", default=0, min=0, max=8
    )
    S.xbot_smoothing = bpy.props.FloatProperty(
        name="Smoothing", default=0.6, min=0.0, max=0.99,
        description="Exponential smoothing factor (0=none, 0.99=maximum)"
    )
    S.xbot_move_root = bpy.props.BoolProperty(
        name="Move Hips to Body", default=False,
        description="Translate the armature to follow the MediaPipe hip position"
    )

def unregister_properties():
    S = bpy.types.Scene
    for attr in [
        "xbot_mappings", "xbot_mapping_idx", "xbot_target_armature",
        "xbot_fbx_path", "xbot_camera_idx", "xbot_smoothing", "xbot_move_root",
    ]:
        if hasattr(S, attr):
            delattr(S, attr)
