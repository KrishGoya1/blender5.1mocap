import bpy
from . import core

class XMOCAP_UL_Mappings(bpy.types.UIList):
    def draw_item(self, context, layout, data, item, icon,
                  active_data, active_propname, index):
        row = layout.row(align=True)
        row.prop(item, "bone_name", text="", emboss=True)
        row.label(text="→")
        row.prop(item, "root_lm", text="")
        row.label(text="→")
        row.prop(item, "tip_lm", text="")

class XMOCAP_PT_Panel(bpy.types.Panel):
    bl_label      = "X Bot MoCap"
    bl_idname     = "VIEW3D_PT_xbot_mocap"
    bl_space_type = 'VIEW_3D'
    bl_region_type= 'UI'
    bl_category   = "X Bot MoCap"

    def draw(self, context):
        layout = self.layout
        scene  = context.scene

        # ── Dependencies ──
        box = layout.box()
        box.label(text="1. Dependencies", icon='IMPORT')
        if core.deps_ok():
            box.label(text="mediapipe + opencv  ✓", icon='CHECKMARK')
        else:
            box.label(text="Not installed!", icon='ERROR')
            box.operator("xmocap.install_deps", icon='CONSOLE')

        # ── FBX / Armature ──
        box = layout.box()
        box.label(text="2. Character", icon='ARMATURE_DATA')
        box.prop(scene, "xbot_fbx_path", text="FBX")
        box.operator("xmocap.import_xbot", icon='MESH_MONKEY')
        box.prop(scene, "xbot_target_armature", text="Armature")

        # ── Mappings ──
        box = layout.box()
        box.label(text="3. Bone → Landmark Mappings", icon='BONE_DATA')

        row = box.row()
        row.operator("xmocap.load_defaults", icon='FILE_REFRESH')
        row.operator("xmocap.bone_from_active", icon='EYEDROPPER')

        box.template_list(
            "XMOCAP_UL_Mappings", "",
            scene, "xbot_mappings",
            scene, "xbot_mapping_idx",
            rows=6,
        )
        row = box.row(align=True)
        row.operator("xmocap.add_mapping",    icon='ADD',    text="Add")
        row.operator("xmocap.remove_mapping", icon='REMOVE', text="Remove")

        # ── Settings ──
        box = layout.box()
        box.label(text="4. Settings", icon='PREFERENCES')
        box.prop(scene, "xbot_camera_idx",  text="Camera Index")
        box.prop(scene, "xbot_smoothing",   text="Smoothing")
        box.prop(scene, "xbot_move_root",   text="Move Hips to Body")

        # ── Start / Stop ──
        box = layout.box()
        box.label(text="5. Capture", icon='PLAY')

        with core._lock:
            status = core._status

        if core._running:
            box.label(text=f"● {status}", icon='REC')
            box.operator("xmocap.stop", icon='SNAP_FACE')
        else:
            box.label(text=f"◌ {status}", icon='RADIOBUT_OFF')
            box.operator("xmocap.start", icon='PLAY')

classes = [
    XMOCAP_UL_Mappings,
    XMOCAP_PT_Panel,
]

def register_ui():
    for cls in classes:
        bpy.utils.register_class(cls)

def unregister_ui():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
