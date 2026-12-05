from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from .veritabani import veritabani_oturumu


app = FastAPI(title="Budgie")


class SaglikYaniti(BaseModel):
    durum: Literal["hazir"]


@app.get("/saglik")
def saglik(oturum: Annotated[Session, Depends(veritabani_oturumu)]) -> SaglikYaniti:
    try:
        oturum.execute(select(1))
    except SQLAlchemyError as hata:
        raise HTTPException(status_code=503, detail="Veritabanına ulaşılamıyor.") from hata
    return SaglikYaniti(durum="hazir")
