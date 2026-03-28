import bpy

class MocapTrackerPanel(bpy.types.Panel):
    bl_label = "Real-time MoCap Tracker"
    bl_idname = "PT_mocap_tracker"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "MoCap Tracker"

    def draw(self, context):
        layout = self.layout
        
        # Hand Tracker Section
        box = layout.box()
        box.label(text="Hand Tracking", icon='VIEW_PAN')
        box.prop(context.scene, "hand_tracker_smoothness", text="Smoothing")
        row = box.row(align=True)
        row.operator("wm.hand_tracker_modal", text="▶ Start", icon='PLAY')
        row.operator("wm.hand_tracker_stop", text="⏹ Stop", icon='PAUSE')
        
        # Head Tracker Section
        box = layout.box()
        box.label(text="Head Tracking", icon='USER')
        box.prop(context.scene, "head_tracker_smoothness", text="Smoothing")
        row = box.row(align=True)
        row.operator("wm.head_tracker_modal", text="▶ Start", icon='PLAY')
        row.operator("wm.head_tracker_stop", text="⏹ Stop", icon='PAUSE')
        
        # Torso Tracker Section
        box = layout.box()
        box.label(text="Torso Tracking", icon='CON_ARMATURE')
        box.prop(context.scene, "torso_tracker_smoothness", text="Smoothing")
        row = box.row(align=True)
        row.operator("wm.torso_tracker_modal", text="▶ Start", icon='PLAY')
        row.operator("wm.torso_tracker_stop", text="⏹ Stop", icon='PAUSE')
        
        layout.label(text="Smoothing: 0.0 = raw • 1.0 = smooth")

def register():
    bpy.utils.register_class(MocapTrackerPanel)

def unregister():
    bpy.utils.unregister_class(MocapTrackerPanel)
