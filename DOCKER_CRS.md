# Despliegue de SIGIP con Docker (CRS)

Guía de instalación y operación en un servidor institucional, destinada a Informática y a los responsables autorizados de SIGIP. La configuración se encuentra en `Dockerfile`, `compose.yaml`, `.dockerignore` y `.env.example`. La base de datos institucional, las cuentas, las plantillas y las credenciales se administran de forma independiente del código.

## 1. Requisitos en el servidor

- Linux de 64 bits con Docker Engine y Docker Compose v2 (`docker compose`), con acceso a las imágenes y los paquetes necesarios para construir el contenedor.
- Almacenamiento persistente local para SQLite y un sistema de respaldos institucional. No se debe compartir una base SQLite entre instancias mediante SMB/NFS.
- Puerto 8501/TCP dentro del contenedor. Por defecto, el servicio se publica en `127.0.0.1:8501` únicamente en el servidor. Para el acceso institucional se requiere un proxy HTTPS, habitualmente en 443/TCP (véase `despliegue/nginx-ejemplo.conf`).
- Permisos administrativos para el despliegue, la supervisión y los respaldos. Python y Tesseract se instalan dentro de la imagen; no requieren instalación independiente en el servidor.

## 2. Primer despliegue, sin una base de datos anterior

Ejecutar desde una terminal del servidor, en la carpeta `SIGIP`:

```bash
docker compose build
# Preparación de permisos del volumen:
docker compose run --rm --no-deps --user 0 \
  --cap-add CHOWN --cap-add FOWNER herramienta sh -c \
  'chown -R 10001:10001 /datos && chmod 700 /datos'
docker compose run --rm --no-deps herramienta python crear_usuarios.py --usuarios 1
docker compose up -d
docker compose ps
docker compose logs --tail=80 herramienta
```

`crear_usuarios.py` solicita el identificador de acceso, el nombre visible en el historial y la contraseña. La primera cuenta administradora debe identificarse como `ADMIN`. La contraseña no se muestra en la terminal.

La base se almacena en `/datos/base_de_datos.db`, dentro del volumen persistente `laboratorio_datos`. En una instalación nueva, las plantillas, carteras y fuentes institucionales deben incorporarse desde la interfaz conforme a la sección 5.1 de `README.md`.

Para comprobar el acceso desde el servidor, abrir `http://127.0.0.1:8501`. El servicio dispone del punto de comprobación de salud `http://127.0.0.1:8501/_stcore/health`. Los equipos remotos deben utilizar el dominio HTTPS configurado por Informática.

## 3. Migración de una base de datos existente

La migración debe realizarse antes de iniciar SIGIP o crear cuentas en el volumen de destino. Se debe detener la aplicación, obtener una copia consistente de la base SQLite y conservar un respaldo independiente.

1. Situar la copia de la base, por ejemplo, en `/ruta/segura/migracion/base_de_datos.db`. El directorio debe ser legible por el usuario del contenedor (UID 10001) y se montará en modo de solo lectura.
2. Desde la carpeta `SIGIP`, ejecutar los comandos siguientes, sustituyendo la ruta de ejemplo por la ubicación real:

```bash
docker compose build
docker compose run --rm --no-deps --user 0 \
  --cap-add CHOWN --cap-add FOWNER herramienta sh -c \
  'chown -R 10001:10001 /datos && chmod 700 /datos'
docker compose run --rm --no-deps \
  -v /ruta/segura/migracion:/importacion:ro \
  herramienta python despliegue/importar_base_existente.py \
  --origen /importacion/base_de_datos.db
docker compose up -d
docker compose ps
```

El importador verifica la integridad de la base de origen y de la copia mediante SQLite y conserva los datos confirmados. No sobrescribe una base existente. Si el destino contiene una base, se requiere una evaluación de su contenido y un respaldo previo antes de cualquier sustitución. No se deben eliminar volúmenes para resolver una incidencia de migración.

Tras una importación satisfactoria, comprobar el acceso con las cuentas existentes y la disponibilidad de catálogos, plantillas, fuentes e historial desde SIGIP. Si la importación informa un error, no iniciar el servicio hasta resolverlo.

## 4. Operación diaria

Los siguientes comandos permiten consultar el estado, supervisar los registros, reiniciar y detener el servicio, respectivamente:

```bash
docker compose ps
docker compose logs -f --tail=100 herramienta
docker compose restart herramienta
docker compose stop herramienta
```

Para crear o actualizar una cuenta desde la terminal, con autorización administrativa:

```bash
docker compose run --rm --no-deps herramienta python crear_usuarios.py --usuarios 1
```

Los datos se conservan en el volumen lógico `laboratorio_datos`. El nombre físico depende del proyecto Compose (habitualmente `sigip_laboratorio_datos` si el directorio del proyecto es `SIGIP`). Se debe conservar el nombre del proyecto y su volumen durante el mantenimiento. Un cambio de identificación del proyecto o de volumen requiere planificar la continuidad de los datos.

`docker compose down` conserva los volúmenes nombrados. **No se debe ejecutar `docker compose down -v` sobre una instalación con datos**, ya que elimina los volúmenes asociados.

## 5. Actualización de SIGIP

1. Detener el servicio, obtener una copia consistente de SQLite y almacenar el respaldo fuera del volumen, conforme a la política institucional.
2. Respaldar los archivos del programa y las configuraciones personalizadas.
3. Mantener el mismo directorio, proyecto Compose y volumen de datos.
4. Incorporar los archivos del programa y ejecutar:

```bash
docker compose build
docker compose up -d --no-deps herramienta
docker compose ps
docker compose logs --tail=80 herramienta
```

No se debe sustituir manualmente la base durante una actualización de código. Una restauración requiere comprobar la compatibilidad entre el código y la base de datos, especialmente si se han ejecutado migraciones de esquema.

## 6. Configuración, acceso y seguridad

- **Variables de entorno:** `compose.yaml` establece `HERRAMIENTA_DB_PATH` y `HERRAMIENTA_BACKUP_DIR` como rutas internas del contenedor. `.env` es opcional. `.env.example` contiene las variables `OCR_HOST` y `OCR_PORT`, utilizadas por Compose para configurar la dirección y el puerto de publicación; sus valores predeterminados son `127.0.0.1` y `8501`.
- **Claves API:** el funcionamiento de SIGIP no requiere claves API externas. Las credenciales de posibles integraciones deben administrarse mediante mecanismos institucionales de protección de secretos.
- **HTTPS:** el acceso institucional debe utilizar un proxy inverso HTTPS. No se debe exponer directamente el puerto 8501 a Internet.
- **Autenticación:** las credenciales de acceso se almacenan en SQLite mediante hashes de contraseña. SIGIP no incorpora autenticación SSO institucional. El tratamiento de información sensible requiere autorización de seguridad informática.
- **Permisos:** Streamlit se ejecuta sin privilegios de root, con UID 10001 y restricciones de capacidades Linux. La preparación de permisos del volumen es una operación administrativa independiente.
- **Recursos:** la capacidad de CPU, RAM, almacenamiento y concurrencia debe dimensionarse según el volumen de documentos y la carga de reconocimiento óptico.
- **Uso local:** las instrucciones para Windows, configuración inicial, operación y mantenimiento se encuentran en `README.md`.

## 7. Comprobaciones antes de habilitar el acceso institucional

1. Confirmar con `docker compose ps` que el servicio está activo y presenta el estado `healthy`.
2. Revisar `docker compose logs --tail=100 herramienta` y resolver errores recurrentes.
3. Ejecutar `docker compose exec herramienta tesseract --list-langs` y comprobar que figure `spa`.
4. Validar el acceso y el inicio de sesión por HTTPS, además de la presentación en ambos temas.
5. Comprobar documentos digitales, escaneados, tablas de Derivados y exportación a Excel.
6. Reiniciar el contenedor y comprobar la persistencia de usuarios, plantillas, carteras e historial.
7. Validar el procedimiento de respaldo y restauración en un entorno de pruebas.

La habilitación del servicio requiere comprobar la construcción de la imagen, el funcionamiento de Docker Compose y el acceso HTTPS en el servidor institucional.
