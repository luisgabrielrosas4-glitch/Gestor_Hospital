"""Punto de entrada: python app.py (o doble clic en INICIAR.bat).

1. Se conecta con SQL Server (lo busca y crea la base si hace falta).
2. Busca un puerto libre a partir del 8000.
3. Abre el navegador y deja el servidor atendiendo hasta presionar Ctrl+C.
"""
import socket
import sys
import threading
import webbrowser

from src.basedatos import SinSqlServer
from src.servidor import autenticacion, hospital, main

HOST, PUERTO = '127.0.0.1', 8000
# INICIAR.bat ofrece instalar SQL Server cuando el programa termina con este código.
SIN_SQL_SERVER = 3


def puerto_libre(host, desde, intentos=20):
    for puerto in range(desde, desde + intentos):
        with socket.socket() as prueba:
            try:
                prueba.bind((host, puerto))
                return puerto
            except OSError:
                continue
    raise OSError(f'No hay puertos libres entre {desde} y {desde + intentos - 1}')


if __name__ == '__main__':
    print('Conectando con SQL Server...')
    try:
        hospital()
        autenticacion()
    except SinSqlServer as exc:
        print('\nNo se puede iniciar:', exc)
        sys.exit(SIN_SQL_SERVER)
    except Exception as exc:
        print('\nNo se pudo conectar a SQL Server:', exc)
        print('Revisa sqlserver/INSTRUCCIONES.md')
        sys.exit(1)
    puerto = puerto_libre(HOST, PUERTO)
    threading.Timer(0.8, lambda: webbrowser.open(f'http://{HOST}:{puerto}')).start()
    main(HOST, puerto)
