import bpy
import socket
import json
import math
from . import rig_builder

# ====================== GLOBALS ======================
hand_sock = None
hand_timer = None
head_sock = None
head_timer = None
torso_sock = None
torso_timer = None

class HandTrackerOperator(bpy.types.Operator):
    bl_idname = "wm.hand_tracker_modal"
    bl_label = "Start Live Hand Tracking"
    bl_options = {'REGISTER', 'UNDO'}

    def modal(self, context, event):
        global hand_sock
        smooth = context.scene.hand_tracker_smoothness

        if event.type == 'TIMER' and hand_sock:
            try:
                data, _ = hand_sock.recvfrom(8192)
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

                            for idx, bone_name in enumerate(rig_builder.BONE_NAMES):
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
        global hand_sock, hand_timer

        # Socket force close
        if hand_sock:
            try:
                hand_sock.close()
            except:
                pass
            hand_sock = None

        rig_builder.create_hand_setup("Left")
        rig_builder.create_hand_setup("Right")

        hand_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            hand_sock.bind(("127.0.0.1", 5006))
            hand_sock.setblocking(False)
        except OSError as e:
            self.report({'ERROR'}, f"Socket error: {e}. Close Blender and reopen, or check hands config.")
            return {'CANCELLED'}

        self.last_pos_dict = {}

        context.window_manager.modal_handler_add(self)
        hand_timer = context.window_manager.event_timer_add(0.01, window=context.window)

        print("🚀 Real-time hand tracking STARTED (port 5006)!")
        return {'RUNNING_MODAL'}

    def cancel(self, context):
        global hand_sock, hand_timer
        if hand_timer:
            context.window_manager.event_timer_remove(hand_timer)
            hand_timer = None
        if hand_sock:
            try:
                hand_sock.close()
            except:
                pass
            hand_sock = None
        print("⏹️ Hand tracking STOPPED.")


class HeadTrackerOperator(bpy.types.Operator):
    bl_idname = "wm.head_tracker_modal"
    bl_label = "Start Live Head Tracking"
    bl_options = {'REGISTER', 'UNDO'}

    def modal(self, context, event):
        global head_sock
        smooth = context.scene.head_tracker_smoothness

        if event.type == 'TIMER' and head_sock:
            try:
                data, _ = head_sock.recvfrom(4096)
                if data:
                    head_data = json.loads(data.decode('utf-8'))
                    arm_obj = bpy.data.objects.get("HeadTracker")
                    if arm_obj and arm_obj.type == 'ARMATURE':
                        pose_bone = arm_obj.pose.bones.get("HEAD")
                        if pose_bone:
                            # Position
                            target_pos = head_data["head_position"]
                            if not hasattr(self, "last_pos"):
                                self.last_pos = target_pos[:]
                            self.last_pos = [
                                smooth * target_pos[i] + (1 - smooth) * self.last_pos[i]
                                for i in range(3)
                            ]
                            pose_bone.location = self.last_pos

                            # Rotation (MediaPipe → Blender)
                            target_rot = [
                                math.radians(-head_data["head_rotation"][2]),  # Pitch → X
                                math.radians(head_data["head_rotation"][0]),  # Roll  -> Y
                                math.radians(head_data["head_rotation"][1])   # Yaw   → Z
                            ]

                            if not hasattr(self, "last_rot"):
                                self.last_rot = target_rot[:]
                            self.last_rot = [
                                smooth * target_rot[i] + (1 - smooth) * self.last_rot[i]
                                for i in range(3)
                            ]
                            pose_bone.rotation_mode = 'XYZ'
                            pose_bone.rotation_euler = self.last_rot
            except socket.error as e:
                pass

        if event.type in {'ESC', 'RIGHTMOUSE'}:
            self.cancel(context)
            return {'CANCELLED'}

        return {'PASS_THROUGH'}

    def execute(self, context):
        global head_sock, head_timer

        # === SOCKET ERROR FIX: Force close any old socket first ===
        if head_sock:
            try:
                head_sock.close()
            except:
                pass
            head_sock = None

        rig_builder.create_head_setup()

        # Create fresh socket
        head_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            head_sock.bind(("127.0.0.1", 5005))
            head_sock.setblocking(False)
        except OSError as e:
            self.report({'ERROR'}, f"Socket error: {e}. Close Blender and reopen, or restart your head capture script.")
            return {'CANCELLED'}

        self.last_pos = [0.0, 0.0, 0.0]
        self.last_rot = [0.0, 0.0, 0.0]

        context.window_manager.modal_handler_add(self)
        head_timer = context.window_manager.event_timer_add(0.01, window=context.window)

        print("🚀 Real-time head tracking STARTED (port 5005)!")
        return {'RUNNING_MODAL'}

    def cancel(self, context):
        global head_sock, head_timer
        if head_timer:
            context.window_manager.event_timer_remove(head_timer)
            head_timer = None
        if head_sock:
            try:
                head_sock.close()
            except:
                pass
            head_sock = None
        print("⏹️ Head tracking STOPPED.")


class HandTrackerStopOperator(bpy.types.Operator):
    bl_idname = "wm.hand_tracker_stop"
    bl_label = "Stop Hand Tracking"

    def execute(self, context):
        global hand_timer, hand_sock
        if hand_timer:
            context.window_manager.event_timer_remove(hand_timer)
            hand_timer = None
        if hand_sock:
            try:
                hand_sock.close()
            except:
                pass
            hand_sock = None
        print("⏹️ Hand tracking STOPPED via button.")
        return {'FINISHED'}


class HeadTrackerStopOperator(bpy.types.Operator):
    bl_idname = "wm.head_tracker_stop"
    bl_label = "Stop Head Tracking"

    def execute(self, context):
        global head_timer, head_sock
        if head_timer:
            context.window_manager.event_timer_remove(head_timer)
            head_timer = None
        if head_sock:
            try:
                head_sock.close()
            except:
                pass
            head_sock = None
        print("⏹️ Head tracking STOPPED via button.")
        return {'FINISHED'}


class TorsoTrackerOperator(bpy.types.Operator):
    bl_idname = "wm.torso_tracker_modal"
    bl_label = "Start Live Torso Tracking"
    bl_options = {'REGISTER', 'UNDO'}

    def modal(self, context, event):
        global torso_sock
        smooth = context.scene.torso_tracker_smoothness

        if event.type == 'TIMER' and torso_sock:
            try:
                data, _ = torso_sock.recvfrom(8192)
                if data:
                    torso_data = json.loads(data.decode('utf-8'))
                    arm_obj = bpy.data.objects.get("TorsoTracker")
                    if arm_obj and arm_obj.type == 'ARMATURE':
                        landmarks = torso_data["pose_landmarks"]
                        SCALE = 1.0

                        mapping = {
                            11: "SHOULDER_L",
                            12: "SHOULDER_R",
                            23: "HIP_L",
                            24: "HIP_R"
                        }
                        
                        if not hasattr(self, "last_pos_dict"):
                            self.last_pos_dict = {}

                        for idx, bone_base in mapping.items():
                            pose_bone = arm_obj.pose.bones.get(bone_base + "_root")
                            if pose_bone and idx < len(landmarks):
                                lm = landmarks[idx]
                                # MediaPipe Y is down, Z is depth relative to hips
                                target_pos = [
                                    (lm[0] - 0.5) * SCALE,
                                    -lm[1] * SCALE,
                                    -(lm[2]) * SCALE
                                ]

                                dict_key = bone_base
                                if dict_key not in self.last_pos_dict:
                                    self.last_pos_dict[dict_key] = target_pos[:]
                                    
                                self.last_pos_dict[dict_key] = [
                                    smooth * target_pos[i] + (1 - smooth) * self.last_pos_dict[dict_key][i]
                                    for i in range(3)
                                ]
                                
                                pose_bone.location = self.last_pos_dict[dict_key]
            except socket.error as e:
                pass

        if event.type in {'ESC', 'RIGHTMOUSE'}:
            self.cancel(context)
            return {'CANCELLED'}

        return {'PASS_THROUGH'}

    def execute(self, context):
        global torso_sock, torso_timer

        if torso_sock:
            try: torso_sock.close()
            except: pass
            torso_sock = None

        rig_builder.create_torso_setup()

        torso_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            torso_sock.bind(("127.0.0.1", 5007))
            torso_sock.setblocking(False)
        except OSError as e:
            self.report({'ERROR'}, f"Socket error: {e}.")
            return {'CANCELLED'}

        self.last_pos_dict = {}
        context.window_manager.modal_handler_add(self)
        torso_timer = context.window_manager.event_timer_add(0.01, window=context.window)
        print("🚀 Torso tracking STARTED (port 5007)!")
        return {'RUNNING_MODAL'}

    def cancel(self, context):
        global torso_sock, torso_timer
        if torso_timer:
            context.window_manager.event_timer_remove(torso_timer)
            torso_timer = None
        if torso_sock:
            try: torso_sock.close()
            except: pass
            torso_sock = None
        print("⏹️ Torso tracking STOPPED.")


class TorsoTrackerStopOperator(bpy.types.Operator):
    bl_idname = "wm.torso_tracker_stop"
    bl_label = "Stop Torso Tracking"

    def execute(self, context):
        global torso_timer, torso_sock
        if torso_timer:
            context.window_manager.event_timer_remove(torso_timer)
            torso_timer = None
        if torso_sock:
            try: torso_sock.close()
            except: pass
            torso_sock = None
        print("⏹️ Torso tracking STOPPED via button.")
        return {'FINISHED'}


def register():
    bpy.utils.register_class(HandTrackerOperator)
    bpy.utils.register_class(HandTrackerStopOperator)
    bpy.utils.register_class(HeadTrackerOperator)
    bpy.utils.register_class(HeadTrackerStopOperator)
    bpy.utils.register_class(TorsoTrackerOperator)
    bpy.utils.register_class(TorsoTrackerStopOperator)

def unregister():
    bpy.utils.unregister_class(HandTrackerOperator)
    bpy.utils.unregister_class(HandTrackerStopOperator)
    bpy.utils.unregister_class(HeadTrackerOperator)
    bpy.utils.unregister_class(HeadTrackerStopOperator)
    bpy.utils.unregister_class(TorsoTrackerOperator)
    bpy.utils.unregister_class(TorsoTrackerStopOperator)
    
    global hand_sock, head_sock, torso_sock
    if hand_sock:
        try: hand_sock.close()
        except: pass
        hand_sock = None
    if head_sock:
        try: head_sock.close()
        except: pass
        head_sock = None
    if torso_sock:
        try: torso_sock.close()
        except: pass
        torso_sock = None
