"""Initialisation sans ecraser une configuration existante."""
import os
from pathlib import Path
import secrets

root = Path(__file__).resolve().parents[1]
path = root/'.env'
if path.exists():
    text=path.read_text(encoding='utf-8')
    if not any(line.startswith('SETTINGS_KEY=') for line in text.splitlines()):
        import base64
        with path.open('a',encoding='utf-8') as stream:stream.write('\nSETTINGS_KEY='+base64.urlsafe_b64encode(secrets.token_bytes(32)).decode()+'\n')
        print('Cle de chiffrement ajoutee. Les autres reglages sont conserves.')
    else:print('.env existe deja : configuration conservee.')
else:
    text = (root/'.env.example').read_text(encoding='utf-8')
    text = text.replace('DB_PASSWORD=CHANGE_ME', 'DB_PASSWORD='+secrets.token_hex(24))
    text = text.replace('INTERNAL_TOKEN=CHANGE_ME', 'INTERNAL_TOKEN='+secrets.token_hex(32))
    import base64
    text += '\nSETTINGS_KEY='+base64.urlsafe_b64encode(secrets.token_bytes(32)).decode()+'\n'
    text += f'\nLOCAL_UID={os.getuid() if hasattr(os, "getuid") else 1000}\nLOCAL_GID={os.getgid() if hasattr(os, "getgid") else 1000}\n'
    path.write_text(text, encoding='utf-8')
    path.chmod(0o600)
    print('.env cree. Lancez Docker Compose puis ouvrez http://localhost:8088 pour configurer votre espace.')
(root/'secrets').mkdir(exist_ok=True)
