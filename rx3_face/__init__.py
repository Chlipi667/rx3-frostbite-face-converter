bl_info = {
    "name": "RX3 Frostbite Face Converter",
    "author": "RX3 Frostbite Face Converter",
    "version": (0, 7, 1),
    "blender": (5, 2, 0),
    "location": "3D Viewport > Sidebar > RX3 Frostbite Face Converter",
    "category": "Import-Export",
}


VERSION = ".".join(map(str, bl_info["version"]))


def register():
    # Blender may reload only __init__ when replacing a legacy ZIP in-session.
    # Reload dependencies first so the registered operators use the installed code.
    import importlib
    import sys
    for name in ("reader", "neck", "files", "importer", "convert", "sidebar"):
        module = sys.modules.get(f"{__package__}.{name}")
        if module is not None:
            importlib.reload(module)
    from . import importer
    importer.register()
    import bpy
    from . import convert
    bpy.utils.register_class(convert.RX3_OT_convert)
    bpy.types.TOPBAR_MT_file_export.append(convert.menu)
    bpy.types.TOPBAR_MT_file_import.append(convert.menu)
    from . import sidebar
    sidebar.register()


def unregister():
    from . import sidebar
    sidebar.unregister()
    from . import importer
    importer.unregister()
    import bpy
    from . import convert
    bpy.types.TOPBAR_MT_file_export.remove(convert.menu)
    bpy.types.TOPBAR_MT_file_import.remove(convert.menu)
    bpy.utils.unregister_class(convert.RX3_OT_convert)
