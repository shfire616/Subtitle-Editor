import sys
import os
from PyQt6.QtGui import QImage, QPainter, QColor, QPen, QBrush, QLinearGradient, QRadialGradient, QPainterPath, QFont
from PyQt6.QtCore import Qt, QPointF, QRectF
from PyQt6.QtWidgets import QApplication

def setup_canvas(size):
    image = QImage(size, size, QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    return image, painter

def save_icon(image, name, format="PNG"):
    assets_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), 'assets')
    os.makedirs(assets_dir, exist_ok=True)
    path = os.path.join(assets_dir, name)
    image.save(path, format)
    print(f"Generated: {path}")

def draw_v1_impact(size, name, colors):
    """
    V1: Impact/Comic Style with customizable colors.
    colors: dict with keys 'bg_inner', 'bg_middle', 'bg_outer', 'paw', 'pads', 'highlight'
    """
    image, painter = setup_canvas(size)
    
    # 2. Background: Energetic Impact (Comic Style)
    impact_x, impact_y = size * 0.5, size * 0.6
    bg_gradient = QRadialGradient(impact_x, impact_y, size * 0.8)
    bg_gradient.setColorAt(0.0, QColor(colors['bg_inner'])) 
    bg_gradient.setColorAt(0.4, QColor(colors['bg_middle'])) 
    bg_gradient.setColorAt(1.0, QColor(colors['bg_outer'])) 
    
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(bg_gradient))
    painter.drawRect(0, 0, size, size)
    
    # Sunburst effect
    painter.setBrush(QBrush(QColor(255, 255, 255, 30)))
    center = QPointF(impact_x, impact_y)
    for i in range(0, 360, 20):
        path = QPainterPath()
        path.moveTo(center)
        path.arcTo(QRectF(-size, -size, size*3, size*3), i, 10)
        path.closeSubpath()
        painter.drawPath(path)

    # 3. The Keyboard
    key_w, key_h = size * 0.12, size * 0.1
    base_y = impact_y + size * 0.15
    keys_count = 5
    start_x = (size - (keys_count * key_w * 1.2)) / 2
    
    # Key color usually dark, but lets adapt slightly if dark theme
    key_color = QColor("#263238") if colors['paw'] != "#263238" else QColor("#455a64")
    painter.setBrush(QBrush(key_color))
    
    for i in range(keys_count):
        x = start_x + i * key_w * 1.2
        offset_y = 0
        rotation = 0
        if i == 2: offset_y = size * 0.05
        elif i == 1: 
            rotation = -15
            offset_y = size * 0.02
        elif i == 3: 
            rotation = 15
            offset_y = size * 0.02
            
        painter.save()
        painter.translate(x + key_w/2, base_y + offset_y + key_h/2)
        painter.rotate(rotation)
        painter.translate(-(x + key_w/2), -(base_y + offset_y + key_h/2))
        
        painter.drawRoundedRect(QRectF(x, base_y + offset_y, key_w, key_h), 10, 10)
        
        # Key highlight (Subtitle Spark Color)
        painter.setBrush(QBrush(QColor(colors['highlight'])))
        painter.drawRoundedRect(QRectF(x + 10, base_y + offset_y + 10, key_w - 20, 10), 5, 5)
        painter.setBrush(QBrush(key_color)) 
        
        painter.restore()

    # 4. Flying Subtitle Blocks (Sparks)
    spark_color = QColor(colors['highlight'])
    painter.setBrush(QBrush(spark_color))
    sparks = [(-150, -200, -20), (150, -180, 20), (-250, -100, -45), (250, -120, 45)]
    for dx, dy, rot in sparks:
        painter.save()
        painter.translate(impact_x + dx, impact_y + dy)
        painter.rotate(rot)
        painter.drawRoundedRect(QRectF(-40, -15, 80, 30), 5, 5)
        painter.setBrush(QBrush(QColor("#ffffff")))
        painter.drawRect(QRectF(-30, -5, 60, 10))
        painter.setBrush(QBrush(spark_color))
        painter.restore()

    # 5. The CAT PAW
    paw_c = QColor(colors['paw'])
    pads_c = QColor(colors['pads'])
    
    painter.setBrush(QBrush(paw_c))
    path_arm = QPainterPath()
    path_arm.moveTo(impact_x - size*0.25, impact_y)
    path_arm.lineTo(impact_x + size*0.25, impact_y)
    path_arm.lineTo(size * 0.8, -size * 0.2)
    path_arm.lineTo(size * 0.2, -size * 0.2)
    path_arm.closeSubpath()
    painter.drawPath(path_arm)
    
    painter.drawEllipse(QPointF(impact_x, impact_y - size*0.1), size*0.25, size*0.2)
    
    painter.setBrush(QBrush(pads_c))
    painter.drawEllipse(QPointF(impact_x, impact_y - size*0.08), size*0.15, size*0.12)
    
    toe_offsets = [(-0.25, -0.2), (-0.1, -0.28), (0.1, -0.28), (0.25, -0.2)]
    for tx, ty in toe_offsets:
        painter.setBrush(QBrush(paw_c))
        t_x = impact_x + tx * size
        t_y = impact_y + ty * size
        painter.drawEllipse(QPointF(t_x, t_y), size*0.08, size*0.1)
        painter.setBrush(QBrush(pads_c))
        painter.drawEllipse(QPointF(t_x, t_y), size*0.05, size*0.06)

    painter.end()
    # Generate different formats
    base_name = name.replace('.png', '')
    save_icon(image, base_name + '.png', "PNG")
    save_icon(image, base_name + '.ico', "ICO")
    save_icon(image, base_name + '.icns', "ICNS")

if __name__ == "__main__":
    app = QApplication(sys.argv)
    size = 1024
    
    print("Generating V1 Color Variations...")
    
    # 1. Tech Blue
    draw_v1_impact(size, "icon_v1_blue.png", {
        'bg_inner': "#4fc3f7", 'bg_middle': "#0288d1", 'bg_outer': "#01579b",
        'paw': "#ffffff", 'pads': "#00bcd4", 'highlight': "#00e5ff" 
    })
    
    # 2. Creative Purple
    draw_v1_impact(size, "icon_v1_purple.png", {
        'bg_inner': "#e1bee7", 'bg_middle': "#8e24aa", 'bg_outer': "#4a148c",
        'paw': "#f3e5f5", 'pads': "#ff4081", 'highlight': "#ffeb3b"
    })
    
    # 3. Dark Hacker (Black Cat)
    draw_v1_impact(size, "icon_v1_dark.png", {
        'bg_inner': "#616161", 'bg_middle': "#424242", 'bg_outer': "#212121",
        'paw': "#000000", 'pads': "#00e676", 'highlight': "#00e676"
    })
    
    print("Done. Check assets/ folder.")