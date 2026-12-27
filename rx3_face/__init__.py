bl_info = {
    "name": "RX3 Frostbite Face Converter",
    "author": "Chliper",
    "description": "Convert legacy faces, fit original and modded FIFA 17 to FC 25 eyes and generate masks",
    "version": (0, 15, 3),
    "blender": (5, 2, 0),
    "location": "3D Viewport > Sidebar > RX3 Frostbite Face Converter",
    "category": "Import-Export",
}


VERSION = ".".join(map(str, bl_info["version"]))


def register():
    import bpy
    if hasattr(bpy.types, "RX3_PT_converter"):
        raise RuntimeError("Disable the other RX3 Frostbite Face Converter installation first.")
    # Blender may reload only __init__ when replacing a legacy ZIP in-session.
    # Reload dependencies first so the registered operators use the installed code.
    import importlib
    import sys
    for name in ("reader", "neck", "neck_match", "uv_patch", "uv_match", "files", "importer",
                 "dds", "texture_rx3", "images", "textures", "sources", "models", "eyes", "reconstruct",
                 "convert", "source_ui", "tool_files", "eye_tool", "tools_ui", "sidebar"):
        module = sys.modules.get(f"{__package__}.{name}")
        if module is not None:
            importlib.reload(module)
    from . import importer
    importer.register()
    from . import convert
    bpy.utils.register_class(convert.RX3_OT_convert)
    from . import sidebar
    sidebar.register()


def unregister():
    from . import sidebar
    sidebar.unregister()
    from . import importer
    importer.unregister()
    import bpy
    from . import convert
    bpy.utils.unregister_class(convert.RX3_OT_convert)
