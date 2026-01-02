import sys
import os
from PyQt6.QtGui import QImage
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication

def convert_to_ico(source_png, target_ico):
    app = QApplication(sys.argv)
    
    image = QImage(source_png)
    if image.isNull():
        print(f"Error: Could not load {source_png}")
        return

    # Resize to standard icon sizes if needed, but Windows usually handles 256x256 well
    # We'll save as is (1024x1024) or resize to 256x256 for better compatibility
    image_256 = image.scaled(256, 256, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
    
    image_256.save(target_ico, "ICO")
    print(f"Successfully converted to: {target_ico}")

if __name__ == "__main__":
    assets_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), 'assets')
    src = os.path.join(assets_dir, 'icon_v1_blue.png')
    dst = os.path.join(assets_dir, 'icon_blue.ico')
    convert_to_ico(src, dst)
