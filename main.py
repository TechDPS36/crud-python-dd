"""
CRUD API com FastAPI, Swagger e Monitoramento Datadog

Instalação das dependências:
pip install fastapi uvicorn sqlalchemy pydantic ddtrace python-dotenv

Para rodar com Datadog:
DD_SERVICE=my-api DD_ENV=dev DD_VERSION=1.0.0 ddtrace-run uvicorn main:app --reload

Ou sem Datadog:
uvicorn main:app --reload
"""

from fastapi import FastAPI, HTTPException, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import create_engine, Column, Integer, String, DateTime
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session
from pydantic import BaseModel
from typing import List, Optional
from datetime import datetime
import logging

# Configuração do Datadog (opcional - só funciona se ddtrace estiver instalado)
try:
    from ddtrace import tracer, patch_all
    patch_all()
    DATADOG_ENABLED = True
except ImportError:
    DATADOG_ENABLED = False
    print("Datadog não está instalado. Rodando sem instrumentação.")

# Configuração do banco de dados SQLite
SQLALCHEMY_DATABASE_URL = "sqlite:///./products.db"
engine = create_engine(SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

# Configuração de logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Modelo do Banco de Dados
class ProductDB(Base):
    __tablename__ = "products"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, index=True)
    description = Column(String)
    price = Column(Integer)
    stock = Column(Integer)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

# Criar tabelas
Base.metadata.create_all(bind=engine)

# Schemas Pydantic
class ProductBase(BaseModel):
    name: str
    description: Optional[str] = None
    price: float
    stock: int = 0

class ProductCreate(ProductBase):
    pass

class ProductUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    price: Optional[float] = None
    stock: Optional[int] = None

class Product(ProductBase):
    id: int
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True

# FastAPI App
app = FastAPI(
    title="Product CRUD API",
    description="API CRUD com monitoramento Datadog para gerenciamento de produtos",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc"
)

# Dependency para obter sessão do banco
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# Custom metrics para Datadog (se disponível)
def increment_metric(metric_name: str, tags: List[str] = None):
    """Envia métricas customizadas para o Datadog"""
    if DATADOG_ENABLED:
        try:
            from ddtrace import tracer
            span = tracer.current_span()
            if span:
                span.set_metric(metric_name, 1)
                if tags:
                    for tag in tags:
                        span.set_tag(*tag.split(':'))
        except Exception as e:
            logger.warning(f"Erro ao enviar métrica: {e}")

# Middleware para logging e métricas
@app.middleware("http")
async def log_requests(request, call_next):
    logger.info(f"Request: {request.method} {request.url.path}")
    response = await call_next(request)
    logger.info(f"Response: {response.status_code}")
    return response

# Health Check
@app.get("/health", tags=["Health"])
async def health_check():
    """Endpoint de health check para monitoramento"""
    return {"status": "healthy", "timestamp": datetime.utcnow()}

# CREATE - Criar novo produto
@app.post("/products", response_model=Product, status_code=201, tags=["Products"])
async def create_product(product: ProductCreate, db: Session = Depends(get_db)):
    """
    Cria um novo produto no banco de dados
    
    - **name**: Nome do produto (obrigatório)
    - **description**: Descrição do produto (opcional)
    - **price**: Preço do produto (obrigatório)
    - **stock**: Quantidade em estoque (padrão: 0)
    """
    try:
        db_product = ProductDB(**product.dict())
        db.add(db_product)
        db.commit()
        db.refresh(db_product)
        
        increment_metric("product.created", ["status:success"])
        logger.info(f"Produto criado: {db_product.id}")
        
        return db_product
    except Exception as e:
        increment_metric("product.created", ["status:error"])
        logger.error(f"Erro ao criar produto: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# READ - Listar todos os produtos
@app.get("/products", response_model=List[Product], tags=["Products"])
async def list_products(skip: int = 0, limit: int = 100, db: Session = Depends(get_db)):
    """
    Lista todos os produtos com paginação
    
    - **skip**: Número de registros para pular (padrão: 0)
    - **limit**: Número máximo de registros retornados (padrão: 100)
    """
    try:
        products = db.query(ProductDB).offset(skip).limit(limit).all()
        increment_metric("product.list", ["status:success"])
        logger.info(f"Listados {len(products)} produtos")
        return products
    except Exception as e:
        increment_metric("product.list", ["status:error"])
        logger.error(f"Erro ao listar produtos: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# READ - Obter produto por ID
@app.get("/products/{product_id}", response_model=Product, tags=["Products"])
async def get_product(product_id: int, db: Session = Depends(get_db)):
    """
    Obtém um produto específico pelo ID
    
    - **product_id**: ID do produto
    """
    try:
        product = db.query(ProductDB).filter(ProductDB.id == product_id).first()
        
        if product is None:
            increment_metric("product.get", ["status:not_found"])
            raise HTTPException(status_code=404, detail="Produto não encontrado")
        
        increment_metric("product.get", ["status:success"])
        logger.info(f"Produto obtido: {product_id}")
        return product
    except HTTPException:
        raise
    except Exception as e:
        increment_metric("product.get", ["status:error"])
        logger.error(f"Erro ao obter produto: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# UPDATE - Atualizar produto
@app.put("/products/{product_id}", response_model=Product, tags=["Products"])
async def update_product(
    product_id: int, 
    product_update: ProductUpdate, 
    db: Session = Depends(get_db)
):
    """
    Atualiza um produto existente
    
    - **product_id**: ID do produto
    - Campos opcionais: name, description, price, stock
    """
    try:
        db_product = db.query(ProductDB).filter(ProductDB.id == product_id).first()
        
        if db_product is None:
            increment_metric("product.update", ["status:not_found"])
            raise HTTPException(status_code=404, detail="Produto não encontrado")
        
        # Atualizar apenas os campos fornecidos
        update_data = product_update.dict(exclude_unset=True)
        for field, value in update_data.items():
            setattr(db_product, field, value)
        
        db_product.updated_at = datetime.utcnow()
        db.commit()
        db.refresh(db_product)
        
        increment_metric("product.update", ["status:success"])
        logger.info(f"Produto atualizado: {product_id}")
        return db_product
    except HTTPException:
        raise
    except Exception as e:
        increment_metric("product.update", ["status:error"])
        logger.error(f"Erro ao atualizar produto: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# DELETE - Deletar produto
@app.delete("/products/{product_id}", tags=["Products"])
async def delete_product(product_id: int, db: Session = Depends(get_db)):
    """
    Remove um produto do banco de dados
    
    - **product_id**: ID do produto a ser removido
    """
    try:
        db_product = db.query(ProductDB).filter(ProductDB.id == product_id).first()
        
        if db_product is None:
            increment_metric("product.delete", ["status:not_found"])
            raise HTTPException(status_code=404, detail="Produto não encontrado")
        
        db.delete(db_product)
        db.commit()
        
        increment_metric("product.delete", ["status:success"])
        logger.info(f"Produto deletado: {product_id}")
        return {"message": "Produto deletado com sucesso", "id": product_id}
    except HTTPException:
        raise
    except Exception as e:
        increment_metric("product.delete", ["status:error"])
        logger.error(f"Erro ao deletar produto: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# Endpoint de estatísticas (custom metric)
@app.get("/stats", tags=["Stats"])
async def get_stats(db: Session = Depends(get_db)):
    """
    Retorna estatísticas sobre os produtos
    """
    try:
        total_products = db.query(ProductDB).count()
        total_stock = db.query(ProductDB).with_entities(
            func.sum(ProductDB.stock)
        ).scalar() or 0
        
        return {
            "total_products": total_products,
            "total_stock": total_stock,
            "timestamp": datetime.utcnow()
        }
    except Exception as e:
        logger.error(f"Erro ao obter estatísticas: {e}")
        raise HTTPException(status_code=500, detail=str(e))

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)