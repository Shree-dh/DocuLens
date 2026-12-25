from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import CORS_ORIGINS
from app.core.database import init_db
from app.api.routes import router
from app.services.ocr import warm_up

app=FastAPI(title='ExtractIQ API',version='1.0.0',description='Rule-based intelligent document processing API. Human review is required.')
app.add_middleware(CORSMiddleware,allow_origins=CORS_ORIGINS,allow_credentials=True,allow_methods=['*'],allow_headers=['*'])
app.include_router(router)
@app.on_event('startup')
def startup():
    init_db()
    warm_up()  # load the OCR model now, not on the first upload
