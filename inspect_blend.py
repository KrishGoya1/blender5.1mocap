import bpy

with open("c:/Users/Krish/Desktop/projects/Blender-MoCap/rig_info.txt", "w") as f:
    f.write("=== OBJECTS ===\n")
    for obj in bpy.data.objects:
        f.write(f"- {obj.name} (Type: {obj.type})\n")
        if obj.type == 'ARMATURE':
            f.write(f"\n=== BONES IN {obj.name} ===\n")
            # Usually we only care about DEF, ORG, or controls. Let's list all:
            for b in obj.pose.bones:
                f.write(f"  {b.name}\n")
