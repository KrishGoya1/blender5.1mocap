LANDMARK_NAMES = [
    "Nose", "L Eye Inner", "L Eye", "L Eye Outer",
    "R Eye Inner", "R Eye", "R Eye Outer",
    "L Ear", "R Ear", "Mouth L", "Mouth R",
    "L Shoulder", "R Shoulder", "L Elbow", "R Elbow",
    "L Wrist", "R Wrist", "L Pinky", "R Pinky",
    "L Index", "R Index", "L Thumb", "R Thumb",
    "L Hip", "R Hip", "L Knee", "R Knee",
    "L Ankle", "R Ankle", "L Heel", "R Heel",
    "L Foot Index", "R Foot Index",
]

LANDMARK_ENUM = [(str(i), f"{i}: {LANDMARK_NAMES[i]}", "") for i in range(33)]

# (bone_name, root_landmark_index, tip_landmark_index)
DEFAULT_MAPPINGS = [
    ("mixamorig:LeftArm",       11, 13),
    ("mixamorig:LeftForeArm",   13, 15),
    ("mixamorig:LeftHand",      15, 19),
    ("mixamorig:RightArm",      12, 14),
    ("mixamorig:RightForeArm",  14, 16),
    ("mixamorig:RightHand",     16, 20),
    ("mixamorig:LeftUpLeg",     23, 25),
    ("mixamorig:LeftLeg",       25, 27),
    ("mixamorig:LeftFoot",      27, 31),
    ("mixamorig:RightUpLeg",    24, 26),
    ("mixamorig:RightLeg",      26, 28),
    ("mixamorig:RightFoot",     28, 32),
    ("mixamorig:Spine",         23, 11),
    ("mixamorig:Neck",          11,  0),
]

TIMER_INTERVAL = 1 / 60
