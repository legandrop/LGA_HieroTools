"""
Orden de resolucion del contexto Studio/Client (LGA_NKS_ContextProfile).

Lo que tiene que seguir siendo cierto:
  - sin ningun archivo, el modo es studio (asi viaja el paquete studio);
  - la marca de ADENTRO del pack da el modo del paquete client;
  - el INI suelto, que escribe el switch, le gana a la marca del build;
  - el switch escribe siempre en el INI suelto, nunca sobre la marca.

Se prueba sobre una COPIA del modulo en una carpeta temporal, porque el modulo
resuelve las rutas a partir de su propia ubicacion.
"""

import importlib.util
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock


SOURCE = (
    Path(__file__).resolve().parents[1] / "LGA_NKS_Shared" / "LGA_NKS_ContextProfile.py"
)
ENV_VAR = "LGA_HIEROTOOLS_CONTEXT_INI"
INI_NAME = "LGA_HieroTools_context.ini"


def write_ini(path, mode):
    path.write_text("[Context]\nmode = %s\n" % mode, encoding="utf-8")


class ContextProfileResolutionTest(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp())
        self.startup = self.base / "Startup"
        self.pack = self.startup / "LGA_HieroTools"
        shared = self.pack / "LGA_NKS_Shared"
        shared.mkdir(parents=True)
        shutil.copy(str(SOURCE), str(shared))

        spec = importlib.util.spec_from_file_location(
            "ctx_profile_under_test", str(shared / SOURCE.name)
        )
        self.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.module)

        self.loose_ini = self.startup / INI_NAME
        self.build_marker = self.pack / INI_NAME
        self._env_before = os.environ.pop(ENV_VAR, None)

    def tearDown(self):
        os.environ.pop(ENV_VAR, None)
        if self._env_before is not None:
            os.environ[ENV_VAR] = self._env_before
        shutil.rmtree(str(self.base), ignore_errors=True)

    def test_sin_ningun_archivo_es_studio(self):
        self.assertIsNone(self.module.find_context_ini())
        self.assertEqual(self.module.get_context_mode(), "studio")

    def test_la_marca_del_pack_define_el_paquete_client(self):
        write_ini(self.build_marker, "client")
        self.assertEqual(self.module.get_context_mode(), "client")

    def test_el_ini_suelto_le_gana_a_la_marca_del_build(self):
        write_ini(self.build_marker, "client")
        write_ini(self.loose_ini, "studio")
        self.assertEqual(self.module.get_context_mode(), "studio")

    def test_el_ini_suelto_solo_tambien_cambia_el_modo(self):
        write_ini(self.loose_ini, "client")
        self.assertEqual(self.module.get_context_mode(), "client")

    def test_la_variable_de_entorno_gana_a_todo(self):
        write_ini(self.build_marker, "client")
        write_ini(self.loose_ini, "client")
        otro = self.base / "otro.ini"
        write_ini(otro, "studio")
        os.environ[ENV_VAR] = str(otro)
        self.assertEqual(self.module.get_context_mode(), "studio")

    def test_el_switch_escribe_en_el_suelto_aunque_solo_exista_la_marca(self):
        # En un paquete client el unico INI que existe es la marca del build.
        write_ini(self.build_marker, "client")
        destino = Path(self.module.get_override_ini_path())
        self.assertEqual(destino.resolve(), self.loose_ini.resolve())
        self.assertNotEqual(destino.resolve(), self.build_marker.resolve())

    def test_un_modo_desconocido_cae_en_studio(self):
        write_ini(self.build_marker, "cualquiera")
        self.assertEqual(self.module.get_context_mode(), "studio")

    def test_ini_suelto_solo_con_backend_no_pisa_marca_client(self):
        write_ini(self.build_marker, "client")
        self.loose_ini.write_text("[Backend]\nprovider = ShotSync\n", encoding="utf-8")
        self.assertEqual(self.module.get_context_mode(), "client")

    # --- Lectura de los INI: se relee solo cuando el archivo cambia ---

    def _contar_lecturas(self):
        """Parchea ConfigParser.read del modulo bajo prueba y devuelve el contador."""
        original = self.module.configparser.ConfigParser.read
        lecturas = []

        def read(parser, *args, **kwargs):
            lecturas.append(args[0] if args else None)
            return original(parser, *args, **kwargs)

        parche = mock.patch.object(self.module.configparser.ConfigParser, "read", read)
        parche.start()
        self.addCleanup(parche.stop)
        return lecturas

    def _envejecer(self, path, segundos=120.0):
        viejo = time.time() - segundos
        os.utime(str(path), (viejo, viejo))

    def test_un_ini_quieto_se_lee_una_sola_vez(self):
        write_ini(self.loose_ini, "client")
        self._envejecer(self.loose_ini)
        lecturas = self._contar_lecturas()
        for _ in range(5):
            self.assertEqual(self.module.get_context_mode(), "client")
            self.assertTrue(self.module.is_client_context())
        self.assertEqual(len(lecturas), 1)

    def test_un_cambio_del_mismo_largo_se_ve_en_la_consulta_siguiente(self):
        # "client" y "studio" miden lo mismo: el tamaño del archivo no cambia.
        write_ini(self.loose_ini, "client")
        self._envejecer(self.loose_ini)
        self.assertEqual(self.module.get_context_mode(), "client")
        write_ini(self.loose_ini, "studio")
        self.assertEqual(self.module.get_context_mode(), "studio")
        self._envejecer(self.loose_ini, segundos=60.0)
        self.assertEqual(self.module.get_context_mode(), "studio")
        write_ini(self.loose_ini, "client")
        self.assertEqual(self.module.get_context_mode(), "client")

    def test_un_ini_recien_escrito_no_se_recuerda(self):
        # Dos escrituras seguidas del mismo largo y con la MISMA fecha (disco
        # con fechas de baja resolucion): la segunda se tiene que ver igual.
        ahora = time.time()
        write_ini(self.loose_ini, "client")
        os.utime(str(self.loose_ini), (ahora, ahora))
        self.assertEqual(self.module.get_context_mode(), "client")
        write_ini(self.loose_ini, "studio")
        os.utime(str(self.loose_ini), (ahora, ahora))
        self.assertEqual(self.module.get_context_mode(), "studio")

    def test_si_se_borra_el_ini_vuelve_a_studio(self):
        write_ini(self.loose_ini, "client")
        self._envejecer(self.loose_ini)
        self.assertEqual(self.module.get_context_mode(), "client")
        self.loose_ini.unlink()
        self.assertEqual(self.module.get_context_mode(), "studio")

    def test_studio_es_shotsync_diga_lo_que_diga_una_eleccion_vieja(self):
        self.assertEqual(self.module.get_backend_mode(), "shotsync")
        for texto in ("[Backend]\nprovider = PipeSync\n", "[Context]\nmode = studio\nbackend = PipeSync\n"):
            self.loose_ini.write_text(texto, encoding="utf-8")
            with mock.patch.dict(os.environ, {"LGA_HIEROTOOLS_BACKEND": "PipeSync"}):
                self.assertEqual(self.module.get_backend_mode(), "shotsync")
                self.assertEqual(self.module.get_backend_label(), "ShotSync")
                self.assertEqual(self.module.get_server_label(), "ShotSync")

    def test_nombres_de_la_app_y_del_servidor(self):
        self.assertEqual(self.module.get_backend_label("pipesync"), "PipeSync Client")
        self.assertEqual(self.module.get_server_label("pipesync"), "Flow")

    def test_shotsync_json_solo_se_lee_si_ninguna_ruta_fija_tiene_la_base(self):
        consultadas = []

        def existe_la_primera(path):
            consultadas.append(path)
            return len(consultadas) == 1

        self.assertTrue(self.module._has_local_shotsync_db(exists=existe_la_primera))
        self.assertEqual(len(consultadas), 1)
        self.assertFalse(any(p.endswith("ShotSync.json") for p in consultadas))

        # El JSON se lee del disco: con uno escrito, su base entra al final de la lista.
        if sys.platform == "win32":
            with tempfile.TemporaryDirectory() as tmp, \
                 mock.patch.object(self.module, "get_lga_appdata_root", lambda: Path(tmp)):
                (Path(tmp) / "ShotSync.json").write_text(
                    '{"executable": "Q:/otra/ShotSync.exe"}', encoding="utf-8"
                )
                rutas = [Path(p) for p in self.module.shotsync_studio_db_candidates()]
            self.assertIn(Path("Q:/otra/cache/pipesync.db"), rutas[-2:])


    # --- Una operacion larga: rutas calculadas una vez y contexto fijo ---

    def _contar_stats(self):
        original, llamadas = os.stat, []

        def contado(path, *args, **kwargs):
            if str(path).endswith(".ini"):
                llamadas.append(path)
            return original(path, *args, **kwargs)

        parche = mock.patch.object(self.module.os, "stat", contado)
        parche.start()
        self.addCleanup(parche.stop)
        return llamadas

    def test_las_rutas_no_se_vuelven_a_armar(self):
        with mock.patch.object(
            self.module, "_candidate_context_paths", wraps=self.module._candidate_context_paths
        ) as armar:
            for _ in range(5):
                self.assertEqual(self.module.get_context_mode(), "studio")
            self.assertEqual(armar.call_count, 1)
            otro = self.base / "otro.ini"
            write_ini(otro, "client")
            os.environ[ENV_VAR] = str(otro)
            self.assertEqual(self.module.get_context_mode(), "client")
            os.environ.pop(ENV_VAR)
            self.assertEqual(self.module.get_context_mode(), "studio")

    def test_una_ruta_relativa_sigue_a_la_carpeta_actual(self):
        self.addCleanup(os.chdir, os.getcwd())
        os.environ[ENV_VAR] = "relativo.ini"
        os.chdir(str(self.base))
        self.assertEqual(self.module.get_context_mode(), "studio")
        write_ini(self.pack / "relativo.ini", "client")
        os.chdir(str(self.pack))
        self.assertEqual(self.module.get_context_mode(), "client")
        os.chdir(str(self.base.parent))

    def test_contexto_fijo_mira_los_ini_una_vez_y_despues_ve_el_cambio(self):
        write_ini(self.loose_ini, "client")
        self._envejecer(self.loose_ini)
        with self.module.fixed_context():
            llamadas = self._contar_stats()
            for _ in range(50):
                self.assertTrue(self.module.is_client_context())
            self.assertEqual(llamadas, [])
            write_ini(self.loose_ini, "studio")
            with self.module.fixed_context():
                self.assertEqual(self.module.get_context_mode(), "client")
            self.assertEqual(self.module.get_context_mode(), "client")
        self.assertEqual(self.module.get_context_mode(), "studio")

    def test_contexto_fijo_se_suelta_con_un_error_y_sirve_de_decorador(self):
        write_ini(self.loose_ini, "client")

        @self.module.fixed_context()
        def operacion():
            write_ini(self.loose_ini, "studio")
            self.assertEqual(self.module.get_context_mode(), "client")
            raise ValueError

        for _ in range(2):
            write_ini(self.loose_ini, "client")
            self.assertRaises(ValueError, operacion)
            self.assertEqual(self.module.get_context_mode(), "studio")

    def test_contexto_fijo_vale_para_las_dos_copias_y_no_para_otro_hilo(self):
        spec = importlib.util.spec_from_file_location("ctx_profile_copy", self.module.__file__)
        copia = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(copia)
        write_ini(self.loose_ini, "client")
        with self.module.fixed_context():
            write_ini(self.loose_ini, "studio")
            self.assertEqual(copia.get_context_mode(), "client")
            visto = []
            hilo = threading.Thread(target=lambda: visto.append(copia.get_context_mode()))
            hilo.start()
            hilo.join()
            self.assertEqual(visto, ["studio"])


if __name__ == "__main__":
    unittest.main()
