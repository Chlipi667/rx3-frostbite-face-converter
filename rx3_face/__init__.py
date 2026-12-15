bl_info = {
    "name": "RX3 Face Importer",
    "author": "RX3 Frostbite Face Converter",
    "version": (0, 5, 0),
    "blender": (5, 2, 0),
    "location": "File > Import, File > Export",
    "category": "Import-Export",
}


def register():
    from . import importer
    importer.register()
    import bpy
    from . import convert
    bpy.utils.register_class(convert.RX3_OT_convert)
    bpy.types.TOPBAR_MT_file_export.append(convert.menu)


def unregister():
    from . import importer
    importer.unregister()
    import bpy
    from . import convert
    bpy.types.TOPBAR_MT_file_export.remove(convert.menu)
    bpy.utils.unregister_class(convert.RX3_OT_convert)
