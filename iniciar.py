"""Lanzador único de FAENA: Plataforma (8874), Vision (8875, portada) y Dataset Studio (8876) + puente Vision→Studio.

Recorridos reales con aprobación por video en Vision: borra del entorno las claves de AWS, Anthropic y Twilio.
Cada app usa su propio entorno virtual (apps/<app>/.venv, creado con uv la primera vez). Para reutilizar un entorno
que ya existe, indica su intérprete con FAENA_PY_VISION, FAENA_PY_STUDIO o FAENA_PY_PLATAFORMA.
Uso: python iniciar.py            (abre el navegador y queda corriendo; Ctrl+C detiene todo)
     python iniciar.py --test     (arranca, comprueba los 3 puertos y se detiene)
"""
import os, sys, subprocess, shutil, time, webbrowser, urllib.request, socket
from pathlib import Path

base = Path(__file__).resolve().parent
apps = base / 'apps'
env = dict(os.environ, FAENA_MODO='demo', FAENA_VISION_PROVEEDOR='vision_local', FAENA_ENTORNO='operacion', FAENA_HOST='127.0.0.1',
           FAENA_PORT='8874', FDS_PORT='8876', FAENA_MONITOR_SEG='0', YOLO_OFFLINE='true', YOLO_AUTOINSTALL='false',
           PYTHONDONTWRITEBYTECODE='1')
for k in list(env):
    if k.startswith(('AWS_', 'TWILIO_', 'ANTHROPIC_', 'FDS_DATA', 'FDS_DB', 'FDS_EXPORTS', 'FAENA_DB')):
        del env[k]
PUERTOS = (8874, 8875, 8876)
PY_ENV = {'vision': 'FAENA_PY_VISION', 'studio': 'FAENA_PY_STUDIO', 'plataforma': 'FAENA_PY_PLATAFORMA'}


def python(name):
    propio = os.environ.get(PY_ENV[name])
    if propio:
        if not Path(propio).is_file():
            raise SystemExit(f'{PY_ENV[name]} apunta a un archivo que no existe: {propio}')
        return Path(propio)
    path = apps / name
    dest = path / '.venv' / Path('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
    if not (path / '.venv/listo').exists():
        uv = shutil.which('uv') or str(Path.home() / '.local/bin/uv')
        if not dest.exists():
            subprocess.check_call([uv, 'venv', '--python', '3.11' if name == 'vision' else '3.12', '.venv'], cwd=path)
        args = [uv, 'pip', 'install', '--python', str(dest)]
        if name == 'vision':
            extra = [x for x in (path / 'requirements-piloto.txt').read_text().splitlines() if x and not x.startswith('ultralytics==')]
            subprocess.check_call(args + ['-r', 'requirements-local.txt', *extra], cwd=path)
            subprocess.check_call(args + ['--no-deps', 'ultralytics==8.3.100'], cwd=path)
        else:
            subprocess.check_call(args + ['-r', 'requirements.txt'], cwd=path)
        (path / '.venv/listo').touch()
    return dest


def main():
    if not (apps / 'vision/modelo/model.safetensors').is_file():
        raise SystemExit('Faltan los modelos de Vision: ejecuta primero scripts/descargar_modelos.sh (ver README).')
    for port in PUERTOS:
        with socket.socket() as s:
            try:
                s.bind(('127.0.0.1', port))
            except OSError:
                raise SystemExit(f'El puerto {port} está ocupado: cierra la otra instancia de FAENA.')
    py = {name: python(name) for name in ('vision', 'studio', 'plataforma')}
    env['VISION_PY']=str(py['plataforma'])
    hijos = []
    try:
        for name, cmd in [('plataforma', ['run.py']), ('studio', ['run.py']), ('vision', ['app.py']),
                          ('studio', ['puente.py', '--continuo'])]:
            hijos.append(subprocess.Popen([str(py[name]), *cmd], cwd=apps / name, env=env))
        for port in PUERTOS:
            for _ in range(240):
                if any(p.poll() is not None for p in hijos):
                    raise RuntimeError('Un módulo se detuvo al arrancar')
                try:
                    with urllib.request.urlopen(f'http://127.0.0.1:{port}/', timeout=2) as r:
                        print(port, r.status, flush=True)
                    break
                except OSError:
                    time.sleep(.5)
            else:
                raise RuntimeError(f'El puerto {port} no respondió')
        if '--test' not in sys.argv:
            webbrowser.open('http://127.0.0.1:8875/')
            while all(p.poll() is None for p in hijos):
                time.sleep(2)
    except KeyboardInterrupt:
        pass
    finally:
        for p in hijos:
            if p.poll() is None:
                p.terminate()
        for p in hijos:
            try:
                p.wait(6)
            except subprocess.TimeoutExpired:
                p.kill()


if __name__ == '__main__':
    main()
