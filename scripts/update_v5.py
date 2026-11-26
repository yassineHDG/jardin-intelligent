#!/usr/bin/env python3
"""Mise à jour V3/V4 vers V5, sauvegarde complète avant copie du code."""
import argparse
import os
from datetime import datetime
from pathlib import Path
import shutil
import subprocess

EXCLUDED={'data','secrets','backups','.env','.venv','node_modules','dist','.git','__pycache__','.pytest_cache','.DS_Store'}

def copy_code(source,target):
    for directory,folders,files in os.walk(source,followlinks=False):
        folders[:]=[f for f in folders if f not in EXCLUDED and not (Path(directory)/f).is_symlink()]
        for name in files:
            path=Path(directory)/name
            if name in EXCLUDED or path.is_symlink():continue
            dest=target/path.relative_to(source);dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(path,dest)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('destination',type=Path)
    parser.add_argument('--project',default='jardin-intelligent')
    args=parser.parse_args();source=Path(__file__).resolve().parents[1];target=args.destination.expanduser().resolve()
    if source==target or source in target.parents or target in source.parents:parser.error('Extrayez la V5 dans un dossier séparé ; la destination reste votre installation actuelle.')
    if not all((target/name).exists() for name in ('.env','data','docker-compose.yml')):parser.error('Destination invalide : .env, data et docker-compose.yml requis.')
    if not shutil.which('docker'):parser.error('Démarrez Docker Desktop ; docker doit être accessible.')
    prefix=['docker','compose','-p',args.project,'--project-directory',str(target),'--profile','muse']
    def command(*parts,**kwargs):return subprocess.run([*prefix,*parts],check=True,**kwargs)
    running=command('ps','--services','--status','running',capture_output=True,text=True).stdout.split()
    stopped=[service for service in running if service!='db']
    stamp=datetime.now().strftime('%Y%m%d-%H%M%S');backup=target/'backups'/('avant-v5-'+stamp)
    backup.mkdir(parents=True,exist_ok=False)
    print('Sauvegarde privée :',backup,flush=True)
    code_changed=False
    try:
        command('up','-d','db')
        if stopped:command('stop',*stopped)
        with (backup/'database.dump').open('wb') as output:command('exec','-T','db','pg_dump','-U','jardin','-d','jardin','-Fc',stdout=output)
        for name in ('data','secrets'):
            if (target/name).exists():shutil.copytree(target/name,backup/name)
        shutil.copy2(target/'.env',backup/'.env');copy_code(target,backup/'code-avant-v5')
        container=command('ps','-aq','qdrant',capture_output=True,text=True).stdout.strip()
        if not container:raise RuntimeError('Qdrant absent : aucune modification du code effectuée.')
        subprocess.run(['docker','cp',container+':/qdrant/storage',str(backup/'qdrant-storage')],check=True)
        (backup/'SAUVEGARDE.txt').write_text('Sauvegarde avant V5 : PostgreSQL, Qdrant arrêté, data, secrets, .env et code. Contient des secrets. Voir docs/MISE_A_JOUR_V5.md pour le retour arrière.\n',encoding='utf-8')
        code_changed=True;copy_code(source,target)
        # .env, réglages, volumes et collection vectorielle ne sont jamais remplacés.
        command('up','-d','--build')
        print('V5 installée : http://localhost:8088. Vérifiez docs/VERIFICATION_V5.md ; aucun réindexage automatique.',flush=True)
    except Exception:
        if not code_changed and stopped:
            subprocess.run([*prefix,'start',*stopped],check=False)
        print('Mise à jour interrompue. Sauvegarde :',backup,flush=True)
        if code_changed:print('Le code a été copié : consultez le retour arrière documenté avant de reprendre.')
        raise

if __name__=='__main__':main()
