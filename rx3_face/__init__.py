bl_info = {
    "name": "RX3 Face Importer",
    "author": "RX3 Frostbite Face Converter",
    "version": (0, 2, 0),
    "blender": (4, 3, 0),
    "location": "File > Import",
    "category": "Import-Export",
}


def register():
    from . import importer
    importer.register()


def unregister():
    from . import importer
    importer.unregister()
