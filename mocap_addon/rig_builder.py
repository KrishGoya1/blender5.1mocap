import bpy
import math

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
        
    print(f"✅ Hand armature ({handedness}) rebuilt using dynamic connected B-Bones!")
    return arm_obj


def create_head_setup():
    """Creates armature + head mesh WITH VISIBLE NOSE (front indicator)"""
    if "HeadTracker" in bpy.data.objects:
        return bpy.data.objects["HeadTracker"]

    arm_data = bpy.data.armatures.new("HeadArmature")
    arm_obj = bpy.data.objects.new("HeadTracker", arm_data)
    bpy.context.collection.objects.link(arm_obj)
    bpy.context.view_layer.objects.active = arm_obj
    arm_obj.location = (0, 0, 1.6)

    # HEAD bone
    bpy.ops.object.mode_set(mode='EDIT')
    bone = arm_data.edit_bones.new("HEAD")
    bone.head = (0, 0, 0)
    bone.tail = (0, 0, 0.25)
    bone.roll = 0.0
    bpy.ops.object.mode_set(mode='OBJECT')

    # Head mesh
    bpy.ops.mesh.primitive_uv_sphere_add(
        segments=32, ring_count=24, radius=0.18,
        location=(0, 0, 1.6 + 0.125)
    )
    head_mesh = bpy.context.object
    head_mesh.name = "HeadMesh"
    head_mesh.scale = (1.0, 0.85, 1.15)

    # === NOSE / FRONT INDICATOR (bright green) ===
    bpy.ops.mesh.primitive_cone_add(
        vertices=12,
        radius1=0.045,
        radius2=0.0,
        depth=0.14,
        location=(0, 0.22, 1.6 + 0.125 + 0.02)
    )
    nose = bpy.context.object
    nose.name = "Nose_Front"
    nose.rotation_euler = (math.radians(-90), 0, 0)
    
    mat = bpy.data.materials.new(name="NoseMaterial")
    mat.diffuse_color = (0.0, 1.0, 0.0, 1.0)
    nose.data.materials.append(mat)

    head_mesh.select_set(True)
    nose.select_set(True)
    bpy.context.view_layer.objects.active = head_mesh
    bpy.ops.object.join()

    # Armature setup
    mod = head_mesh.modifiers.new(name="Armature", type='ARMATURE')
    mod.object = arm_obj
    head_mesh.parent = arm_obj

    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.object.vertex_group_add()
    head_mesh.vertex_groups[0].name = "HEAD"
    bpy.ops.object.vertex_group_assign()
    bpy.ops.object.mode_set(mode='OBJECT')

    print("✅ Head with visible green nose (FRONT) created!")
    return arm_obj

def create_torso_setup():
    """Creates a torso armature"""
    if "TorsoTracker" in bpy.data.objects:
        return bpy.data.objects["TorsoTracker"]

    arm_data = bpy.data.armatures.new("TorsoArmature")
    arm_data.display_type = 'OCTAHEDRAL'
    arm_obj = bpy.data.objects.new("TorsoTracker", arm_data)
    bpy.context.collection.objects.link(arm_obj)
    bpy.context.view_layer.objects.active = arm_obj
    arm_obj.location = (0, 0, 1.0)

    bpy.ops.object.mode_set(mode='EDIT')
    
    # 33 landmarks for Pose. Let's just create points for 11, 12, 23, 24 for now
    bones = ["SHOULDER_L", "SHOULDER_R", "HIP_L", "HIP_R"]
    for name in bones:
        b = arm_data.edit_bones.new(name + "_root")
        b.head = (0, 0, 0)
        b.tail = (0, 0, 0.05)
        b.hide = True

    # Vis bones
    connections = [
        ("SHOULDER_L", "SHOULDER_R"),
        ("SHOULDER_L", "HIP_L"),
        ("SHOULDER_R", "HIP_R"),
        ("HIP_L", "HIP_R")
    ]
    
    conn_bones = []
    for (a, b) in connections:
        bone_name = f"Bone_{a}_to_{b}"
        vis_b = arm_data.edit_bones.new(bone_name)
        vis_b.head = (0, 0, 0)
        vis_b.tail = (0, 0, 0.1)
        conn_bones.append((bone_name, a + "_root", b + "_root"))

    bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.object.mode_set(mode='POSE')
    
    for (vis_bone, root_a, root_b) in conn_bones:
        pbone = arm_obj.pose.bones.get(vis_bone)
        if pbone:
            cl = pbone.constraints.new('COPY_LOCATION')
            cl.target = arm_obj
            cl.subtarget = root_a
            st = pbone.constraints.new('STRETCH_TO')
            st.target = arm_obj
            st.subtarget = root_b
            st.volume = 'NO_VOLUME'
            st.rest_length = 0.5

    bpy.ops.object.mode_set(mode='OBJECT')
    print("✅ Torso armature created!")
    return arm_obj
