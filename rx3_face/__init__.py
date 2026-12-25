bl_info = {
    "name": "RX3 Frostbite Face Converter",
    "author": "Chliper",
    "description": "Convert faces and textures with FC 26 reference necks and head LODs",
    "version": (0, 13, 0),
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
                 "dds", "texture_rx3", "images", "textures", "sources", "models", "reconstruct",
                 "convert", "source_ui", "sidebar"):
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
