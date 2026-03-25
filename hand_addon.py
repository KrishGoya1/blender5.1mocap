# hand_tracker_addon.py
# Real-time Hand Tracking Add-on for Blender
# Automatically generates an armature with bones positioned at incoming MediaPipe landmarks

bl_info = {
    "name": "Real-time Hand Tracker (Webcam → Blender)",
    "author": "Antigravity",
    "version": (1, 0, 0),
    "blender": (4, 0, 0),
    "location": "3D Viewport → Sidebar (N) → Hand Tracker",
    "description": "Live webcam hand tracking using mapped 3D coords.",
    "category": "Animation",
}

import bpy
import socket
import json
import math
from bpy.props import FloatProperty

# ====================== GLOBALS ======================
sock = None
timer = None

# MediaPipe Hand Landmark names
BONE_NAMES = [
    "WRIST",
    "THUMB_CMC", "THUMB_MCP", "THUMB_IP", "THUMB_TIP",
    "INDEX_FINGER_MCP", "INDEX_FINGER_PIP", "INDEX_FINGER_DIP", "INDEX_FINGER_TIP",
    "MIDDLE_FINGER_MCP", "MIDDLE_FINGER_PIP", "MIDDLE_FINGER_DIP", "MIDDLE_FINGER_TIP",
    "RING_FINGER_MCP", "RING_FINGER_PIP", "RING_FINGER_DIP", "RING_FINGER_TIP",
    "PINKY_MCP", "PINKY_PIP", "PINKY_DIP", "PINKY_TIP"
]

# Hand connections (MediaPipe topology)
HAND_CONNECTIONS = [
    (0,1), (1,2), (2,3), (3,4),          # Thumb
    (0,5), (5,6), (6,7), (7,8),          # Index
    (5,9), (9,10), (10,11), (11,12),     # Middle
    (9,13), (13,14), (14,15), (15,16),   # Ring
    (13,17), (0,17), (17,18), (18,19), (19,20) # Pinky & Palm
]

def create_hand_setup():
    """Creates a correct rigid FK armature where bones maintain actual length"""
    if "HandTracker" in bpy.data.objects:
        return bpy.data.objects["HandTracker"]

    arm_data = bpy.data.armatures.new("HandArmature")
    arm_data.display_type = 'OCTAHEDRAL'
    
    arm_obj = bpy.data.objects.new("HandTracker", arm_data)
    bpy.context.collection.objects.link(arm_obj)
    bpy.context.view_layer.objects.active = arm_obj
    arm_obj.location = (0, 0, 1.0)

    bpy.ops.object.mode_set(mode='EDIT')
    
    # 1. Create the 21 invisible tracking root points
    for name in BONE_NAMES:
        b = arm_data.edit_bones.new(name + "_root")
        b.head = (0, 0, 0)
        b.tail = (0, 0, 0.01)
        b.hide = True
        
    # 2. Build explicit finger chains with realistic fixed lengths
    chains = {
        "Thumb": {'nodes': [0, 1, 2, 3, 4], 'lengths': [0.06, 0.05, 0.04, 0.03]},
        "Index": {'nodes': [0, 5, 6, 7, 8], 'lengths': [0.12, 0.06, 0.04, 0.03]},
        "Middle": {'nodes': [0, 9, 10, 11, 12], 'lengths': [0.12, 0.07, 0.045, 0.035]},
        "Ring": {'nodes': [0, 13, 14, 15, 16], 'lengths': [0.11, 0.06, 0.04, 0.03]},
        "Pinky": {'nodes': [0, 17, 18, 19, 20], 'lengths': [0.10, 0.045, 0.03, 0.025]}
    }

    wrist_edit = arm_data.edit_bones.new("Wrist_Base")
    wrist_edit.head = (0, 0, 0)
    wrist_edit.tail = (0, 0.05, 0)
    
    vis_bones_data = [] # (bone_name, target_root)

    for finger, data in chains.items():
        nodes = data['nodes']
        lengths = data['lengths']
        parent_bone = wrist_edit
        
        for i in range(4):
            b_name = f"{finger}_{i}"
            b = arm_data.edit_bones.new(b_name)
            
            # Start at parent's tail
            start_pos = (parent_bone.tail[0], parent_bone.tail[1], parent_bone.tail[2]) if parent_bone != wrist_edit else (wrist_edit.head[0], wrist_edit.head[1], wrist_edit.head[2])
            b.head = start_pos
            b.tail = (start_pos[0], start_pos[1] + lengths[i], start_pos[2])
            
            if parent_bone != wrist_edit:
                b.parent = parent_bone
                b.use_connect = True
            else:
                b.parent = wrist_edit
                b.use_connect = False
                
            parent_bone = b
            vis_bones_data.append((b_name, BONE_NAMES[nodes[i+1]] + "_root"))

    bpy.ops.object.mode_set(mode='OBJECT')

    # 3. Add dynamic Rotation Constraints in Pose Mode
    bpy.ops.object.mode_set(mode='POSE')
    
    p_wrist = arm_obj.pose.bones.get("Wrist_Base")
    cl = p_wrist.constraints.new('COPY_LOCATION')
    cl.target = arm_obj
    cl.subtarget = BONE_NAMES[0] + "_root"
    
    for vis_bone, target_root in vis_bones_data:
        pbone = arm_obj.pose.bones.get(vis_bone)
        if pbone:
            dt = pbone.constraints.new('DAMPED_TRACK')
            dt.target = arm_obj
            dt.subtarget = target_root
            
    bpy.ops.object.mode_set(mode='OBJECT')
    
    if "HandMeshObj" in bpy.data.objects:
        bpy.data.objects.remove(bpy.data.objects["HandMeshObj"], do_unlink=True)
        
    print("✅ Hand armature rebuilt using rigid anatomical FK bones!")
    return arm_obj


class HandTrackerOperator(bpy.types.Operator):
    bl_idname = "wm.hand_tracker_modal"
    bl_label = "Start Live Hand Tracking"
    bl_options = {'REGISTER', 'UNDO'}

    def modal(self, context, event):
        global sock
        smooth = context.scene.hand_tracker_smoothness

        if event.type == 'TIMER' and sock:
            try:
                data, _ = sock.recvfrom(8192)
                if data:
                    hand_data = json.loads(data.decode('utf-8'))
                    arm_obj = bpy.data.objects.get("HandTracker")
                    
                    if arm_obj and arm_obj.type == 'ARMATURE':
                        landmarks = hand_data["landmarks"]
                        
                        # Scale factor back to a balanced viewport size (life-sized 1.0m box limit)
                        SCALE = 1.0
                        
                        if not hasattr(self, "last_pos_dict"):
                            self.last_pos_dict = {}

                        for idx, bone_name in enumerate(BONE_NAMES):
                            # Important: Update the root tracking bones, not the display bones
                            pose_bone = arm_obj.pose.bones.get(bone_name + "_root")
                            if pose_bone and idx < len(landmarks):
                                lm = landmarks[idx]
                                
                                target_pos = [
                                    (lm[0] - 0.5) * SCALE,
                                    -lm[1] * SCALE,
                                    -(lm[2] - 0.5) * SCALE
                                ]

                                if bone_name not in self.last_pos_dict:
                                    self.last_pos_dict[bone_name] = target_pos[:]
                                    
                                self.last_pos_dict[bone_name] = [
                                    smooth * target_pos[i] + (1 - smooth) * self.last_pos_dict[bone_name][i]
                                    for i in range(3)
                                ]
                                
                                pose_bone.location = self.last_pos_dict[bone_name]

            except socket.error as e:
                pass # Socket non-blocking exception, ignoring

        if event.type in {'ESC', 'RIGHTMOUSE'}:
            self.cancel(context)
            return {'CANCELLED'}

        return {'PASS_THROUGH'}

    def execute(self, context):
        global sock, timer

        # Socket force close
        if sock:
            try:
                sock.close()
            except:
                pass
            sock = None

        create_hand_setup()

        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.bind(("127.0.0.1", 5006))
            sock.setblocking(False)
        except OSError as e:
            self.report({'ERROR'}, f"Socket error: {e}. Close Blender and reopen, or check hands.py port.")
            return {'CANCELLED'}

        self.last_pos_dict = {}

        context.window_manager.modal_handler_add(self)
        timer = context.window_manager.event_timer_add(0.01, window=context.window)

        print("🚀 Real-time hand tracking STARTED (port 5006)!")
        return {'RUNNING_MODAL'}

    def cancel(self, context):
        global sock, timer
        if timer:
            context.window_manager.event_timer_remove(timer)
            timer = None
        if sock:
            try:
                sock.close()
            except:
                pass
            sock = None
        print("⏹️ Hand tracking STOPPED.")


class HandTrackerPanel(bpy.types.Panel):
    bl_label = "Real-time Hand Tracker"
    bl_idname = "PT_hand_tracker"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Hand Tracker"

    def draw(self, context):
        layout = self.layout
        layout.prop(context.scene, "hand_tracker_smoothness", text="Smoothing")
        layout.label(text="0.0 = raw • 1.0 = super smooth")
        layout.separator()
        layout.operator("wm.hand_tracker_modal", text="▶ Start Tracking (Hands)", icon='PLAY')
        layout.operator("wm.hand_tracker_stop", text="⏹ Stop Tracking", icon='PAUSE')


class HandTrackerStopOperator(bpy.types.Operator):
    bl_idname = "wm.hand_tracker_stop"
    bl_label = "Stop Hand Tracking"

    def execute(self, context):
        bpy.ops.wm.hand_tracker_modal('INVOKE_DEFAULT')
        return {'FINISHED'}


# ====================== REGISTER ======================
def register():
    bpy.utils.register_class(HandTrackerOperator)
    bpy.utils.register_class(HandTrackerStopOperator)
    bpy.utils.register_class(HandTrackerPanel)
    bpy.types.Scene.hand_tracker_smoothness = FloatProperty(
        name="Smoothing Factor",
        default=0.68,
        min=0.0,
        max=1.0,
        step=5,
        precision=2
    )


def unregister():
    bpy.utils.unregister_class(HandTrackerOperator)
    bpy.utils.unregister_class(HandTrackerStopOperator)
    bpy.utils.unregister_class(HandTrackerPanel)
    del bpy.types.Scene.hand_tracker_smoothness
    global sock
    if sock:
        try:
            sock.close()
        except:
            pass
        sock = None


if __name__ == "__main__":
    register()
