# SIGIP — Sistema Integrado de Gestión de Información Preanalítica

SIGIP es una aplicación web desarrollada en **Python y Streamlit** para organizar la información preanalítica del Laboratorio Clínico. Permite seleccionar exámenes de las áreas de Bioquímica, Hematología y Coagulación, Microbiología, Hormonas e Inmunología y Derivados; extraer datos de documentos; revisar y completar fichas técnicas; y exportarlas a Excel.

## ¿Qué permite hacer?

- Administrar exámenes, laboratorios y fichas técnicas desde una interfaz con inicio de sesión.
- Analizar PDF digitales y, en la modalidad **Óptico**, utilizar reconocimiento óptico de caracteres (OCR).
- Interpretar tablas documentales de distintas áreas y laboratorios, conservar la relación entre sus columnas y filas y presentar cada encabezado con su valor en **líneas separadas dentro del mismo campo**. La tabla final mantiene las filas compactas: el texto completo se consulta o edita con doble clic. Si una tabla escaneada pierde su estructura o resulta ambigua, SIGIP conserva el contenido para revisión del encargado en lugar de adivinar correspondencias.
- Usar perfiles de extracción asociados al laboratorio de procesamiento en Derivados (por ejemplo, Barnafi Krause y Hospital Clínico Universidad de Chile). Los parámetros se aplican a **cualquier examen** del laboratorio, no a un listado de prestaciones programadas: SIGIP interpreta encabezados y datos explícitos sin exigir que el título del documento coincida con el nombre LIS. El encargado es responsable de vincular los documentos con el examen seleccionado. Cuando un archivo agrupa varias prestaciones, se deben separar sus secciones antes de extraer datos para evitar mezclarlas.
- Avisar cuando un examen también esté registrado en otra área y evitar incorporarlo por duplicado a otra lista sin revisión.
- Editar manualmente los campos de la tabla final, incluido **Referencias**; el panel bibliográfico sigue siendo una alternativa para generar referencias.
- Consultar las fuentes institucionales cargadas: Cartera de Exámenes del CRS, Cartera de Acreditación y Normas Generales de Toma de Muestras.
- Mostrar **posibles coincidencias** entre nombres de exámenes, ordenadas de mayor a menor similitud. Se favorecen los términos específicos del examen frente a técnicas generales como PCR. **La similitud es una ayuda de búsqueda, no una equivalencia clínica ni una vinculación automática:** el encargado debe seleccionar y verificar la prestación pertinente.
- Revisar datos extraídos, resolver discrepancias eligiendo la fuente correcta, corregir campos y completar información faltante manualmente.
- Generar o actualizar fichas técnicas Excel (`.xlsx`) y conservar los registros de gestión disponibles en la aplicación.

En **Derivados**, los documentos pueden proponer datos para **Procesamiento de muestras** y **Valor crítico** cuando estos aparecen de forma explícita; se conservan las fuentes de procedencia y la revisión del encargado. En las demás áreas, ambos campos se completan manualmente. **Recepción de muestras** sigue siendo manual por defecto, con la excepción de instructivos institucionales de Derivados reconocidos por el programa. Sin datos documentados, los campos quedan vacíos y pueden completarse manualmente. SIGIP no inventa valores ni decide automáticamente qué documentos corresponden a cada examen.

## Requisitos

- **Python 3.11 o 3.12**, instalado con la opción de agregarlo al `PATH` en Windows.
- Acceso a una terminal (CMD o PowerShell) y a un navegador web.
- Para PDF escaneados: **Tesseract OCR**, con idioma español (`spa`) disponible en el `PATH`. Los PDF digitales no requieren Tesseract.

## Instalación en Windows

1. Extrae el ZIP y abre la carpeta `SIGIP`.
2. En el Explorador de archivos, escribe `cmd` en la barra de direcciones y pulsa Enter para abrir la terminal **dentro de esa carpeta**.
3. Instala las bibliotecas necesarias:

   ```powershell
   python -m pip install -r requirements.txt
   ```

4. Comprueba la integridad y compatibilidad de los archivos:

   ```powershell
   python verificar_integridad.py
   ```

5. **Solo para una instalación nueva**, crea el primer usuario de acceso:

   ```powershell
   python crear_usuarios.py --usuarios 1
   ```

6. Ejecuta la aplicación:

   ```powershell
   python -m streamlit run app.py
   ```

7. Abre la dirección que muestra la terminal (habitualmente `http://localhost:8501`). Para detener la aplicación, pulsa `Ctrl+C` en la terminal.

Si `python` no funciona en Windows, comprueba la instalación y configuración del `PATH` o prueba el comando `py` en su lugar.

## Cómo utilizar SIGIP

1. **Inicia sesión** con la cuenta creada por el encargado del sistema.
2. **Selecciona el área y el examen** que deseas trabajar. Confirma el laboratorio correspondiente.
3. **Carga o consulta las fuentes institucionales**, cuando corresponda, y vincula manualmente el examen correcto en cada cartera. Las sugerencias por similitud solo ayudan a localizar alternativas.
4. **Selecciona la modalidad de análisis**: **Digital** para extracción directa de texto, u **Óptico** para documentos escaneados e imágenes. Carga el PDF admitido; revisa los campos que el análisis indique como reconocidos.
5. **Revisa la información encontrada** en cada campo. Si has cargado varios PDF del **mismo examen**, puedes activar **«Analizar estos documentos conjuntamente para un mismo examen»**; si no, continúa con la cola individual habitual. Asegúrate de que los documentos pertenezcan a la prestación seleccionada: SIGIP no bloquea diferencias de nombres entre el documento y el LIS.
6. **Resuelve las discrepancias** entre documentos o entre un documento y una fuente institucional escogiendo **una sola fuente por campo**. No se combinan valores contradictorios. Comprueba la **Procedencia de campos documentales** para saber qué fuente quedó aplicada; también puedes corregir un campo manualmente.
7. **Revisa la tabla final**: para mantenerla compacta, los textos largos se muestran abreviados. Haz **doble clic** en un valor con **Aplicar** marcado para abrir el cuadro de edición ampliado, modificar el texto y elegir **Guardar cambios** o **Cancelar**. Si **Aplicar** está desmarcado, el doble clic abre el **valor anterior completo en modo solo lectura**, sin posibilidad de modificarlo. Se conservan los saltos de línea y las viñetas. Utiliza **Deshacer** si necesitas revertir una edición.
8. **Comprueba el contenido** antes de guardarlo y descarga la ficha técnica en Excel (`.xlsx`).

## Archivos y conservación de datos

El ZIP incluye el código del programa, configuración, recursos de funcionamiento, dependencias, herramientas de instalación y verificación, y documentación de despliegue. No incluye archivos temporales, cachés ni respaldos históricos duplicados.

**La base `base_de_datos.db` contiene información local de la instalación (incluidas cuentas y datos institucionales) y NO se incluye en el ZIP distribuible.** Si estás actualizando una instalación existente, **conserva tu base original**: no la borres ni la reemplaces por una vacía. Para utilizarla, coloca una copia de tu `base_de_datos.db` en la carpeta `SIGIP` con la aplicación detenida y mantén un respaldo seguro por separado. Si tu instalación usa archivos SQLite `-wal` o `-shm`, detén la aplicación y realiza una copia de seguridad SQLite consistente antes de moverlos; no copies solo el `.db` con la aplicación activa. En instalaciones nuevas, SIGIP crea su estructura de base local al iniciarse.

`verificar_integridad.py` verifica los módulos y sus referencias sin cambiar datos. `crear_usuarios.py` sirve para administrar usuarios desde el servidor. `recursos_iniciales/` contiene un libro de homologación usado por la aplicación. Para el despliegue con Docker y proxy, consulta `DOCKER_CRS.md` y los ejemplos en `despliegue/`.

**Seguridad:** conserva las credenciales y la base de datos fuera de repositorios públicos, comparte las fichas técnicas solo con personal autorizado y revisa la información antes de usarla clínicamente.
