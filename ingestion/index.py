"""Entree CLI compatible avec les commandes de la premiere version."""
from common.db import bootstrap
from ingestion.pipeline import rebuild, chunks as iter_chunks

def chunks(text,size=1200,overlap=200):
    return list(iter_chunks(text,size,overlap))

def main():
    bootstrap()
    result=rebuild(lambda p,m:print(f'{p}% : {m}',flush=True))
    print(f'Publication {result["generation"]} : {result["chunks"]} passages, {result["images"]} photos.')

if __name__=='__main__':main()
