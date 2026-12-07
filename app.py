"""Inicia el servidor del hospital (requiere SQL Server configurado)."""
import socket
import sys
import threading
import webbrowser
from src.basedatos import SinSqlServer
from src.servidor import autenticacion, main, servicio

HOST, PORT = '127.0.0.1', 8000
# INICIAR.bat ofrece instalar SQL Server cuando el programa termina con este código.
SIN_SQL_SERVER = 3


def puerto_disponible(host, inicio, intentos=20):
    for port in range(inicio, inicio+intentos):
        with socket.socket() as sock:
            try:
                sock.bind((host,port))
                return port
            except OSError:
                continue
    raise OSError('No hay puertos libres entre 8000 y 8019')


if __name__ == '__main__':
    print('Conectando con SQL Server...')
    try:
        # Detectar SQL Server, crear la base y el esquema antes de abrir el navegador.
        servicio(); autenticacion()
    except SinSqlServer as exc:
        print('\nNo se puede iniciar:', exc)
        sys.exit(SIN_SQL_SERVER)
    except Exception as exc:
        print('\nNo se pudo conectar a SQL Server:', exc)
        print('Revisa sqlserver/INSTRUCCIONES.md')
        sys.exit(1)
    port = puerto_disponible(HOST, PORT)
    threading.Timer(.8, lambda: webbrowser.open(f'http://{HOST}:{port}')).start()
    main(HOST,port)
