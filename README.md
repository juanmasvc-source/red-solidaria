<p align="center">
  <img src="https://raw.githubusercontent.com/juanmasvc-source/red-solidaria/main/assets/logo.svg" alt="Logo de Red Solidaria Quito" width="160" />
</p>

<h1 align="center">Red Solidaria Quito</h1>

<p align="center"><b>Conecta lo que a alguien le sobra con lo que a una organización le falta: donaciones de comida, ropa y más, para fundaciones, comedores y albergues de Quito.</b></p>

<p align="center">
  <a href="#cómo-correrla-en-tu-computadora">Cómo correrla</a> ·
  <a href="LICENSE">Licencia MIT</a>
</p>

<p align="center">
  <img src="https://raw.githubusercontent.com/juanmasvc-source/red-solidaria/main/assets/capturas/inicio.png" alt="Página de inicio con los alimentos por rescatar y el impacto de la red" width="820" />
</p>

## Para qué sirve

- **Donantes** (restaurantes, tiendas, vecinos) publican qué tienen, cuánto, dónde y hasta cuándo sirve.
- **Organizaciones verificadas** publican lo que necesitan y qué tan urgente es.
- **Sugerencias**: la app ordena qué donación sirve a quién, por categoría, cercanía, urgencia y caducidad.
- **Por rescatar**: los alimentos que caducan hoy o mañana, para que no se desperdicien.
- **Reservas, WhatsApp y API abierta** para coordinar la entrega y llegar a más gente.

Las personas que reciben la ayuda no tienen cuenta ni aparecen en la app: solo trabajan las organizaciones que las atienden.

## Cómo se ve

<table>
  <tr>
    <td width="50%"><img src="https://raw.githubusercontent.com/juanmasvc-source/red-solidaria/main/assets/capturas/sugerencias.png" alt="Sugerencias de donaciones para una organización, con puntaje y motivos" /></td>
    <td width="50%"><img src="https://raw.githubusercontent.com/juanmasvc-source/red-solidaria/main/assets/capturas/donaciones.png" alt="Lista de donaciones disponibles con filtros y botón para compartir por WhatsApp" /></td>
  </tr>
  <tr>
    <td align="center">Sugerencias para una organización, con sus motivos</td>
    <td align="center">Donaciones disponibles, listas para compartir por WhatsApp</td>
  </tr>
</table>

<sub>Capturas con los datos de ejemplo de la app (organizaciones y donantes inventados).</sub>

## Cómo correrla en tu computadora

Necesitas Python 3.10 o más nuevo.

```sh
git clone https://github.com/juanmasvc-source/red-solidaria
cd red-solidaria
python -m venv .venv
source .venv/bin/activate        # En Windows: .venv\Scripts\activate
pip install -r requirements.txt
flask --app red_solidaria datos-demo      # opcional: datos inventados para probar
flask --app red_solidaria run --debug
```

Abre http://127.0.0.1:5000. Con los datos de ejemplo puedes entrar como:

| Correo | Rol |
|---|---|
| `panaderia@demo.test` | Donante |
| `albergue@demo.test` | Organización verificada (mira "Sugerencias") |
| `fundacion@demo.test` | Organización sin verificar |
| `admin@demo.test` | Administración |

La contraseña de todas es `demo12345`.

Para crear la primera cuenta de administración de verdad:

```sh
flask --app red_solidaria crear-admin
```

<details>
<summary><b>Privacidad desde el diseño</b></summary>

Las personas que reciben la ayuda **no tienen cuenta ni aparecen en la aplicación**: solo trabajan
las organizaciones que las atienden. Así no se exponen datos de familias, niñas, niños ni
personas sin hogar. Además:

- Las contraseñas se guardan con hash, los formularios tienen protección CSRF y las cookies de
  sesión son `HttpOnly`.
- El correo de cada cuenta solo se muestra a la otra parte de una reserva.
- Cada persona puede descargar sus datos en JSON y eliminar su cuenta desde su panel (derechos de
  acceso, portabilidad y eliminación de la LOPDP).
- Incluye una plantilla de política de privacidad en `/privacidad`, que quien instale la
  aplicación debe completar.

</details>

<details>
<summary><b>Ponerla en internet</b></summary>

La aplicación guarda todo en un archivo SQLite, así que no necesita una base de datos aparte.
Para publicarla hace falta un servicio de hosting que dé **un disco persistente** (por ejemplo,
un servidor pequeño, Fly.io o Railway con volumen). Hay un `Dockerfile` listo:

```sh
docker build -t red-solidaria .
docker run -p 8000:8000 -v red-solidaria-datos:/datos red-solidaria
```

Variables de entorno:

| Variable | Para qué |
|---|---|
| `RED_SOLIDARIA_BD` | Ruta del archivo SQLite. |
| `RED_SOLIDARIA_CLAVE_SECRETA` | Clave que firma las sesiones. Si no la pones, se crea una y se guarda junto al archivo SQLite. |
| `RED_SOLIDARIA_HTTPS` | `1` para que la cookie de sesión solo viaje por HTTPS (el `Dockerfile` ya lo pone). |

Antes de abrirla al público: completa la política de privacidad con los datos de quien la
administra y define cómo vas a verificar a las organizaciones.

</details>

<details>
<summary><b>Límites y próximos pasos</b></summary>

- La cercanía usa el centro aproximado de las 9 administraciones zonales de Quito
  (`red_solidaria/zonas.py`), no direcciones exactas. Agregar parroquias u otras ciudades es
  agregar filas a esa lista.
- No envía correos ni notificaciones: cada parte revisa su panel. Un siguiente paso sería avisar
  por correo o WhatsApp cuando haya una sugerencia o una reserva.
- La verificación de organizaciones es manual.
- SQLite funciona bien para una ciudad; con mucho tráfico convendría PostgreSQL.

</details>

<details>
<summary><b>Pruebas</b></summary>

```sh
pip install -r requirements-dev.txt
pytest
```

Las pruebas cubren el emparejamiento, el flujo completo (publicar, sugerir, reservar, entregar),
que dos organizaciones no reserven lo mismo, el rescate de comida, WhatsApp, la API pública, permisos, validaciones, CSRF, escape de HTML,
redirecciones y los derechos de acceso y eliminación.

</details>

---

Responde al problema ["Falta una red solidaria que conecte recursos disponibles con niños, familias vulnerables y personas sin hogar"](https://soluciones.redplanettribe.org/problemas/14-falta-una-red-solidaria-que-conecte-recursos-disponibles-con) de [soluciones.redplanettribe.org](https://soluciones.redplanettribe.org). Python con Flask y SQLite. Licencia [MIT](LICENSE).
