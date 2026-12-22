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
        self.assertEqual(self.module.get_backend_mode(), "pipesync")

    def test_write_backend_mode_usa_lf_y_bloquea_ini_suelto_sin_context_en_client(self):
        # En studio escribe con LF y reemplazo atomico
        written = self.module.write_backend_mode("shotsync", ini_path=self.loose_ini)
        raw_bytes = written.read_bytes()
        self.assertNotIn(b"\r\n", raw_bytes)
        self.assertIn(b"provider = ShotSync", raw_bytes)

        # En client (solo marca del build) bloquea escribir INI suelto sin [Context]
        self.loose_ini.unlink()
        write_ini(self.build_marker, "client")
        with self.assertRaises(ValueError):
            self.module.write_backend_mode("pipesync", ini_path=self.loose_ini)
        self.assertFalse(self.loose_ini.exists())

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
            self.assertEqual(self.module.get_backend_mode(), "pipesync")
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

    def test_el_backend_del_ini_se_ve_al_cambiarlo(self):
        with mock.patch.object(self.module, "_has_local_shotsync_db", return_value=False):
            self.loose_ini.write_text("[Backend]\nprovider = ShotSync\n", encoding="utf-8")
            self._envejecer(self.loose_ini)
            self.assertEqual(self.module.get_backend_mode(), "shotsync")
            self.assertEqual(self.module.get_backend_mode(), "shotsync")
            # "ShotSync" y "PipeSync" tambien miden lo mismo.
            self.module.write_backend_mode("pipesync", ini_path=self.loose_ini)
            self.assertEqual(self.module.get_backend_mode(), "pipesync")

    def test_shotsync_json_solo_se_lee_si_ninguna_ruta_fija_tiene_la_base(self):
        consultadas = []

        def existe_la_primera(path):
            consultadas.append(path)
            return len(consultadas) == 1

        self.assertTrue(self.module._has_local_shotsync_db(exists=existe_la_primera))
        self.assertEqual(len(consultadas), 1)
        self.assertFalse(any(p.endswith("ShotSync.json") for p in consultadas))

        consultadas[:] = []
        self.assertFalse(self.module._has_local_shotsync_db(exists=lambda p: consultadas.append(p) or False))
        if sys.platform == "win32":
            self.assertTrue(any(p.endswith("ShotSync.json") for p in consultadas))


if __name__ == "__main__":
    unittest.main()
