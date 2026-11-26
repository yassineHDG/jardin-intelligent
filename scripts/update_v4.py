#!/usr/bin/env python3
"""Mise à jour depuis un dossier V4 séparé, avec sauvegarde avant copie."""
import argparse
import os
from datetime import datetime
from pathlib import Path
import shutil
import subprocess
import sys

EXCLUDED={'data','secrets','backups','.env','.venv','node_modules','dist','.git','__pycache__','.pytest_cache','.DS_Store'}
SERVICES=['frontend','admin','app','mcp','mcp-google','simulateur','qdrant']


def command(target,*args,output=None):
    return subprocess.run(['docker','compose','--project-directory',str(target),*args],
                          check=True,stdout=output)


def copy_code(source,target):
    for directory,folders,files in os.walk(source,followlinks=False):
        folders[:]=[f for f in folders if f not in EXCLUDED and not (Path(directory)/f).is_symlink()]
        for name in files:
            path=Path(directory)/name
            if name in EXCLUDED or path.is_symlink():continue
            relative=path.relative_to(source);dest=target/relative
            dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(path,dest)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('destination',type=Path,help='Dossier existant de votre V3 (contenant .env et docker-compose.yml)')
    args=parser.parse_args();source=Path(__file__).resolve().parents[1];target=args.destination.expanduser().resolve()
    if source==target or source in target.parents or target in source.parents:
        parser.error('Extrayez la V4 dans un dossier séparé de votre installation actuelle.')
    if not (target/'.env').is_file() or not (target/'docker-compose.yml').is_file() or not (target/'data').is_dir():
        parser.error('La destination doit être le dossier V3 existant, avec .env, data et docker-compose.yml.')
    if not shutil.which('docker'):parser.error('Docker est introuvable. Démarrez Docker Desktop puis relancez.')
    stamp=datetime.now().strftime('%Y%m%d-%H%M%S');backup=target/'backups'/('avant-v4-'+stamp)
    backup.mkdir(parents=True,exist_ok=False)
    print('Sauvegarde locale :',backup,flush=True)
    stopped=False
    try:
        command(target,'up','-d','db')
        command(target,'stop',*SERVICES);stopped=True
        with (backup/'database.dump').open('wb') as output:
            command(target,'exec','-T','db','pg_dump','-U','jardin','-d','jardin','-Fc',output=output)
        for name in ('data','secrets'):
            if (target/name).exists():shutil.copytree(target/name,backup/name)
        shutil.copy2(target/'.env',backup/'.env')
        copy_code(target,backup/'code-v3')
        result=subprocess.run(['docker','compose','--project-directory',str(target),'ps','-aq','qdrant'],
                              check=True,capture_output=True,text=True)
        container=result.stdout.strip()
        if not container:raise RuntimeError('Conteneur Qdrant introuvable : sauvegarde interrompue avant modification du code.')
        subprocess.run(['docker','cp',container+':/qdrant/storage',str(backup/'qdrant-storage')],check=True)
        (backup/'SAUVEGARDE.txt').write_text('Copie locale avant V4. Contient des secrets : conserver dans un emplacement privé.\nDatabase PostgreSQL + stockage Qdrant + data + secrets + .env + code V3.\n',encoding='utf-8')
        copy_code(source,target)
        subprocess.run([sys.executable,str(target/'scripts/configure.py')],cwd=target,check=True)
        command(target,'up','-d','--build');stopped=False
        print('V4 installée. Ouvrez http://localhost:8088 puis envoyez /start à votre bot.',flush=True)
        print('PDF, images, réglages, historique et volumes existants ont été conservés.',flush=True)
    finally:
        if stopped:
            print('Mise à jour incomplète. Tentative de redémarrage des conteneurs existants ; consultez la sauvegarde.',file=sys.stderr)
            subprocess.run(['docker','compose','--project-directory',str(target),'start',*SERVICES],check=False)

if __name__=='__main__':main()
