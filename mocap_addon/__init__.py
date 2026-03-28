bl_info = {
    "name": "Real-time MoCap (Webcam → Blender)",
    "author": "Antigravity",
    "version": (1, 3, 1),
    "blender": (4, 0, 0),
    "location": "3D Viewport → Sidebar (N) → MoCap Tracker",
    "description": "Live webcam hand and head tracking with auto socket cleanup.",
    "category": "Animation",
}

import bpy
from . import properties
from . import operators
from . import ui

def register():
    properties.register()
    operators.register()
    ui.register()

def unregister():
    ui.unregister()
    operators.unregister()
    properties.unregister()

if __name__ == "__main__":
    register()
