"""Images optionnelles des zones : indépendantes du corpus et des paramètres d'irrigation."""
import hashlib
import io
import warnings
from pathlib import Path
from fastapi import APIRouter,Depends,HTTPException,UploadFile,File,Response
from PIL import Image,ImageOps,UnidentifiedImageError
from sqlalchemy import Column,String,LargeBinary,ForeignKey,select
from common.db import Base,Session,Zone,audit
from admin.auth import authenticate

class ZoneImage(Base):
    __tablename__='zone_images'
    zone_id=Column(String,ForeignKey('zones.id'),primary_key=True)
    data=Column(LargeBinary,nullable=False)
    sha256=Column(String,nullable=False)

router=APIRouter(prefix='/api/zones')
MAX_BYTES=5_000_000

def image_version(zone_id):
    with Session() as s:return s.scalar(select(ZoneImage.sha256).where(ZoneImage.zone_id==zone_id))

def normalize_image(data):
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error',Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data)) as source:
                if source.format not in ('JPEG','PNG','WEBP'):raise ValueError('Format image refusé')
                if source.width*source.height>20_000_000:raise ValueError('Image limitée à 20 millions de pixels')
                source.seek(0)
                image=ImageOps.exif_transpose(source).convert('RGB')
                image.thumbnail((1200,1200))
                output=io.BytesIO();image.save(output,format='WEBP',quality=85)
                result=output.getvalue()
                if len(result)>2_000_000:raise ValueError('Image trop volumineuse après conversion')
                return result
    except (UnidentifiedImageError,OSError,ValueError,Image.DecompressionBombError,Image.DecompressionBombWarning):
        raise HTTPException(400,'Image invalide. JPG, PNG ou WebP, 5 Mo et 20 millions de pixels maximum.') from None

@router.post('/{zone_id}/image')
async def upload_image(zone_id:str,file:UploadFile=File(...),auth=Depends(authenticate)):
    if Path(file.filename or '').suffix.lower() not in ('.jpg','.jpeg','.png','.webp'):
        raise HTTPException(400,'Formats acceptés : JPG, PNG, WebP')
    data=await file.read(MAX_BYTES+1)
    if len(data)>MAX_BYTES:raise HTTPException(413,'Image limitée à 5 Mo')
    import asyncio
    normalized=await asyncio.to_thread(normalize_image,data)
    with Session.begin() as s:
        if not s.get(Zone,zone_id):raise HTTPException(404,'Zone introuvable')
        row=s.get(ZoneImage,zone_id)
        if not row:row=ZoneImage(zone_id=zone_id);s.add(row)
        row.data=normalized;row.sha256=hashlib.sha256(normalized).hexdigest()
        audit(s,'zone_image_changed',{'zone':zone_id},auth['principal']['id'])
    return {'image_version':row.sha256}

@router.get('/{zone_id}/image')
def read_image(zone_id:str,auth=Depends(authenticate)):
    with Session() as s:
        row=s.get(ZoneImage,zone_id)
        if not row:raise HTTPException(404,'Cette zone n’a pas d’image')
        return Response(row.data,media_type='image/webp',headers={'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})

@router.delete('/{zone_id}/image')
def delete_image(zone_id:str,auth=Depends(authenticate)):
    with Session.begin() as s:
        if not s.get(Zone,zone_id):raise HTTPException(404,'Zone introuvable')
        row=s.get(ZoneImage,zone_id)
        if row:s.delete(row)
        audit(s,'zone_image_deleted',{'zone':zone_id},auth['principal']['id'])
    return {'deleted':True}
