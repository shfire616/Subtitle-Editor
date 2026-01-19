from PyQt6.QtWidgets import QApplication
from PyQt6.QtOpenGLWidgets import QOpenGLWidget
from PyQt6.QtGui import QOpenGLContext
from PyQt6.QtCore import pyqtSignal, QMetaObject, QByteArray
import mpv

class MpvWidget(QOpenGLWidget):
    on_update_signal = pyqtSignal()

    def __init__(self, parent=None, mpv_instance=None):
        super().__init__(parent)
        self.mpv = mpv_instance
        self.ctx = None
        self.on_update_signal.connect(self.do_update)

    def initializeGL(self):
        if not self.mpv:
            return
            
        # Define get_proc_address callback
        def get_proc_addr(ctx, name):
            glctx = QOpenGLContext.currentContext()
            if not glctx:
                return 0
            # PyQt6 getProcAddress expects bytes or QByteArray, not str
            return int(glctx.getProcAddress(QByteArray(name)))

        # Create render context
        # We use the MpvGlGetProcAddressFn wrapper from mpv module
        addr_wrapper = mpv.MpvGlGetProcAddressFn(get_proc_addr)
        
        try:
            self.ctx = mpv.MpvRenderContext(
                self.mpv, 
                'opengl', 
                opengl_init_params={'get_proc_address': addr_wrapper}
            )
            self.ctx.update_cb = self.on_mpv_update
        except Exception as e:
            print(f"MpvRenderContext init failed: {e}")

    def paintGL(self):
        if not self.ctx:
            return
            
        # Handle HiDPI
        ratio = self.devicePixelRatio()
        w = int(self.width() * ratio)
        h = int(self.height() * ratio)
        
        fbo = self.defaultFramebufferObject()
        opengl_fbo = {'w': w, 'h': h, 'fbo': fbo}
        
        self.ctx.render(flip_y=True, opengl_fbo=opengl_fbo)

    def on_mpv_update(self):
        # Thread-safe update trigger
        self.on_update_signal.emit()

    def do_update(self):
        self.update()

    def shutdown(self):
        if self.ctx:
            self.makeCurrent()
            self.ctx.free()
            self.ctx = None
