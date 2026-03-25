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

def create_hand_setup(handedness):
    """Creates an armature using standard standard bone connections"""
    obj_name = "HandTracker_" + handedness
    if obj_name in bpy.data.objects:
        return bpy.data.objects[obj_name]

    arm_data = bpy.data.armatures.new("HandArmature_" + handedness)
    arm_data.display_type = 'OCTAHEDRAL'   # Standard clean bones
    
    arm_obj = bpy.data.objects.new(obj_name, arm_data)
    bpy.context.collection.objects.link(arm_obj)
    bpy.context.view_layer.objects.active = arm_obj
    arm_obj.location = (0, 0, 1.0)

    bpy.ops.object.mode_set(mode='EDIT')
    
    # 1. Create the 21 invisible tracking root points
    for name in BONE_NAMES:
        b = arm_data.edit_bones.new(name + "_root")
        b.head = (0, 0, 0)
        b.tail = (0, 0, 0.01) # Keep very small
        b.hide = True         # Hide these from view
        
    # 2. Create the visual bones that connect the joints
    conn_bones = []
    for connection in HAND_CONNECTIONS:
        name_a, name_b = BONE_NAMES[connection[0]], BONE_NAMES[connection[1]]
        bone_name = f"Bone_{name_a}_to_{name_b}"
        b = arm_data.edit_bones.new(bone_name)
        b.head = (0, 0, 0)
        b.tail = (0, 0, 0.1) # Arbitrary size, constraints handle the rest
        conn_bones.append((bone_name, name_a + "_root", name_b + "_root"))
        
    bpy.ops.object.mode_set(mode='OBJECT')

    # 3. Add dynamic constraints in Pose Mode
    bpy.ops.object.mode_set(mode='POSE')
    for (vis_bone, root_a, root_b) in conn_bones:
        pbone = arm_obj.pose.bones.get(vis_bone)
        if pbone:
            # Move the start of the visual bone to root A
            cl = pbone.constraints.new('COPY_LOCATION')
            cl.target = arm_obj
            cl.subtarget = root_a
            
            # Stretch the end of the visual bone to root B
            st = pbone.constraints.new('STRETCH_TO')
            st.target = arm_obj
            st.subtarget = root_b
            st.volume = 'NO_VOLUME'
            st.rest_length = 0.1 # Dynamic
            
    bpy.ops.object.mode_set(mode='OBJECT')
    
    # Clean up any leftover meshes from previous versions
    if "HandMeshObj" in bpy.data.objects:
        bpy.data.objects.remove(bpy.data.objects["HandMeshObj"], do_unlink=True)
        
    print("✅ Hand armature rebuilt using dynamic connected B-Bones!")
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
                    hands_data = json.loads(data.decode('utf-8'))
                    if isinstance(hands_data, dict):
                        hands_data = [hands_data]
                        
                    for hand_data in hands_data:
                        handedness = hand_data.get("handedness", "Left")
                        arm_obj = bpy.data.objects.get("HandTracker_" + handedness)
                        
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

                                    dict_key = f"{handedness}_{bone_name}"
                                    if dict_key not in self.last_pos_dict:
                                        self.last_pos_dict[dict_key] = target_pos[:]
                                        
                                    self.last_pos_dict[dict_key] = [
                                        smooth * target_pos[i] + (1 - smooth) * self.last_pos_dict[dict_key][i]
                                        for i in range(3)
                                    ]
                                    
                                    pose_bone.location = self.last_pos_dict[dict_key]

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

        create_hand_setup("Left")
        create_hand_setup("Right")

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
