"""
Módulo de autenticación de usuarios.
Contiene la lógica para validar credenciales de acceso al sistema POS.
Se conecta a la tabla 'usuarios' de la base de datos para verificar
que el nombre de usuario y la contraseña coincidan con un registro existente.
"""

# Importa la función de conexión a la base de datos MySQL
from datetime import datetime, timedelta

from database.bd import conectar
from models import bitacoraModel
from utils.roles import puede_ingresar

# Librería para verificar contraseñas hasheadas
import bcrypt

# Fallos seguidos que bloquean al usuario y minutos que dura el bloqueo
MAX_INTENTOS = 5
MINUTOS_BLOQUEO = 15

# Hasta cuándo sigue bloqueado el último usuario que intentó entrar (None si no lo está).
# La vista lo lee para avisar; iniciar_sesion lo vuelve a poner en cada llamada.
ultimo_bloqueo = None


def desbloquear(usuario):
    """Quita el bloqueo y los fallos de un usuario (lo usa el administrador)."""
    conexion = conectar()
    if conexion is None:
        raise ConnectionError("sin conexión a la base de datos")
    try:
        cursor = conexion.cursor()
        cursor.execute("DELETE FROM pos_bloqueo_login WHERE usuario = %s", (usuario,))
        conexion.commit()
    finally:
        conexion.close()


def iniciar_sesion(usuario, password, _ahora=None):
    """
    Valida las credenciales de un usuario contra la base de datos.

    Cinco fallos seguidos (también con un usuario que no existe) bloquean ese
    nombre 15 minutos: mientras dure, ni la clave correcta entra y
    `ultimo_bloqueo` queda con la hora en que termina. `_ahora` es solo para tests.

    Retorna:
        dict o None: los datos del usuario si las credenciales son correctas
        y no está bloqueado; None en cualquier otro caso.
    """
    global ultimo_bloqueo
    ultimo_bloqueo = None
    ahora = _ahora or datetime.now()

    conexion = conectar()
    cursor = conexion.cursor(dictionary=True)
    try:
        cursor.execute("SELECT * FROM usuarios WHERE usuario = %s", (usuario,))
        resultado = cursor.fetchone()
        cursor.execute(
            "SELECT intentos, bloqueado_hasta FROM pos_bloqueo_login WHERE usuario = %s", (usuario,))
        fila = cursor.fetchone() or {"intentos": 0, "bloqueado_hasta": None}

        hasta = fila["bloqueado_hasta"]
        if hasta is not None and hasta > ahora:
            ultimo_bloqueo = hasta
            return None

        # El hash guardado puede ser inválido: cuenta como contraseña incorrecta
        try:
            valida = resultado is not None and bcrypt.checkpw(
                password.encode('utf-8'), resultado['password'].encode('utf-8'))
        except ValueError:
            valida = False

        if valida:
            # Solo Administrador y Facturador tienen permitido iniciar sesión
            if not puede_ingresar(resultado.get("rol")):
                return None
            if fila["intentos"] or hasta is not None:
                cursor.execute(
                    "UPDATE pos_bloqueo_login SET intentos = 0, bloqueado_hasta = NULL WHERE usuario = %s",
                    (usuario,))
                conexion.commit()
            return resultado

        intentos = fila["intentos"] + 1
        bloquea = intentos >= MAX_INTENTOS
        if bloquea:
            ultimo_bloqueo = ahora + timedelta(minutes=MINUTOS_BLOQUEO)
        cursor.execute(
            "INSERT INTO pos_bloqueo_login (usuario, intentos, bloqueado_hasta) VALUES (%s, %s, %s) "
            "ON DUPLICATE KEY UPDATE intentos = VALUES(intentos), bloqueado_hasta = VALUES(bloqueado_hasta)",
            (usuario, 0 if bloquea else intentos, ultimo_bloqueo))
        conexion.commit()
    finally:
        cursor.close()
        conexion.close()

    if bloquea:
        bitacoraModel.registrar(resultado["id_usuario"] if resultado else 0,  # 0: usuario inexistente
                                "login_bloqueado", f"usuario: {usuario}")
    return None


# Autentica a un administrador a partir de su contraseña.
# Se usa cuando alguien quiere entrar a una función reservada a los
# administradores (por ejemplo: Entradas, Nuevo Usuario, Actualizar Facturas
# o el Panel de Administración) y debe ingresar la contraseña del admin.
def autenticar_admin(password):
    """
    Valida que la contraseña ingresada pertenezca a un usuario administrador.

    La comparación se hace igual que en iniciar_sesion: la contraseña se
    almacena hasheada con bcrypt, por lo que se comparan los hashes y nunca
    el texto plano.

    Parámetros:
        password (str): Contraseña ingresada por el usuario (texto plano).

    Retorna:
        dict o None: Diccionario con los datos del administrador autenticado
        (id_usuario, nombre, usuario, rol) si la contraseña coincide con la
        de al menos un usuario con rol 'Admin' o 'Administrador'; None en
        caso contrario.
    """

    # Sin contraseña no hay nada que validar
    if not password:
        return None

    # Conecto a la base de datos
    conexion = conectar()
    if conexion is None:
        return None

    # Cursor tipo diccionario para leer las columnas por nombre
    cursor = conexion.cursor(dictionary=True)

    # Traigo los datos de todos los usuarios administradores del sistema
    sql = "SELECT id_usuario, nombre, usuario, rol, password FROM usuarios WHERE rol IN (%s, %s)"
    cursor.execute(sql, ("Admin", "Administrador"))

    administradores = cursor.fetchall()

    cursor.close()
    conexion.close()

    # Comparo la contraseña ingresada contra el hash de cada administrador
    for admin in administradores:
        try:
            if bcrypt.checkpw(
                password.encode('utf-8'),
                admin['password'].encode('utf-8')
            ):
                # Elimino el hash antes de retornar: la contraseña cifrada
                # no debe viajar por la aplicación ni quedar en memoria
                admin.pop('password', None)
                return admin
        except ValueError:
            # Si el hash guardado no es válido, ignoro ese registro
            continue

    # No coincidió con ningún administrador
    return None


# Verifica si una contraseña corresponde a algún administrador del sistema.
# Es simplemente la versión booleana de autenticar_admin().
def verificar_password_admin(password):
    """
    Valida que la contraseña ingresada pertenezca a un usuario administrador.

    Parámetros:
        password (str): Contraseña ingresada por el usuario (texto plano).

    Retorna:
        bool: True si la contraseña coincide con la de al menos un usuario con
        rol 'Admin' o 'Administrador'; False en caso contrario.
    """
    return autenticar_admin(password) is not None
