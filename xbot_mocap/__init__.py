bl_info = {
    "name": "X Bot MoCap",
    "author": "Antigravity",
    "version": (1, 1, 0),
    "blender": (4, 0, 0),
    "location": "View3D > Sidebar > X Bot MoCap",
    "description": "Real-time MediaPipe Pose motion capture for the X Bot Mixamo rig",
    "category": "Animation",
}

if "bpy" in locals():
    import importlib
    importlib.reload(constants)
    importlib.reload(properties)
    importlib.reload(core)
    importlib.reload(operators)
    importlib.reload(ui)
else:
    from . import constants
    from . import properties
    from . import core
    from . import operators
    from . import ui

import bpy

def register():
    properties.register_properties()
    # Register the property group classes first
    bpy.utils.register_class(properties.XBotMappingItem)
    operators.register_operators()
    ui.register_ui()

def unregister():
    # Stop any background threads
    core._running = False
    
    ui.unregister_ui()
    operators.unregister_operators()
    bpy.utils.unregister_class(properties.XBotMappingItem)
    properties.unregister_properties()

if __name__ == "__main__":
    register()
