import bpy
from bpy.props import FloatProperty

def register():
    bpy.types.Scene.hand_tracker_smoothness = FloatProperty(
        name="Hand Smoothing Factor",
        default=0.68,
        min=0.0,
        max=1.0,
        step=5,
        precision=2
    )

    bpy.types.Scene.head_tracker_smoothness = FloatProperty(
        name="Head Smoothing Factor",
        default=0.68,
        min=0.0,
        max=1.0,
        step=5,
        precision=2
    )

    bpy.types.Scene.torso_tracker_smoothness = FloatProperty(
        name="Torso Smoothing Factor",
        default=0.68,
        min=0.0,
        max=1.0,
        step=5,
        precision=2
    )

def unregister():
    del bpy.types.Scene.hand_tracker_smoothness
    del bpy.types.Scene.head_tracker_smoothness
    del bpy.types.Scene.torso_tracker_smoothness
