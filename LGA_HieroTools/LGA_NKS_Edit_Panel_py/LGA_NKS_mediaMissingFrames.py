"""
____________________________________________________________________

  LGA_NKS_mediaMissingFrames v1.56 | Lega

  Escanea los clips seleccionados en Hiero para secuencias EXR con frames faltantes o corruptos

  v1.56: Un EXR que Hiero no puede leer no tiene rango (OUT -9223372036854775809),
         no se recorria ningun cuadro y salia sano. Ahora se revisan los archivos
         que haya en el disco. Una revision que falla ya no sale como sana.
  v1.55: El numero de cuadro lleva los ceros del nombre: se los sacaba, y una
         secuencia que arranca en el cuadro 1 salia entera como faltante. Un
         EXR suelto se revisa, si Hiero le conoce el rango (ver v1.56).
  v1.54: Los datos de los clips se leen en el hilo principal: el worker usaba
         hiero. Los EXR se revisan de a BATCH_FILES por proceso, hasta
         MAX_PROCESSES a la vez; lo que no sale limpio se vuelve a leer
         solo, como antes, y esa lectura decide. Cancelar corta de verdad.
         Volver a apretar el boton ya no destruye el hilo en marcha, y al
         cerrar Nuke Studio se lo corta y se lo espera.
  v1.53: La accion y el menu "Herramientas" se registran una sola vez por
         sesion. El Edit Panel vuelve a ejecutar este archivo en cada click de
         Check Frames y cada click sumaba un menu y una accion a la barra de
         menus, que nunca se quitaban.
  v1.52: La ventana de tabla y el QProgressDialog migran al modulo de
         estilo del pack (Style.WINDOW + Style.TABLE / Style.FORM + PROGRESS)
  v1.51: Actualizada la ruta de openexr a shared
____________________________________________________________________

"""

import hiero.core
import hiero.ui
from LGA_NKS_Shared.LGA_QtAdapter_HieroTools import QtWidgets, QtGui, QtCore, Qt
from LGA_NKS_Shared.LGA_UI_Style_HieroTools import Style

# Qt ya está disponible desde LGA_QtAdapter_HieroTools
import os
import re
import subprocess
import traceback
import logging
import threading
from concurrent.futures import ThreadPoolExecutor

# Configurar el logging
logging.basicConfig(level=logging.DEBUG, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

EXRHEADER = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'LGA_NKS_Shared', 'OpenEXR_Win', 'exrheader.exe')
MAX_PROCESSES = 4
BATCH_FILES = 40
READ_TIMEOUT = 5
EXTRA_FILE_TIMEOUT = 0.5  # por cada EXR de mas en el lote
QUIT_WAIT_MS = 3000
MAX_FRAME = 2 ** 31
NOT_CHECKED = "No se pudo revisar"


def output_is_valid(result):
    return result.returncode == 0 and "ERROR" not in result.stdout and "invalid" not in result.stdout.lower()


def media_range(media):
    """(primer cuadro, ultimo cuadro); (None, None) si el host no pudo leer la media."""
    try:
        first_frame = int(media.startTime())
        last_frame = int(media.startTime() + media.duration() - 1)
    except Exception:
        return None, None
    # Medido en un EXR ilegible: OUT = -9223372036854775809
    if first_frame > last_frame or first_frame < -MAX_FRAME or last_frame > MAX_FRAME:
        return None, None
    return first_frame, last_frame


def files_without_range(directory, filename_pattern):
    """[(etiqueta, ruta)] de los archivos del clip, por lo que hay en el disco."""
    parts = re.split(r'%0?\d*d', filename_pattern)
    if len(parts) == 2:
        number = re.compile(re.escape(parts[0]) + r'(\d+)' + re.escape(parts[1]), re.IGNORECASE)
        names = os.listdir(directory) if os.path.isdir(directory) else []
        found = [(int(match.group(1)), match.group()) for match in map(number.fullmatch, names) if match]
        if found:
            return [(frame, os.path.join(directory, name)) for frame, name in sorted(found)]
    return [(filename_pattern, os.path.join(directory, filename_pattern))]


def read_clip(item):
    """
    (ruta, nombre, primer cuadro, ultimo cuadro) de un clip EXR; None si no lo es.
    Los cuadros son None si el host no pudo leer la media. Hilo principal.
    """
    if not isinstance(item, hiero.core.TrackItem):
        return None
    try:
        clip = item.source()
        media = clip.mediaSource()
        file_path = media.fileinfos()[0].filename()
        if not file_path.endswith('.exr'):
            return None
        return (file_path, clip.name()) + media_range(media)
    except Exception as e:
        print(f"Error procesando clip: {str(e)}")
        print(traceback.format_exc())
        return None


class WorkerThread(QtCore.QThread):
    """Revisa los clips ya leidos por read_clip(). Solo disco y procesos: aca no se usa hiero."""

    update_progress = QtCore.Signal(int)
    update_table = QtCore.Signal(list)

    def __init__(self, clips, parent=None):
        QtCore.QThread.__init__(self, parent)
        self.clips = clips
        self.exr_cache = {}
        self.cancelled = False
        self.lock = threading.Lock()
        self.processes = set()

    def cancel(self, *_args):
        # Los procesos matados dan mal, pero run() ya no muestra ese clip
        with self.lock:
            self.cancelled = True
            for process in self.processes:
                process.kill()

    def on_quit(self):
        # Qt aborta si destruye la aplicacion con el hilo vivo
        self.cancel()
        self.wait(QUIT_WAIT_MS)

    def forget_quit(self):
        try:
            QtWidgets.QApplication.instance().aboutToQuit.disconnect(self.on_quit)
        except Exception:
            pass

    def run_exrheader(self, paths):
        """Como subprocess.run(), pero cancel() puede matar el proceso."""
        # Sin CREATE_NO_WINDOW, Windows abre una consola por cada proceso
        with subprocess.Popen([EXRHEADER] + paths, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                              creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)) as process:
            with self.lock:
                self.processes.add(process)
                if self.cancelled:
                    process.kill()
            try:
                stdout, stderr = process.communicate(
                    timeout=READ_TIMEOUT + EXTRA_FILE_TIMEOUT * (len(paths) - 1))
            except BaseException:
                process.kill()
                raise
            finally:
                with self.lock:
                    self.processes.discard(process)
        return subprocess.CompletedProcess(process.args, process.returncode, stdout, stderr)

    def run(self):
        for index, clip in enumerate(self.clips):
            if clip is not None:
                try:
                    clip_info = self.process_clip(*clip)
                    # Un clip a medio revisar no se muestra: pareceria sano
                    if self.cancelled:
                        return
                    self.update_table.emit(clip_info)
                except Exception as e:
                    print(f"Error procesando clip: {str(e)}")
                    print(traceback.format_exc())
            if self.cancelled:
                return
            self.update_progress.emit(index + 1)

    def process_clip(self, file_path, clip_name, first_frame, last_frame):
        if first_frame is None:
            frames = ["?", "?", "?"]
        else:
            frames = [str(first_frame), str(last_frame), str(last_frame - first_frame + 1)]

        directory = os.path.dirname(file_path)
        filename_pattern = os.path.basename(file_path)
        filename_pattern = re.sub(r'#+', lambda match: '%%0%dd' % len(match.group()), filename_pattern)
        
        missing_frames, corrupt_frames = self.check_frames(directory, filename_pattern, first_frame, last_frame)
        
        return [file_path, clip_name] + frames + [
                ", ".join(map(str, missing_frames)) if missing_frames else "Ninguno",
                ", ".join(map(str, corrupt_frames)) if corrupt_frames else "Ninguno"]

    def check_frames(self, directory, filename_pattern, first_frame, last_frame):
        missing_frames = []
        corrupt_frames = []
        try:
            present = []
            if first_frame is None:
                expected = files_without_range(directory, filename_pattern)
            else:
                expected = ((frame, os.path.join(directory, filename_pattern % frame if '%' in filename_pattern else filename_pattern))
                            for frame in range(first_frame, last_frame + 1))
            for frame, expected_filename in expected:
                if self.cancelled:
                    break
                if not os.path.exists(expected_filename):
                    missing_frames.append(frame)
                    logger.warning(f"Frame faltante: {expected_filename}")
                else:
                    present.append((frame, expected_filename))
            self.check_batches([path for _frame, path in present])
            for frame, expected_filename in present:
                if self.cancelled:
                    break
                if not self.is_exr_valid(expected_filename):
                    corrupt_frames.append(frame)
                    logger.warning(f"Frame corrupto: {expected_filename}")
        except Exception as e:
            logger.error(f"Error verificando frames: {str(e)}")
            logger.error(traceback.format_exc())
            corrupt_frames.append(NOT_CHECKED)
        return missing_frames, corrupt_frames

    def check_batches(self, paths):
        """Anota como validos los EXR de los lotes que salen limpios.

        Un lote nunca decide que un cuadro esta roto. Ante cualquier duda no
        anota nada, y is_exr_valid() lee esos cuadros de a uno.
        """
        paths = [path for path in dict.fromkeys(paths) if path not in self.exr_cache]
        batches = [paths[i:i + BATCH_FILES] for i in range(0, len(paths), BATCH_FILES)]
        with ThreadPoolExecutor(MAX_PROCESSES) as pool:
            for batch, clean in zip(batches, pool.map(self.is_batch_clean, batches)):
                if clean:
                    self.exr_cache.update(dict.fromkeys(batch, True))

    def is_batch_clean(self, paths):
        if self.cancelled:
            return False
        try:
            result = self.run_exrheader(paths)
            # exrheader corta en el primer archivo que no puede abrir, y abre
            # con "file <ruta>:" lo que imprime de cada uno
            return (output_is_valid(result) and not result.stderr.strip()
                    and result.stdout.count("\nfile ") >= len(paths))
        except Exception as e:
            logger.debug(f"Lote de {len(paths)} EXR sin resultado, se leen de a uno: {str(e)}")
            return False

    def is_exr_valid(self, file_path):
        if file_path in self.exr_cache:
            return self.exr_cache[file_path]

        try:
            result = self.run_exrheader([file_path])

            # Registrar la salida completa para depuracion
            logger.debug(f"Salida de exrheader para {file_path}:\n{result.stdout}")

            # Verificar si hay errores especificos en la salida
            is_valid = output_is_valid(result)

            if not is_valid:
                logger.warning(f"Archivo potencialmente corrupto: {file_path}")
                logger.warning(f"Codigo de retorno: {result.returncode}")
                logger.warning(f"Salida de error: {result.stderr}")
        except subprocess.TimeoutExpired:
            logger.error(f"Timeout al verificar el archivo: {file_path}")
            is_valid = False
        except Exception as e:
            logger.error(f"Error al verificar el archivo {file_path}: {str(e)}")
            logger.error(traceback.format_exc())
            is_valid = False
        self.exr_cache[file_path] = is_valid
        return is_valid

class ClipMediaInfo(QtWidgets.QWidget):
    def __init__(self, parent=None):
        super(ClipMediaInfo, self).__init__(parent)
        self.initUI()

    def initUI(self):
        try:
            self.setWindowTitle("Informacion de Clips EXR")
            # Estilo del pack: un QWidget pelado necesita WA_StyledBackground
            # para pintar el fondo que le da la hoja
            self.setAttribute(Qt.WA_StyledBackground, True)
            self.setStyleSheet(Style.WINDOW)
            layout = QtWidgets.QVBoxLayout(self)

            self.table = QtWidgets.QTableWidget(0, 7, self)
            self.table.setStyleSheet(Style.TABLE)
            self.table.setHorizontalHeaderLabels(['Ruta', 'Nombre del Clip', 'IN', 'OUT', 'Frames', 'Frames Faltantes', 'Frames Corruptos'])
            self.table.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.ResizeToContents)

            layout.addWidget(self.table)
            self.setLayout(layout)
            
            QtCore.QTimer.singleShot(0, self.load_data)
        except Exception as e:
            print(f"Error en initUI: {str(e)}")
            print(traceback.format_exc())

    def load_data(self):
        try:
            seq = hiero.ui.activeSequence()
            if seq:
                te = hiero.ui.getTimelineEditor(seq)
                selected_items = te.selection()

                self.progress = QtWidgets.QProgressDialog("Verificando clips...", "Cancelar", 0, len(selected_items), self)
                self.progress.setWindowModality(Qt.WindowModal)
                # Estilo del pack para el dialogo y su barra de progreso; el
                # boton de cancelar se reemplaza para que no quede con el host
                self.progress.setStyleSheet(Style.FORM + Style.PROGRESS)
                cancel_button = QtWidgets.QPushButton("Cancelar")
                cancel_button.setStyleSheet(Style.BTN_SECONDARY)
                self.progress.setCancelButton(cancel_button)

                # Hijo de la aplicacion y no de la ventana: si se vuelve a apretar
                # el boton, la ventana anterior se destruye con el hilo en marcha,
                # y Qt cierra Nuke Studio si se destruye un QThread que corre
                self.worker = WorkerThread([read_clip(item) for item in selected_items],
                                           QtWidgets.QApplication.instance())
                self.progress.canceled.connect(self.worker.cancel)
                self.destroyed.connect(self.worker.cancel)
                self.worker.update_progress.connect(self.update_progress)
                self.worker.update_table.connect(self.update_table)
                self.worker.finished.connect(self.on_finished)
                QtWidgets.QApplication.instance().aboutToQuit.connect(self.worker.on_quit)
                self.worker.finished.connect(self.worker.forget_quit)
                self.worker.finished.connect(self.worker.deleteLater)
                self.worker.start()

        except Exception as e:
            print(f"Error en load_data: {str(e)}")
            print(traceback.format_exc())

    def update_progress(self, value):
        self.progress.setValue(value)
        QtWidgets.QApplication.processEvents()  # Permite que la interfaz de usuario se actualice

    def update_table(self, clip_info):
        row_count = self.table.rowCount()
        self.table.insertRow(row_count)
        for col, value in enumerate(clip_info):
            item = QtWidgets.QTableWidgetItem(value)
            item.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(row_count, col, item)
        QtWidgets.QApplication.processEvents()  # Permite que la interfaz de usuario se actualice

    def on_finished(self):
        self.progress.close()
        self.table.resizeColumnsToContents()
        self.adjust_window_size()

    def adjust_window_size(self):
        try:
            self.table.horizontalHeader().setStretchLastSection(False)
            self.table.resizeColumnsToContents()

            width = self.table.verticalHeader().width() - 40
            for i in range(self.table.columnCount()):
                width += self.table.columnWidth(i) + 20

            screen = QtWidgets.QApplication.primaryScreen()
            screen_rect = screen.availableGeometry()
            max_width = screen_rect.width() * 0.8
            final_width = min(width, max_width)

            height = self.table.horizontalHeader().height() + 20
            for i in range(self.table.rowCount()):
                height += self.table.rowHeight(i) + 4

            max_height = screen_rect.height() * 0.8
            final_height = min(height, max_height)

            self.table.horizontalHeader().setStretchLastSection(True)

            self.resize(final_width, final_height)
            self.move((screen_rect.width() - final_width) // 2, (screen_rect.height() - final_height) // 2)
        except Exception as e:
            print(f"Error ajustando el tamano de la ventana: {str(e)}")
            print(traceback.format_exc())

def showClipMediaInfo():
    try:
        global clipMediaInfoWindow
        clipMediaInfoWindow = ClipMediaInfo()
        clipMediaInfoWindow.show()
    except Exception as e:
        print(f"Error mostrando la ventana de informacion de clips: {str(e)}")
        print(traceback.format_exc())

def run_script():
    try:
        showClipMediaInfo()
    except Exception as e:
        print(f"Error ejecutando el script: {str(e)}")
        print(traceback.format_exc())

def _register_menu_action():
    """Deja UNA accion y UN menu por sesion de NKS, apuntando a esta copia del modulo.

    El Edit Panel vuelve a ejecutar este archivo en cada click de Check Frames
    (spec_from_file_location), asi que el modulo es nuevo cada vez. La accion
    se guarda en hiero.core, que es global del proceso: si ya existe, solo se
    le cambia a donde apunta.
    """
    previous = getattr(hiero.core, "_lga_missing_frames_action", None)
    if previous is not None:
        try:
            previous.text()  # RuntimeError si Qt ya destruyo la accion
            alive = True
        except Exception:
            alive = False
        if alive:
            try:
                previous.triggered.disconnect()
            except Exception:
                pass
            previous.triggered.connect(run_script)
            return

    # Registrar la funcion como una accion en Hiero
    action = hiero.ui.createMenuAction("Mostrar Informacion de Clips EXR", run_script)
    hiero.ui.registerAction(action)

    # Agregar la accion al menu de Hiero
    menuBar = hiero.ui.menuBar()
    toolsMenu = menuBar.addMenu("Herramientas")
    toolsMenu.addAction(action)
    hiero.core._lga_missing_frames_action = action


_register_menu_action()

# Ejecutar el script automaticamente al cargar
run_script()
