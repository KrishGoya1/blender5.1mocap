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

def create_hand_setup():
    """Creates armature + empty spherical empties for each landmark"""
    if "HandTracker" in bpy.data.objects:
        return bpy.data.objects["HandTracker"]

    arm_data = bpy.data.armatures.new("HandArmature")
    arm_obj = bpy.data.objects.new("HandTracker", arm_data)
    bpy.context.collection.objects.link(arm_obj)
    bpy.context.view_layer.objects.active = arm_obj
    arm_obj.location = (0, 0, 1.0)

    # Note: Creating 21 distinct bones disconnected. We can also parent them.
    # We will just map positions directly for now as simple root bones for exact visualization
    bpy.ops.object.mode_set(mode='EDIT')
    for name in BONE_NAMES:
        bone = arm_data.edit_bones.new(name)
        bone.head = (0, 0, 0)
        bone.tail = (0, 0, 0.02)
        bone.roll = 0.0
    bpy.ops.object.mode_set(mode='OBJECT')

    print("✅ Hand armature created with 21 trackable bones!")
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
                        
                        # Scale factor (MediaPipe returns normalized 0-1 coords, so we expand them)
                        SCALE = 2.0
                        
                        # We use wrist as the main offset
                        # X from MP = left/right
                        # Y from MP = down/up in image space, so -Z in blender
                        # Z from MP = depth away from camera
                        
                        if not hasattr(self, "last_pos_dict"):
                            self.last_pos_dict = {}

                        for idx, bone_name in enumerate(BONE_NAMES):
                            pose_bone = arm_obj.pose.bones.get(bone_name)
                            if pose_bone and idx < len(landmarks):
                                lm = landmarks[idx]
                                
                                # Convert image coordinates to Blender space
                                # Origin needs to be translated.
                                target_pos = [
                                    (lm[0] - 0.5) * SCALE,       # X axis
                                    lm[2] * SCALE,               # Y axis (depth)
                                    -(lm[1] - 0.5) * SCALE       # Z axis (vertical flip)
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
