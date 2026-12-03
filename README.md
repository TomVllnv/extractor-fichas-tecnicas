# SIGIP — Sistema Integrado de Gestión de Información Preanalítica

SIGIP es una aplicación web para el Laboratorio Clínico que permite extraer, organizar, revisar y actualizar la información técnica y preanalítica de sus exámenes. Su propósito es facilitar la elaboración y el mantenimiento de fichas técnicas, centralizar las fuentes documentales y conservar la trazabilidad de los cambios.

Está desarrollada en Python y Streamlit. Se ejecuta en un computador o servidor y se utiliza desde un navegador web. La instalación local no requiere contratar una API de inteligencia artificial ni disponer de una cuenta en Streamlit Cloud. Los documentos se procesan en el equipo donde se ejecuta la aplicación.

## 1. Qué hace SIGIP

El programa trabaja con cinco áreas: Bioquímica, Hematología y coagulación, Microbiología, Hormonas e inmunología y Derivados. Permite:

- Administrar los exámenes de cada área y seleccionar la prestación sobre la que se trabajará.
- Extraer información de fichas técnicas, insertos, manuales e instructivos en PDF, mediante lectura directa de texto (**Digital**) o reconocimiento óptico de caracteres (**Óptico**).
- Aplicar reglas de extracción propias de cada área y, en Derivados, perfiles asociados al laboratorio de procesamiento seleccionado.
- Consultar la Cartera de Exámenes del CRS, la Cartera de Acreditación, las Normas Generales de Toma de Muestras y los libros de homologación de test.
- Proponer datos para los campos de una ficha, comparar discrepancias entre fuentes, identificar la procedencia de cada valor y construir referencias bibliográficas en un formato similar a APA 7.
- Revisar, modificar o descartar las propuestas antes de guardar; conservar las fichas compartidas, descargar el Excel consolidado y consultar el historial de modificaciones y actividad.
- Convertir un Excel importado a otros formatos mediante una pestaña independiente.

SIGIP es una herramienta de apoyo documental, no un sistema que valida clínicamente los resultados ni decide qué examen corresponde a un PDF. El encargado elige los documentos y el examen; también debe revisar los datos antes de aprobarlos. La extracción puede ser incompleta por diferencias de formato, calidad de escaneo o ambigüedad documental.

## 2. Antes de instalar

### Qué contiene el ZIP y qué debe conseguir el usuario

El ZIP contiene el código, archivos de configuración, recursos gráficos, dependencias, léxico de OCR, un libro de homologación de Hematología y herramientas de verificación y despliegue. **La base `base_de_datos.db`, las plantillas y carteras almacenadas en ella, las cuentas y las contraseñas no se distribuyen con el programa.**

Para una instalación existente se requiere una copia consistente y autorizada de la base de datos. Para una instalación nueva se requieren las plantillas Excel de las áreas que se utilizarán y las fuentes institucionales correspondientes. La aplicación puede iniciarse sin esos documentos, pero la elaboración de fichas requiere una plantilla y un catálogo de exámenes del área.

### Requisitos para un computador Windows

- Python 3.12 de 64 bits (recomendado; corresponde a la versión base del Dockerfile). También se contempla Python 3.11.
- Navegador web actualizado, como Edge, Chrome o Firefox.
- Permisos de instalación y escritura en la carpeta de trabajo, y acceso a Internet durante la instalación de dependencias.
- Tesseract OCR con datos lingüísticos en español para utilizar el motor de lectura óptica preferente. RapidOCR se incluye como motor alternativo entre las dependencias de Python.

La instalación local no requiere Docker, Git, un editor de código ni la publicación de SIGIP en Internet. El despliegue en un servidor Linux mediante Docker se describe en la sección 8.

## 3. Instalación en Windows, paso a paso

Los comandos de esta sección deben ejecutarse en **Símbolo del sistema (CMD)**, no en la consola interactiva de Python ni en el navegador. Se debe pulsar Enter después de cada comando y comprobar que termine correctamente antes de continuar.

### Paso 1. Instalar Python

1. Acceder a <https://www.python.org/downloads/> y descargar Python 3.12 para Windows de 64 bits desde el listado de versiones.
2. Ejecutar el instalador y marcar **Add python.exe to PATH**, si se ofrece esa opción.
3. Abrir CMD mediante `Windows + R`, escribir `cmd` y pulsar Enter.
4. Comprobar la instalación:

```bat
python --version
```

El comando debe mostrar `Python 3.12.x` o `Python 3.11.x`. Si `python` no se reconoce, ejecutar `py -3.12 --version` (o `py -3.11 --version`, según la versión instalada). Si ninguno funciona, comprobar la instalación y abrir una nueva terminal.

### Paso 2. Descomprimir SIGIP y abrir su carpeta

1. Hacer clic derecho sobre el ZIP y seleccionar **Extraer todo**.
2. Ubicar la carpeta extraída `SIGIP` en un directorio local con permisos de escritura, por ejemplo, dentro de Documentos. No se debe ejecutar la aplicación desde el interior del ZIP ni utilizar una carpeta de red para la base SQLite.
3. Abrir la carpeta `SIGIP` en el Explorador de archivos y comprobar que contiene `app.py`, `README.md` y `requirements.txt`.
4. Escribir `cmd` en la barra de direcciones del Explorador y pulsar Enter. La terminal se abrirá en esa carpeta.
5. Ejecutar `dir app.py requirements.txt` para comprobar la ubicación de trabajo.

### Paso 3. Crear un entorno e instalar las dependencias

Ejecutar:

```bat
python -m venv .venv
```

Si se utiliza el lanzador `py`, ejecutar `py -3.12 -m venv .venv` (o la versión 3.11). El entorno virtual `.venv` permite instalar las bibliotecas de SIGIP de manera independiente de otros programas.

Activar el entorno e instalar las dependencias:

```bat
.venv\Scripts\activate.bat
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip install tzdata
python -m pip check
```

La indicación `(.venv)` al inicio de la línea de CMD identifica el entorno activo. `pip` instala las bibliotecas de `requirements.txt`; `tzdata` proporciona los datos de la zona horaria America/Santiago cuando no están disponibles en Windows. El último comando comprueba la compatibilidad de las dependencias instaladas.

### Paso 4. Preparar el reconocimiento óptico (OCR)

Para utilizar Tesseract en la modalidad Óptica se requiere instalar el ejecutable del sistema, además de la biblioteca Python `pytesseract`.

1. Consultar <https://tesseract-ocr.github.io/tessdoc/Installation.html> y utilizar el instalador de Windows indicado en la documentación o autorizado por Informática.
2. Incluir los datos lingüísticos de español (`spa`).
3. Si el instalador no configura PATH, acceder a **Editar las variables de entorno del sistema > Variables de entorno**, seleccionar `Path` del usuario, pulsar **Editar > Nuevo** y agregar la carpeta que contiene `tesseract.exe` (habitualmente `C:\Program Files\Tesseract-OCR`), conservando las entradas existentes.
4. Cerrar CMD, abrir una nueva terminal desde `SIGIP` y ejecutar:

```bat
.venv\Scripts\activate.bat
tesseract --version
tesseract --list-langs
```

La lista de idiomas debe incluir `spa`. En caso contrario, comprobar la presencia de `spa.traineddata` en el directorio de datos utilizado por Tesseract. RapidOCR puede utilizarse como motor alternativo cuando Tesseract no está disponible. Los PDF digitales con texto utilizable no requieren el ejecutable de Tesseract.

### Paso 5. Verificar los archivos

```bat
python verificar_integridad.py
```

El resultado esperado es `CORRECTO`. La comprobación valida la presencia de archivos, sus hashes, la sintaxis y la compatibilidad estática entre módulos. Las modificaciones de código o configuración producen diferencias de hash. La verificación no sustituye las pruebas funcionales de la aplicación.

### Paso 6. Preparar la base de datos y el acceso

**Instalación existente:** con SIGIP detenido, situar una copia consistente y autorizada de `base_de_datos.db` junto a `app.py`, salvo que se haya configurado otra ruta. Conservar un respaldo independiente y utilizar las cuentas existentes. No sustituir una base institucional por una base vacía.

**Instalación nueva:** ejecutar desde CMD, con el entorno virtual activo:

```bat
python crear_usuarios.py --usuarios 1
```

Completar los datos solicitados:

- **Usuario de acceso:** `ADMIN`, para la cuenta administradora inicial.
- **Nombre visible en historial:** nombre del responsable autorizado.
- **Contraseña:** clave privada de al menos 12 caracteres.
- **Repetir contraseña:** confirmación de la clave. Los caracteres no se muestran en la terminal.

Al finalizar se muestra `Cuenta creada/actualizada: ADMIN`. El inicio de SIGIP completa las estructuras de la base SQLite. Las cuentas de los encargados deben ser individuales y pueden administrarse desde la interfaz con la cuenta ADMIN.

## 4. Cómo ejecutar y cerrar SIGIP

Desde la carpeta `SIGIP`, con el entorno virtual activo, ejecutar:

```bat
python -m streamlit run app.py --server.address 127.0.0.1
```

La aplicación se abre en el navegador. Si no se inicia automáticamente, acceder a `http://localhost:8501` o a la dirección local indicada en CMD. El argumento `--server.address 127.0.0.1` restringe el acceso al propio equipo.

Iniciar sesión con las credenciales configuradas en el paso 6. CMD debe permanecer abierto durante el uso de SIGIP. Cerrar el navegador no detiene el servidor. Para finalizar, guardar las modificaciones necesarias y pulsar `Ctrl+C` en CMD.

**Inicio en sesiones posteriores:** abrir CMD desde la carpeta `SIGIP` y ejecutar:

```bat
.venv\Scripts\activate.bat
python -m streamlit run app.py --server.address 127.0.0.1
```

No se requiere repetir la instalación. Si no es posible activar el entorno, se puede ejecutar directamente `.venv\Scripts\python.exe -m streamlit run app.py --server.address 127.0.0.1` desde la misma carpeta.

## 5. Cómo utilizar SIGIP

### 5.1. Configuración inicial desde la interfaz

En una instalación existente se debe comprobar la disponibilidad de usuarios, plantillas y fuentes. En una instalación nueva se deben incorporar los recursos siguientes:

1. Iniciar sesión como ADMIN. En el menú lateral **Base de datos**, abrir el apartado del área correspondiente, cargar el libro de fichas `.xlsx`, revisar las hojas reconocidas, pulsar **Guardar [área] en Base de Datos** y confirmar. Repetir para las áreas necesarias.
2. Utilizar libros compatibles: una hoja por examen, con etiquetas en la columna A y valores en B. El catálogo emplea los nombres de las hojas o, en Derivados y Hormonas e inmunología, el nombre LIS de B2 cuando está disponible. Se puede limitar el catálogo sin eliminar las restantes hojas del libro.
3. En **Cartera de exámenes y acreditación**, seleccionar la pestaña correspondiente, cargar el Excel institucional, comprobar la hoja, los encabezados y las columnas detectadas, y confirmar el guardado. La selección puede ajustarse manualmente.
4. En **Homologación de test**, cargar el Excel del área. Para Hematología se puede incorporar el recurso de `recursos_iniciales/` mediante confirmación. En **Normas generales de toma de muestras**, cargar el documento `.docx` o `.pdf`, revisar la propuesta y confirmar.
5. En **Administrar usuarios**, registrar las cuentas individuales. Los catálogos de laboratorios de procesamiento y los responsables consignados en las fichas se administran desde sus controles respectivos y son independientes de las cuentas de acceso.

La sustitución de plantillas y fuentes compartidas requiere revisión previa y respaldo de la base de datos.

### 5.2. Extraer información de un examen

1. Seleccionar el área de laboratorio. En **Extraer información desde un PDF**, abrir **Administrar exámenes**, elegir la prestación y pulsar **Usar examen**. Revisar cualquier advertencia de pertenencia a otra área.
2. Seleccionar **Digital** para PDF con texto seleccionable u **Óptico** para documentos escaneados o con imágenes. Se admiten archivos `.pdf`; las imágenes independientes deben convertirse previamente a PDF. El OCR se realiza en la modalidad Óptico.
3. Cargar hasta cinco PDF. El procesamiento predeterminado se realiza individualmente en cola. Cuando todos los documentos corresponden a una misma prestación, se puede activar **Analizar estos documentos conjuntamente para un mismo examen**.
4. En Derivados, seleccionar el **Laboratorio de procesamiento**, que determina el perfil documental aplicable. Las demás áreas utilizan el laboratorio del CRS. Seleccionar los encargados de actualización y autorización, cuando corresponda.
5. Revisar las fuentes institucionales y seleccionar las prestaciones correspondientes en las carteras. Las sugerencias de similitud facilitan la búsqueda, pero no sustituyen la selección del encargado. Las fuentes institucionales son opcionales en Óptico.
6. Pulsar **Analizar documento** y revisar los campos reconocidos. **Ver texto bruto extraído** permite consultar el resultado de lectura. Sin PDF, se puede omitir el análisis y generar la ficha a partir de las fuentes institucionales disponibles.
7. La diferencia entre el título documental y el nombre LIS no impide analizar una ficha individual asignada por el encargado. En documentos con múltiples prestaciones, se debe revisar la delimitación de secciones y atender los avisos correspondientes.

### 5.3. Revisar los campos y las fuentes

La ficha contiene 24 campos. Sus etiquetas pueden variar ligeramente según el área:

| Campo | Qué representa |
|---|---|
| Código | Identificador institucional del examen. No se reemplaza automáticamente por un código externo. |
| Nombre LIS | Nombre de la prestación seleccionada en SIGIP. |
| Laboratorio de procesamiento | Laboratorio que realiza la prestación. |
| Recepción de muestras | Indicaciones y requisitos de recepción. |
| Procesamiento de muestras | Preparación o tratamiento de la muestra. |
| Plazo entrega resultados | Tiempo documentado para informar resultados. |
| Preparación del paciente | Requisitos previos a la obtención de la muestra. |
| Procedimiento de toma de muestras | Instrucciones para obtenerla. |
| Muestra requerida y recipiente | Material biológico, volumen y contenedor. |
| Rotulación | Requisitos de identificación de la muestra. |
| Estabilidad de la muestra | Condiciones y tiempos de conservación. |
| Condiciones de envío al Laboratorio | Requisitos de transporte y envío. |
| Criterios de rechazo | Situaciones documentadas que impiden aceptar una muestra. |
| Método de procesamiento | Técnica o método analítico. |
| Test incluidos | Pruebas que componen una prestación o panel. |
| Valores de referencia | Intervalos y categorías de referencia. |
| Valor crítico | Umbral, resultado crítico o indicación explícita equivalente. |
| Límite de detección | Capacidad de detección declarada. |
| Equipamiento utilizado | Instrumentos o equipos identificados. |
| Información clínica | Finalidad, descripción o utilidad clínica documentada. |
| Referencias | Fuentes bibliográficas de la ficha. |
| Actualizado por | Responsable de actualización. |
| Fecha actualización | Fecha de actualización de la ficha. |
| Autorizado por | Responsable de autorización. |


Recepción de muestras, Procesamiento de muestras y Valor crítico son de ingreso manual en las cuatro áreas internas. En Derivados, Procesamiento de muestras y Valor crítico admiten propuestas documentales explícitas; Recepción de muestras admite propuestas en los perfiles que contemplan dicha extracción. Los datos ausentes pueden dejarse en blanco. Un intervalo de referencia no constituye por sí mismo un valor crítico.

- **Comparar y resolver discrepancias:** seleccionar una única fuente por campo cuando existan valores contradictorios.
- **Procedencia de campos documentales:** consultar las fuentes disponibles y la utilizada. Los valores anteriores o manuales no se atribuyen automáticamente a un PDF.
- **Referencias:** revisar las opciones de solo PDF técnico o todas las fuentes utilizadas. La referencia se construye a partir de autor, título, fecha y versión documentados, incluidos los membretes pertinentes. Se admite la edición manual.
- **Tabla final:** con Aplicar marcado, hacer doble clic en el valor para abrir el editor ampliado; utilizar **Guardar cambios** o **Cancelar**. Con Aplicar desmarcado, el valor anterior se conserva y se visualiza en modo de solo lectura mediante doble clic.
- **Formato y edición:** las tablas reconocidas se representan verticalmente dentro del campo, manteniendo encabezados, valores, viñetas y saltos de línea. La vista abreviada mantiene las filas compactas. Las estructuras ambiguas requieren revisión. **Deshacer** o `Ctrl+Z` permiten revertir ediciones de la propuesta.

### 5.4. Guardar y exportar

**Descargar Excel consolidado (.xlsx)** genera una copia sin actualizar SQLite. **Actualizar en base de datos** almacena los cambios en la ficha compartida, previa revisión y confirmación. Las discrepancias pendientes deben resolverse antes de actualizar.

En el procesamiento por cola, los controles de avance y omisión permiten continuar con los documentos restantes. Antes de cambiar de examen o cerrar sesión se deben guardar o descargar los datos necesarios.

La pestaña **Exportar a otro formato** permite cargar un archivo `.xlsx` y descargarlo en XLSX, CSV, XLS, JSON o XML. En CSV se debe seleccionar la hoja. Esta función es independiente del análisis de PDF; las características conservadas dependen del formato de salida. La pestaña **Guía básica para usuario** contiene instrucciones complementarias.

## 6. Cómo configurar parámetros de extracción

Los parámetros configurables de Derivados se almacenan en **`perfiles_derivados.json`**. Las equivalencias de encabezados de los perfiles compatibles pueden modificarse sin editar `app.py`.

1. Detener SIGIP mediante `Ctrl+C` en CMD y respaldar el JSON fuera de la carpeta de trabajo.
2. Abrir `perfiles_derivados.json` en un editor de texto. Conservar UTF-8, la sintaxis JSON y el objeto raíz `version`/`perfiles`.
3. Localizar el perfil cuyo arreglo `laboratorios` contiene el nombre seleccionado en SIGIP. `id` identifica el perfil; `senales_documentales` y `senales_minimas` contribuyen a identificar el formato. Los parámetros no deben depender del nombre de un examen concreto.
4. Para `ficha_etiqueta_valor`, registrar las equivalencias en `etiquetas`, con el encabezado de origen como clave y el campo de destino como valor. Ejemplo: `"Utilidad clínica": "Información clínica"`.
5. Para `instructivo_institucional`, configurar rótulos alternativos en `encabezados`, mediante una clave de campo y una lista de encabezados. Ejemplo: `"Información clínica": ["Finalidad del examen"]`. Conservar las equivalencias de `etiquetas`.
6. Para fichas con `"motor": "tramite_tabular"`, configurar `etiquetas`. Los destinos internos `@muestra`, `@volumen` y `@recipiente` se integran en Muestra requerida y recipiente; `@titulo` identifica el trámite y `@administrativo` delimita información no clínica.
7. Para incorporar un laboratorio con estructura equivalente, copiar un perfil compatible, asignar un `id` único, configurar sus alias en `laboratorios`, señales y encabezados, y guardar el archivo. Los alias deben identificar a la institución correspondiente.
8. Abrir CMD en `SIGIP`, activar el entorno y comprobar la sintaxis, la carga de perfiles y las pruebas:

```bat
.venv\Scripts\activate.bat
python -m json.tool perfiles_derivados.json > nul
python -c "import derivados_perfiles as p; print([x['id'] for x in p.perfiles()])"
python -m unittest discover -s tests -q
```

9. Reiniciar SIGIP y comprobar documentos representativos del laboratorio configurado y de otros laboratorios. Revisar campos, procedencias y discrepancias en un entorno de pruebas. Si se detectan fallos, restaurar el JSON respaldado y reiniciar.

Los motores de lectura se implementan en Python. Las estructuras documentales no contempladas pueden requerir ajustes en `derivados_adaptativo.py`, `derivados_estructurado.py`, `instructivos_institucionales.py` o `isp_extraccion.py`. Las áreas internas utilizan sus propios módulos de extracción. Los cambios de configuración modifican los hashes del manifiesto y requieren validación antes de su distribución.

## 7. Archivos y carpetas del programa

Los archivos se organizan por función. `app.py` es el punto de entrada e importa los módulos necesarios. Los archivos de configuración cuyo nombre comienza con punto también forman parte del programa y deben conservarse.

### Aplicación, extracción y procesamiento

| Archivo | Para qué sirve |
|---|---|
| `app.py` | Punto de entrada de Streamlit. Contiene la interfaz, el flujo de análisis, la revisión, la consolidación de campos, los diálogos de discrepancias, las opciones de guardado y exportación. |
| `bioquimica_extraccion.py` | Reglas específicas de extracción de metódicas de Bioquímica. |
| `hematologia_extraccion.py` | Parámetros de Hematología y coagulación, incluidos intervalos y límite de detección. |
| `microbiologia_extraccion.py` | Encabezados, límites de secciones y reglas específicas de Microbiología. |
| `hormonas_extraccion.py` | Reglas independientes de Hormonas e inmunología. |
| `derivados_extraccion.py` | Punto de acceso al extractor de Derivados y equivalencias generales de campos. |
| `derivados_adaptativo.py` | Selecciona perfiles y delimita fichas o secciones documentales en Derivados. |
| `derivados_estructurado.py` | Interpreta tablas y pares de etiqueta-valor de fichas de laboratorios derivados. |
| `derivados_perfiles.py` | Carga, valida y selecciona las configuraciones del JSON según el laboratorio y el formato documental. |
| `perfiles_derivados.json` | Configuración editable de nombres de laboratorios, señales, equivalencias y perfiles de Derivados. |
| `instructivos_institucionales.py` | Motor de lectura de instructivos institucionales, como los del Hospital Clínico Universidad de Chile. |
| `isp_extraccion.py` | Motor de lectura de fichas de trámites tabulares (como ISP), con equivalencias tomadas del perfil. |
| `extraccion_compartida.py` | Funciones comunes de extracción, delimitación de secciones y tratamiento de campos manuales. |
| `manuales_procedimiento.py` | Busca apartados y fragmentos explícitos de manuales de procedimiento. |
| `deteccion_pdf.py` | Inspecciona si un PDF contiene páginas escaneadas o sin texto; no ejecuta OCR. |
| `ocr_documentos_escaneados.py` | Ejecuta Tesseract cuando está disponible y utiliza RapidOCR como alternativa; reconstruye líneas del reconocimiento óptico. |
| `lenguaje_ocr.py` | Corrección conservadora de espacios perdidos y errores de lectura; utiliza el léxico español incluido. |
| `formato_tablas.py` | Convierte estructuras tabulares reconocidas a texto vertical con encabezados y valores relacionados. |
| `equipamientos.py` | Compara modelos de equipamiento sin confundir identificadores similares. |

### Fuentes, base de datos y revisión

| Archivo | Para qué sirve |
|---|---|
| `cartera_crs.py` | Recupera áreas y datos de la Cartera del CRS y ayuda a buscar coincidencias entre prestaciones. |
| `coincidencias_ui.py` | Define colores y estilos de las sugerencias por similitud, sin cambiar su puntuación. |
| `fuentes_documentales.py` | Administra fuentes institucionales y sus índices, incluida la Cartera de Acreditación y Normas Generales. |
| `homologacion_tests.py` | Gestiona el Excel de homologación por área para el campo Test incluidos. |
| `importacion_excel.py` | Inspecciona y valida Excel institucionales; permite elegir hojas y columnas. |
| `compatibilidad_excel.py` | Revisa la compatibilidad de los libros generados y sus cadenas de texto enriquecido para evitar errores de apertura. |
| `referencias_apa.py` | Identifica datos bibliográficos verificables y construye referencias en texto y formatos con cursiva. |
| `procedencia_campos.py` | Relaciona el valor propuesto o seleccionado de cada campo con sus fuentes documentales. |
| `revision_valores.py` | Separa el valor anterior, el nuevo y la selección de Aplicar para conservar los datos originales. |
| `historial_tabla.py` | Gestiona el historial temporal de ediciones y las acciones de Deshacer de la tabla de revisión. |
| `cola_fichas.py` | Maneja el avance y la omisión de documentos PDF en cola, sin guardar por sí solo en SQLite. |
| `interfaz_fluida.py` | Controla interacciones visuales y conservación del desplazamiento de la interfaz. |
| `gestion_compartida.py` | Gestiona SQLite, usuarios, permisos, auditoría, respaldos y control de modificaciones concurrentes. |
| `crear_usuarios.py` | Crea o actualiza cuentas desde la terminal y permite desactivarlas sin eliminar el historial. |
| `registro_usuarios_login.py` | Autoriza el alta de encargados desde la pantalla de acceso mediante una cuenta administradora. |

### Configuración, recursos y despliegue

| Archivo | Para qué sirve |
|---|---|
| `README.md` | Manual de instalación, uso, mantenimiento y archivos. |
| `requirements.txt` | Dependencias Python instaladas por `pip`, entre ellas Streamlit, pandas, openpyxl, PyMuPDF, Pillow, RapidOCR y pytesseract. |
| `packages.txt` | Dependencias de sistema Linux para bibliotecas gráficas y Tesseract con español; no es un archivo de pip ni se ejecuta en Windows. |
| `.streamlit/config.toml` | Configura la apariencia y colores de los temas claro y oscuro. |
| `CRSCO.png` | Logo institucional mostrado por la aplicación. |
| `Pestaña.png` | Icono de la pestaña del navegador. |
| `recursos_iniciales/Homologacion_de_test.xlsx` | Libro incluido de homologación de Hematología; puede incorporarse desde la interfaz con confirmación. |
| `recursos_iniciales/lexico_ocr_es.txt.gz` | Vocabulario comprimido en español que ayuda a separar palabras pegadas por OCR. No debe descomprimirse manualmente para ejecutar SIGIP. |
| `recursos_iniciales/ORIGEN_LEXICO_OCR.txt` | Identifica el origen y la licencia del léxico utilizado. |
| `integridad_sigip.json` | Manifiesto de hashes SHA-256 para la verificación de los archivos del programa. |
| `verificar_integridad.py` | Comprueba la presencia, hashes, sintaxis y compatibilidad estática entre módulos. No modifica la base. |
| `.gitignore` | Indica a Git qué archivos locales, bases, claves y cachés deben excluirse del repositorio. |
| `.dockerignore` | Excluye archivos sensibles e innecesarios de la imagen Docker. |
| `.env.example` | Ejemplo opcional de configuración de dirección y puerto de Docker Compose, sin claves reales. |
| `Dockerfile` | Define la imagen Linux de Python, bibliotecas, Tesseract, usuario no privilegiado y ejecución de Streamlit. |
| `compose.yaml` | Define el servicio Docker, puerto, volumen persistente, variables de entorno y restricciones de seguridad. |
| `DOCKER_CRS.md` | Guía complementaria para despliegue y operación institucional con Docker.  |
| `despliegue/importar_base_existente.py` | Importa una base SQLite consistente al volumen de Docker; se niega a sobrescribir una base existente. |
| `despliegue/nginx-ejemplo.conf` | Ejemplo de proxy inverso para que TI configure el acceso institucional mediante HTTPS. |

### Pruebas automatizadas (`tests/`)

Estos archivos sirven para detectar regresiones tras modificar el programa. No son documentos que se carguen en SIGIP ni son necesarios para el trabajo diario del encargado. Cada nombre de la tabla corresponde a un archivo dentro de `tests/`.

| Archivo | Qué comprueba |
|---|---|
| `browser_modal_unificado.py` | Prueba del modal editable/de solo lectura en Chromium mediante Playwright, sin sesión institucional. |
| `test_coincidencias.py` | Orden y relevancia de sugerencias de coincidencia entre exámenes. |
| `test_derivados_procesamiento_criticos.py` | Extracción explícita de Procesamiento de muestras y Valor crítico en Derivados. |
| `test_discrepancias.py` | Selección de una sola fuente, sin combinación de valores contradictorios. |
| `test_espacios_ocr_procedencia_derivados.py` | Corrección de espacios OCR y procedencias de campos documentales de Derivados. |
| `test_estabilidad_tablas_vertical.py` | Matrices de estabilidad, celdas vacías y correspondencia de temperaturas y valores. |
| `test_etiquetas_multilinea_pdf.py` | Encabezados partidos en líneas, delimitación de páginas y recuperación de títulos. |
| `test_formato_tablas_todas_areas.py` | Presentación vertical de estructuras tabulares en campos y áreas distintas. |
| `test_hospital_uchile_area_edicion.py` | Perfil de la Universidad de Chile, control de área, edición y discrepancias. |
| `test_informacion_clinica_derivados.py` | Extracción de Información clínica desde tablas digitales y texto OCR. |
| `test_instructivo_optico_vinetas.py` | Extracción de instructivos escaneados y conservación de viñetas. |
| `test_isp_tramites.py` | Selección y extracción mediante el perfil ISP, separación de prestaciones y variantes de campos. |
| `test_modalidades.py` | Modalidades Digital y Óptico, compatibilidad de sesión y aviso de campos reconocidos. |
| `test_ocr_vinetas_espacios_generales.py` | Reconstrucción de viñetas y separación de palabras unidas sin reglas por examen. |
| `test_perfil_institucional_general.py` | Reutilización de perfiles de instructivos con distintos exámenes. |
| `test_perfiles_configurables.py` | Cambios de equivalencias y encabezados desde JSON sin editar los motores Python. |
| `test_procedencia_conjunta.py` | Análisis conjunto, atribución de fuentes y conservación de procedencias. |
| `test_procedencia_valores_finales.py` | Procedencia tras la limpieza de texto o selección de fuentes distintas de la prioritaria. |
| `test_referencias_apa_fluida.py` | Formato fluido de referencias y recuperación de títulos y autores documentados. |
| `test_referencias_membretes.py` | Recuperación bibliográfica de membretes relevantes sin inventar fechas o autores. |
| `test_referencias_recuperacion_documental.py` | Títulos reales en carteras Excel y PDF, incluidas celdas combinadas. |
| `test_referencias_sin_titulos_inferidos.py` | Prevención de títulos y autores inferidos a partir de nombres de archivo o metadatos sin respaldo. |
| `test_saltos_tablas_transversales.py` | Saltos de línea tabulares con distintos separadores y conservación de valores. |
| `test_seleccion_manual_sin_filtro_nombre.py` | Respeto de la selección manual y separación de documentos con varias prestaciones. |
| `test_tablas_compactas_y_espacios.py` | Altura compacta, texto íntegro y normalización de espacios de tablas. |
| `test_tablas_estructurales_generales.py` | Reconstrucción de columnas, grupos y encabezados de tablas diversas. |
| `test_valor_anterior_solo_lectura.py` | Protección del valor anterior y uso del cuadro unificado de edición/consulta. |
| `test_valores_referencia_verticales.py` | Reconstrucción de intervalos de referencia aplanados, como las tablas de Redlab. |
| `test_vinculacion_instructivos_lis.py` | Denominaciones y abreviaturas LIS en instructivos. |
| `test_vinetas_e_valor_critico.py` | Reconstrucción de marcadores confundidos con «e» y detección de valor crítico. |

## 8. Despliegue en un servidor institucional (opcional, para Informática)

El despliegue institucional permite acceder a SIGIP desde otros equipos de la red sin instalar Python en cada estación. Se requiere un servidor autorizado con Docker Engine y Docker Compose v2 en Linux, almacenamiento persistente y un acceso de red configurado por Informática.

Para una **instalación nueva sin base de datos existente**, ejecutar desde una terminal del servidor en la carpeta `SIGIP`:

```bash
docker compose build
docker compose run --rm --no-deps --user 0 --cap-add CHOWN --cap-add FOWNER herramienta sh -c 'chown -R 10001:10001 /datos && chmod 700 /datos'
docker compose run --rm --no-deps herramienta python crear_usuarios.py --usuarios 1
docker compose up -d
docker compose ps
```

La cuenta administradora inicial debe identificarse como `ADMIN`. La base SQLite se almacena en `/datos/base_de_datos.db`, dentro del volumen persistente `laboratorio_datos`.

**Migración de una base existente:** seguir el procedimiento de `DOCKER_CRS.md`, utilizando `despliegue/importar_base_existente.py` con la aplicación detenida y antes de crear cuentas o iniciar el servicio. El importador comprueba la integridad de la base de origen y de la copia, y evita sobrescribir una base existente. Después de la importación, comprobar el acceso con las cuentas existentes y la disponibilidad de plantillas y fuentes institucionales.

Docker Compose publica por defecto `127.0.0.1:8501` únicamente en el servidor. El acceso desde la red institucional debe realizarse mediante un proxy HTTPS administrado por Informática. No se debe exponer directamente el puerto 8501 a Internet ni compartir el archivo SQLite entre instancias mediante SMB/NFS. Se deben conservar el proyecto Compose y el volumen de datos durante el mantenimiento. El comando `docker compose down -v` elimina volúmenes y no debe utilizarse sobre una instalación con datos.

Para comprobar el servicio:

```bash
docker compose ps
docker compose logs --tail=80 herramienta
docker compose exec herramienta tesseract --list-langs
```

En el servidor, acceder a `http://127.0.0.1:8501`. Los equipos remotos deben utilizar la URL HTTPS institucional. Los procedimientos de operación, seguridad y validación del despliegue se detallan en `DOCKER_CRS.md`.

## 9. Datos, respaldos y mantenimiento

La aplicación genera o utiliza los siguientes archivos locales, que no se incluyen en el ZIP:

| Archivo o carpeta | Función |
|---|---|
| `base_de_datos.db` | Base SQLite con cuentas (contraseñas derivadas mediante hash), catálogos, plantillas, fuentes y trazabilidad. Por defecto se crea junto a `app.py`. |
| `base_de_datos.db-wal` / `base_de_datos.db-shm` | Archivos auxiliares de SQLite durante su funcionamiento. No deben eliminarse ni separarse de una base activa. |
| `respaldos/` | Ubicación predeterminada de copias gestionadas por la aplicación. No sustituye un respaldo externo. |
| `.venv/` | Entorno virtual y dependencias de la instalación local. Se crea durante la instalación. |
| `__pycache__/` y `*.pyc` | Cachés de Python que se generan durante la ejecución. |
| `.env` | Configuración local opcional de Docker Compose. No se requiere para la instalación local en Windows. |

`HERRAMIENTA_DB_PATH` configura la ruta de la base y `HERRAMIENTA_BACKUP_DIR` la de los respaldos. En ausencia de estas variables se utilizan las ubicaciones predeterminadas. La base, las copias de seguridad, las credenciales y los documentos institucionales deben mantenerse fuera de repositorios públicos y tratarse en entornos autorizados.

### Actualizar el programa sin perder información

1. Guardar las fichas en revisión y detener SIGIP. Comprobar que no existan procesos escribiendo en la base.
2. Realizar una copia consistente de SQLite y conservar un respaldo independiente. Si existe un WAL activo, utilizar el mecanismo de respaldo de SQLite; no copiar únicamente el archivo `.db` de una base activa.
3. Respaldar el código y los perfiles personalizados.
4. Descomprimir el paquete en una carpeta limpia, conservar la base respaldada o configurar su ruta bajo supervisión autorizada, y revisar la compatibilidad de las personalizaciones.
5. Crear el entorno virtual e instalar las dependencias según la sección 3. Verificar la integridad, iniciar SIGIP y comprobar usuarios, plantillas, fuentes y fichas. Cualquier restauración del código debe utilizar una base compatible con él.

### Administración de usuarios desde CMD

La administración habitual de cuentas se realiza desde la interfaz con ADMIN. Para crear o actualizar una cuenta desde el servidor, ejecutar:

```bat
python crear_usuarios.py --usuarios 1
```

Para desactivar una cuenta, reemplazar `nombre_usuario` por el identificador correspondiente:

```bat
python crear_usuarios.py --desactivar nombre_usuario
```

El procedimiento solicita confirmación y conserva el historial. Estas operaciones están reservadas al responsable autorizado y deben realizarse sobre la misma base utilizada por SIGIP.

### Comprobar modificaciones del código

Desde la carpeta `SIGIP`, con el entorno activo, ejecutar:

```bat
python verificar_integridad.py
python -m unittest discover -s tests -q
```

El primer comando comprueba la integridad del conjunto distribuido y el segundo ejecuta las pruebas automatizadas. Las modificaciones intencionales de código o configuración cambian los hashes. El manifiesto se debe regenerar tras validar los archivos que se distribuirán.

`tests/browser_modal_unificado.py` es una prueba adicional preparada para Linux con Playwright y Chromium en `/usr/bin/chromium`. Se ejecuta de forma independiente de `unittest discover` y no es necesaria para el funcionamiento diario de SIGIP.

La validación funcional debe realizarse con documentos representativos y una base de pruebas. Debe incluir acceso, ambas modalidades de análisis, procedencias, discrepancias, descarga de Excel y guardado de fichas.

## 10. Solución de problemas frecuentes

| Problema | Qué hacer |
|---|---|
| `python` no se reconoce | Comprobar la instalación, PATH y abrir una nueva terminal. Como alternativa, utilizar el lanzador `py`. |
| No se encuentra `requirements.txt` o `app.py` | Abrir CMD desde el directorio `SIGIP` que contiene ambos archivos. |
| `No module named streamlit` u otra biblioteca | Activar `.venv` e instalar las dependencias mediante `python -m pip install -r requirements.txt`. |
| Error `ZoneInfoNotFoundError` | Instalar `tzdata` en el entorno activo: `python -m pip install tzdata`. |
| No se abre la página | Comprobar que el servidor esté activo y acceder a la URL indicada en CMD. Si 8501 está ocupado, ejecutar `python -m streamlit run app.py --server.address 127.0.0.1 --server.port 8502` y acceder a `http://localhost:8502`. |
| No es posible iniciar sesión | Comprobar la base utilizada y el identificador de usuario. En una instalación nueva, crear ADMIN; en una existente, solicitar al administrador el restablecimiento de la contraseña. |
| No aparecen exámenes o plantillas | Comprobar la ruta de la base y la disponibilidad de la plantilla del área en Base de datos. |
| No aparece el laboratorio de Derivados | Revisar el catálogo de laboratorios y registrar la denominación correspondiente. Los perfiles particulares requieren un nombre compatible con sus alias en el JSON. |
| Tesseract no se reconoce o no aparece `spa` | Comprobar el ejecutable, PATH y los datos lingüísticos de español. Reiniciar CMD y SIGIP tras la configuración. |
| Un campo no se extrae | Comprobar el área, examen, laboratorio, modalidad, texto bruto, fuentes y discrepancias. Completar manualmente los datos verificados cuando sea necesario. Conservar el documento y la descripción del fallo para el mantenimiento. |
| El texto de una tabla se ve cortado | Hacer doble clic en el valor para abrir la ventana ampliada con el contenido completo. |
| No es posible actualizar la base | Resolver las discrepancias pendientes, confirmar la actualización y verificar los permisos de escritura. Conservar la base de datos. |
| La verificación informa archivos distintos | Identificar si existen modificaciones intencionales. Si no se han realizado, recuperar el conjunto íntegro del programa. |

La actualización de una ficha requiere la revisión del encargado para verificar la correspondencia de los datos, unidades, signos, referencias y procedencias con la documentación de origen.
