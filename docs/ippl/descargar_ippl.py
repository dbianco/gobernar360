#!/usr/bin/env python3
"""Descarga los PDFs de los IPPL (portalril.org) y crea un .md por seccion e indice.

Uso:
    pip install pymupdf4llm
    python descargar_ippl.py
"""
import pathlib
import re
import unicodedata
import urllib.request

BASE = "https://storage.googleapis.com/assets-portalril/contenido/"

CATALOGO = {
    "Ambiente": """
Naturaleza y Espacio Público|01KTW9MB5T745J086MBYC48ATE.pdf
Empleo Verde con Perspectiva de Género|empleo_verde_con_perspectiva_de_genero_v1_indice_preguntas_33b02f9e.pdf
Gestión Integral de los Residuos Sólidos Urbanos (GIRSU)|DocCues682f37b4d1833_ad_girsu-(1).pdf
Biodiversidad|DocCues6630fbfd04867_ad30_-biodiversidad.pdf
Transición Energética|transicion_energetica_v0_indice_preguntas_545d871d.pdf""",
    "Atención Ciudadana": """
Atención Ciudadana|DocCues67448b134a7ba_ad_atencion-ciudadana.pdf""",
    "Desarrollo Económico": """
Empleo Verde con Perspectiva de Género|empleo_verde_con_perspectiva_de_genero_v1_indice_preguntas_33b02f9e.pdf
Agricultura Familiar para el Abastecimiento Local|DocCues65fc9171dbf9c_ad25_agricultura-familiar.pdf
Ciudades del Conocimiento|DocCues653122906d529_ad22_ciudades-del-conocimiento.pdf
Desarrollo Emprendedor|DocCues65fdd1a9bc7a9_ad16_desarrollo-emprendedor.pdf
Ecosistema Agrotecnológico|DocCues65d5e860a899c_ad17_ecosistema-agrotecnologico.pdf
Ecosistemas Emprendedores Sustentables|DocCues65d5e754b94b7_ad05_-ecosistemas-emprendedores-sustentables.pdf
Estrategia Exportadora para Gobiernos Locales|DocCues653bd48087bdd_ad18_estrategia-exportadora.pdf
Herramientas para el Empleo|DocCues67ee86265c829_ad03_herramientas-para-el-empleo.pdf
Inclusión Financiera|AD15_Inclusion%20Financiera%20(1).pdf
Parques Industriales|AD28_%20Parques%20Industriales.pdf
Turismo Sostenible|DocCues655f6b52439fc_ad24_turismo-sostenible.pdf
Gestión Integral de los Residuos Sólidos Urbanos (GIRSU)|DocCues682f37b4d1833_ad_girsu-(1).pdf
Desarrollo Económico|DocCues665a12884b03c_ad36_desarrollo-economico.pdf
Desarrollo Emprendedor - Certificación|DocCues65fdd1a9bc7a9_ad16_desarrollo-emprendedor.pdf""",
    "Desarrollo Humano": """
Primera infancia|primera_infancia_v1_indice_preguntas_4f559da2.pdf
Salud Perinatal y Materno Infantil|DocCues68433455aa79a_ad-salud-perinatal-y-materno-infantil-.pdf""",
    "Desarrollo Urbano y Hábitat": """
Espacio Público|DocCues653ffd452297b_ad27_-espacio-publico.pdf
Gestión del Suelo|DocCues67ee87f877500_ad_gestion-del-suelo.pdf""",
    "Educación": """
Autodiagnóstico de Capacidades Estratégicas|01KQZF11MK3PK96WVRPFNRT6V9.pdf
Ciudades del Conocimiento|DocCues653122906d529_ad22_ciudades-del-conocimiento.pdf
Inclusión Financiera|AD15_Inclusion%20Financiera%20(1).pdf
Primera infancia|primera_infancia_v1_indice_preguntas_4f559da2.pdf
Educación|DocCues681e00362f566_ad_educacion-final.pdf""",
    "Finanzas Municipales": """
Haciendas Eficientes|01KVTTQ15151KJRWS0EPEM1H77.pdf
Compras Gubernamentales|DocCues653bd66753c2b_ad09_compras-gubernamentales.pdf
Inclusión Financiera|AD15_Inclusion%20Financiera%20(1).pdf""",
    "Gestión y Gobernanza": """
Capital humano|DocCues6749c42eda92b_ad_capital-humano.pdf
Gobierno Abierto y Acceso a la Información|DocCues6744902b09ac4_ad-gobierno-abierto.pdf
Profesionalización|DocCues673e1a30bc756_ad-profesionalizacion.pdf
Comunicación Estratégica|DocCues667c2ab2e0ac6_ad07_comunicacion-estrategica.pdf""",
    "Movilidad Urbana": """
Movilidad Urbana|01KWW7QVNW6FCAWEYGDWQ1XCQV.pdf
Seguridad Vial|01KWW7XQ1V14F78TFR4CW6TYSC.pdf""",
    "Salud": """
Atención Primaria de la Salud|DocCues66a8f9e5de9c1_ad20_atencion-primaria-de-la-salud.pdf
Salud Perinatal y Materno Infantil|DocCues68433455aa79a_ad-salud-perinatal-y-materno-infantil-.pdf""",
    "Seguridad Ciudadana": """
Seguridad Local|01KW2K9E345B8NPJGZ248HBAZK.pdf
Seguridad Vial|01KWW7XQ1V14F78TFR4CW6TYSC.pdf""",
    "Servicios públicos": """
Alumbrado Público|DocCues653c174399c29_ad13_alumbrado-publico.pdf
Gestión Eficiente de Flota de Gobiernos Locales|AD27_Gestion%20Eficiente%20de%20Flota.pdf""",
    "Transformación Digital": """
Ciudades del Conocimiento|DocCues653122906d529_ad22_ciudades-del-conocimiento.pdf
Conectividad|DocCues6890d5b100a67_ad-conectividad.pdf
Transformación Digital|DocCues67487e6c75e3d_ad_transformacion-digital.pdf
Servicios y Soluciones Digitales|DocCues6900dcd6a15a1_ad_servicios-y-soluciones-digitales.pdf.pdf
Inteligencia Artificial en Gobiernos Locales|DocCues68dd1ba12c42d_ad-inteligencia-artificial-(2).pdf""",
}


def slug(texto):
    ascii_ = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", ascii_.lower())


def entradas():
    for seccion, bloque in CATALOGO.items():
        for linea in bloque.strip().splitlines():
            indice, archivo = linea.split("|")
            yield seccion, indice, archivo


def main():
    import pymupdf4llm

    pdfs, salida = pathlib.Path("pdfs"), pathlib.Path("md")
    pdfs.mkdir(exist_ok=True)
    salida.mkdir(exist_ok=True)
    cache, errores = {}, []
    for seccion, indice, archivo in entradas():
        nombre = f"{slug(seccion)}_{slug(indice)}.md"
        try:
            if archivo not in cache:
                destino = pdfs / archivo.replace("%20", "_")
                if not destino.exists():
                    with urllib.request.urlopen(BASE + archivo, timeout=60) as r:
                        datos = r.read()
                    if not datos.startswith(b"%PDF"):
                        raise ValueError("la respuesta no es un PDF")
                    destino.write_bytes(datos)
                cache[archivo] = pymupdf4llm.to_markdown(str(destino))
            cabecera = f"# {indice}\n\n- Sección: {seccion}\n- Fuente: {BASE + archivo}\n\n---\n\n"
            (salida / nombre).write_text(cabecera + cache[archivo], encoding="utf-8")
            print("OK   ", nombre)
        except Exception as e:
            errores.append(nombre)
            print("ERROR", nombre, e)
    total = len(list(entradas()))
    print(f"\n{total - len(errores)} de {total} archivos generados en {salida.resolve()}")


if __name__ == "__main__":
    main()
